"""阶段0 CEFR 定级：题库加载、判分定级、中文解读（ARCHITECTURE_PLACEMENT.md v1.2 / v2.2 A1 四档）。

TASK-0080 v4.0 新增 CAT 自适应定级：起点 A2 → 连对升档 / 连错降档 → 每档作答满 2 题封顶
→ 定档；输出对错轨迹 + 判定规则命中说明（与全量测试偏差可解释），并提供 90 天重测提醒。

零外部依赖：解读由本地中文模板生成，不调用 GLM、不发任何网络请求。
所有阈值/文案集中在本模块，app.py 只做路由与校验。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger("yaya.assessment")

# 题库与 texts.json 同目录（项目根 data/input）
INPUT_FILE = Path(__file__).resolve().parent.parent / "data" / "input" / "assessment_questions.json"

# 常量（§4.1 / §8.3，禁止在 app.py 散落魔数）
# TASK-0080 起四档：A1/A2/B1/B2 各 15 题（词汇/语法/理解各 5），加权满分 15*(0+1+2+3)=90。
LEVELS = ("A1", "A2", "B1", "B2")
SKILLS = ("词汇", "语法", "理解")
SKILL_ORDER = ["词汇", "语法", "理解"]
WEIGHT = {"A1": 0, "A2": 1, "B1": 2, "B2": 3}
MAX_WEIGHTED = 90  # 15 题 * (0+1+2+3)，仅供前端进度条；判定级不用总分

# 全量判分门槛：每档需答对 ceil(每档题数 * 2/3)，与 v1.2 的 4/6（约 67%）同比例；
# 下限 4 兼容历史小题库口径（每档题数 < 6 时门槛不可达，一律保底 A1，见 make_bank 用例）。
MIN_GATE = 4
GATE_RATIO_NUM, GATE_RATIO_DEN = 2, 3

# §5 中文解读模板（逐字）
INTERPRETATION_BY_LEVEL = {
    "A1": "欢迎来到法语的世界！从最基础的招呼和自我介绍开始，先把读音和高频词练熟，你就已经迈出最棒的一步啦。",
    "A2": "你已经掌握了基础法语，能应对简单日常交流；接下来可以扩充词汇量，练习过去时和简单描述，继续保持就很棒。",
    "B1": "你的法语基础扎实，能就熟悉话题展开交流；建议加强复合时态与虚拟式入门，并提升听说流利度，离进阶不远啦。",
    "B2": "你的法语水平已经相当不错，能较自如地表达观点；接下来可挑战更复杂的阅读与原声听力，向更高阶稳步前进。",
}
WEAK_HINT = "{weak_skill}是你接下来可以多花点时间的地方。"
PUBLIC_FIELDS = ("id", "level", "skill", "question", "options")

# 进程内缓存：None 表示尚未加载；加载后固定为 list（含空表 []），幂等。
_QUESTIONS_CACHE = None


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_question(q) -> bool:
    """§2.2 单题逐字段校验；非法返回 False 由调用方跳过。"""
    if not isinstance(q, dict):
        return False
    if not _nonempty_str(q.get("id")):
        return False
    if q.get("level") not in LEVELS:
        return False
    if q.get("skill") not in SKILLS:
        return False
    if not _nonempty_str(q.get("question")):
        return False
    options = q.get("options")
    if not isinstance(options, list) or len(options) != 4:
        return False
    if any(not _nonempty_str(o) for o in options):
        return False
    if len({o.strip() for o in options}) != 4:
        return False
    answer_idx = q.get("answer_idx")
    if not isinstance(answer_idx, int) or isinstance(answer_idx, bool):
        return False
    if not 0 <= answer_idx <= 3:
        return False
    if not _nonempty_str(q.get("explanation_zh")):
        return False
    return True


def load_questions() -> list:
    """加载并校验题库；进程内缓存、幂等；文件缺失/异常降级为空表不抛异常。"""
    global _QUESTIONS_CACHE
    if _QUESTIONS_CACHE is not None:
        return _QUESTIONS_CACHE

    questions: list = []
    try:
        with INPUT_FILE.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except FileNotFoundError:
        logger.warning("定级题库文件不存在：%s，题库降级为空", INPUT_FILE)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("定级题库加载失败：%s，题库降级为空", exc)
    else:
        raw = payload.get("questions") if isinstance(payload, dict) else None
        if not isinstance(raw, list):
            logger.warning("定级题库 questions 字段非法，题库降级为空")
        else:
            seen: set = set()
            for item in raw:
                if not _valid_question(item):
                    logger.warning("跳过非法定级题：%s", item.get("id") if isinstance(item, dict) else item)
                    continue
                if item["id"] in seen:
                    logger.warning("跳过重复 id 的定级题：%s", item["id"])
                    continue
                seen.add(item["id"])
                questions.append(item)
            logger.info("定级题库加载完成：%d 题", len(questions))

    _QUESTIONS_CACHE = questions
    return questions


def public_questions(questions: list) -> list:
    """PUBLIC_FIELDS 白名单投影：绝不下发 answer_idx / explanation_zh。"""
    return [{key: q[key] for key in PUBLIC_FIELDS} for q in questions]


def gate_threshold(per_level: int = 6) -> int:
    """TASK-0080：判分门槛随题库规模自适应——ceil(每档题数 * 2/3)，下限 MIN_GATE。

    6 题/档 → ceil(4.0)=4（与 v1.2 历史口径逐值一致）；15 题/档 → 10（约 67%）。
    题数过少（<6）时门槛不可达，全部保底 A1（沿用历史小题库行为）。
    """
    scaled = -(-per_level * GATE_RATIO_NUM // GATE_RATIO_DEN)  # 整数 ceil，避免浮点误差
    return max(MIN_GATE, scaled)


def level_from_counts(c_a1: int, c_a2: int, c_b1: int, c_b2: int, per_level: int = 6) -> str:
    """v1.2 §4.3 四档定级：分组下限优先；最高档需本级与其下各级均达门槛，保底 A1。

    TASK-0080 起门槛随每档题数自适应（gate_threshold），默认 per_level=6 与历史
    4/6 口径逐值一致；低档未达标时不因高档答对而跳级（防零基础蒙对个别 B 档题
    却落高档）；全档未达标落 A1。
    """
    gate = gate_threshold(per_level)
    if c_b2 >= gate and c_b1 >= gate and c_a2 >= gate and c_a1 >= gate:
        return "B2"
    if c_b1 >= gate and c_a2 >= gate and c_a1 >= gate:
        return "B1"
    if c_a2 >= gate and c_a1 >= gate:
        return "A2"
    return "A1"


def weak_skill(flags: list) -> str:
    """§4.2：按 skill 正确率取最低；并列按 词汇 < 语法 < 理解。

    TASK-0097：scored=false（未作答）与 skill 无法归属（未知题号）的明细不计入
    分母；cat_evaluate 轨迹无 scored 字段按已计分处理（get 默认 True），行为不变。
    """
    acc = {skill: [0, 0] for skill in SKILL_ORDER}  # [答对数, 题数]
    for flag in flags:
        if not flag.get("scored", True):
            continue  # 未计分（未作答）明细不进薄弱维度统计（对齐 exam scored=false 口径）
        pair = acc.get(flag["skill"])
        if pair is None:
            continue  # 未知题号等无技能归属的明细跳过
        pair[1] += 1
        if flag["correct"]:
            pair[0] += 1
    return min(
        SKILL_ORDER,
        key=lambda s: (acc[s][0] / acc[s][1] if acc[s][1] else 1.0, SKILL_ORDER.index(s)),
    )


def grade(answers: list, questions: list) -> dict:
    """§4.2 判分伪码：按 id 匹配（不信顺序），产出算分结果与逐题明细。

    TASK-0097 纯函数级容错兜底（API 层入参校验保持不变，HTTP 行为无变化，纵深防御）：
    - 未知 id：计为答错（correct=false，只可能拉低得分），correct_flags 该题标注
      note="未知题号"（level/skill 无法归属，weak_skill 跳过）；
    - 缺 answer_idx 键：按未作答计（scored=false，不计对错、不进 weak_skill 分母）；
    - 同一 id 重复提交：取最后一次（后写覆盖），明细按去重后答案生成，rate 恒 ≤ 1。
    """
    index = {q["id"]: q for q in questions}
    total = len(questions)

    # TASK-0097 去重：同 id 后写覆盖（dict 保留首次出现位置、内容取最后一次）
    submitted: dict = {}
    for answer in answers:
        submitted[answer.get("id")] = answer

    correct_flags = []
    for answer_id, answer in submitted.items():
        q = index.get(answer_id)
        if q is None:  # 未知 id：计为答错并标注，不抛 KeyError
            correct_flags.append(
                {
                    "id": answer_id,
                    "level": None,
                    "skill": None,
                    "answer_idx": answer.get("answer_idx"),
                    "correct": False,
                    "scored": True,
                    "note": "未知题号",
                }
            )
            continue
        if "answer_idx" not in answer:  # 缺 answer_idx：按未作答计（scored=false）
            correct_flags.append(
                {
                    "id": answer_id,
                    "level": q["level"],
                    "skill": q["skill"],
                    "answer_idx": None,
                    "correct": False,
                    "scored": False,
                }
            )
            continue
        correct = answer["answer_idx"] == q["answer_idx"]
        correct_flags.append(
            {
                "id": answer_id,
                "level": q["level"],
                "skill": q["skill"],
                "answer_idx": answer["answer_idx"],
                "correct": bool(correct),
                "scored": True,
            }
        )

    score = sum(1 for flag in correct_flags if flag["correct"])
    counts = {level: 0 for level in LEVELS}
    for flag in correct_flags:
        if flag["correct"]:
            counts[flag["level"]] += 1
    weighted_score = sum(counts[level] * WEIGHT[level] for level in LEVELS)
    # TASK-0080：门槛按题库每档最少题数自适应（降级库取最少档，保守口径）
    per_level = min(
        (sum(1 for q in questions if q["level"] == lv) for lv in LEVELS),
        default=0,
    )

    return {
        "score": score,
        "weighted_score": weighted_score,
        "level": level_from_counts(counts["A1"], counts["A2"], counts["B1"], counts["B2"], per_level),
        "rate": round(score / total, 4) if total else 0.0,
        "weak_skill": weak_skill(correct_flags),
        "correct_flags": correct_flags,
    }


def interpretation_zh(level: str, weak_skill: str, score: int, total: int, rate: float) -> str:
    """§5：固定前缀 + 等级文案 + 薄弱维度提示，逐字拼接、温和鼓励式。"""
    rate_pct = int(round(rate * 100))
    prefix = f"本次定级共 {total} 题，答对 {score} 题，正确率 {rate_pct}%。"
    return prefix + INTERPRETATION_BY_LEVEL[level] + WEAK_HINT.format(weak_skill=weak_skill)


# ================================================================ TASK-0080 v4.0：CAT 自适应定级
# 设计口径（偏差可解释）：
# - 需求原文「连对升档 / 答错降档 / 每档至少作答 2 题封顶」中，"答错一题立即降档"
#   与"每档至少作答 2 题"互相矛盾（降档路径只作答 1 题即离开）。落地取对称口径：
#   连对 2 题升档、连错 2 题降档、1 对 1 错（作答满 2 题）即在该档定档。
# - 出题完全确定性（无随机）：当前档未作答题中，按 词汇→语法→理解 全局轮转取
#   题库顺序第一题。同一轨迹多次重放结果一致，可严格校验客户端作答顺序。
# - 无状态：每步全量重放 answers 轨迹，服务端不存会话，answer_key 不出服务端。

CAT_START_LEVEL = "A2"   # 起点：四档中间档（A1 之上、B1 之下）
CAT_STREAK = 2           # 连对升档 / 连错降档的连击阈值
CAT_MAX_PER_LEVEL = 2    # 同一档至多作答题数（封顶；也是每档的最少作答证据数）
CAT_RETEST_DAYS = 90     # 定期重测提醒间隔（3 个月）

CAT_RULES_ZH = (
    "CAT 自适应规则：从 A2 起步；当前档连续答对 2 题升一档（B2 封顶），"
    "连续答错 2 题降一档（A1 保底）；同一档作答满 2 题仍未触发升降（1 对 1 错）"
    "即在该档定档；升/降档进入已作答满 2 题的档位时立即定档（重访）。"
)


def _cat_select(questions: list, used_ids: set, level: str, offset: int) -> dict | None:
    """CAT 出题选择：当前档未作答题中，按 词汇→语法→理解（全局轮转 offset）取首个。

    确定性无随机；offset 取"已作答总数"，使一次完整自适应流程尽量覆盖三种技能。
    当前档已无可用题时返回 None（正式题库每档 15 题不会触发，仅作降级防御）。
    """
    pool = [q for q in questions if q["level"] == level and q["id"] not in used_ids]
    if not pool:
        return None
    n_skills = len(SKILL_ORDER)
    for step in range(n_skills):
        skill = SKILL_ORDER[(offset + step) % n_skills]
        for q in pool:
            if q["skill"] == skill:
                return q
    return pool[0]  # 理论不可达（_valid_question 保证 skill ∈ SKILLS），兜底取题库顺序


def _cat_decision(rule: str, detail_zh: str, **extra) -> dict:
    """判定规则命中记录：规则名 + 中文说明（+ 升降档 from/to 等）。"""
    return {"rule": rule, "detail_zh": detail_zh, **extra}


def cat_evaluate(questions: list, answers: list) -> dict:
    """CAT 自适应定级引擎（纯函数）：按已给作答轨迹重放出题与升降档判定。

    返回：
    - 未定档：{"finished": False, "level": 当前档, "asked": 已答数, "trail": [...],
      "decisions": [...], "next_question": 下一题（题库原对象，调用方须做公开投影）,
      "rules_zh": 规则文案}
    - 已定档：{"finished": True, "level", "asked", "correct", "rate", "weak_skill",
      "start_level", "trail", "decisions", "level_counts", "rules_zh"}

    轨迹非法（答案顺序与服务端出题不一致 / 重复 id / 定档后仍有作答）抛 ValueError，
    由 API 层转换为 400；纯函数不做 API 入参类型校验（越界 answer_idx 自然判错）。
    """
    if not questions:
        raise ValueError("题库为空，无法自适应定级")
    if not isinstance(answers, list):
        raise ValueError("answers 必须是列表")

    level_idx = LEVELS.index(CAT_START_LEVEL)
    used_ids: set = set()
    trail: list = []
    decisions: list = []
    streak_ok = 0
    streak_bad = 0
    finished = False

    def answered_at(lv: str) -> int:
        return sum(1 for t in trail if t["level"] == lv)

    for seq, answer in enumerate(answers, start=1):
        if finished:
            raise ValueError(f"自适应定级已在第 {len(trail)} 题后定档，轨迹多出 {len(answers) - len(trail)} 个作答")
        if not isinstance(answer, dict):
            raise ValueError("answers 元素必须是对象")
        current = LEVELS[level_idx]
        q = _cat_select(questions, used_ids, current, len(trail))
        if q is None:  # 当前档题量耗尽（降级防御）：就地定档
            decisions.append(_cat_decision(
                "无题可出定档", f"{current} 档已无可用题，就地定档 {current}。", level=current))
            finished = True
            break
        answer_id = answer.get("id")
        if answer_id != q["id"]:
            raise ValueError(f"作答顺序与自适应出题不一致：期望 {q['id']}，实际 {answer_id}")
        used_ids.add(q["id"])
        correct = answer.get("answer_idx") == q["answer_idx"]
        trail.append({
            "seq": seq,
            "id": q["id"],
            "level": q["level"],
            "skill": q["skill"],
            "answer_idx": answer.get("answer_idx"),
            "correct": bool(correct),
        })

        if correct:
            streak_ok += 1
            streak_bad = 0
        else:
            streak_bad += 1
            streak_ok = 0

        if streak_ok >= CAT_STREAK:
            if level_idx == len(LEVELS) - 1:  # B2 封顶
                decisions.append(_cat_decision(
                    "顶格定档",
                    f"B2 已是最高档且连续答对 2 题（{trail[-2]['id']}、{trail[-1]['id']}）→ 定档 B2。",
                    level="B2"))
                finished = True
            else:
                target = LEVELS[level_idx + 1]
                level_idx += 1
                streak_ok = streak_bad = 0  # 换档即清零：连击只统计同一档内的连续作答
                decisions.append(_cat_decision(
                    "连对升档",
                    f"{current} 连续答对 2 题（{trail[-2]['id']}、{trail[-1]['id']}）→ 升入 {target}。",
                    **{"from": current, "to": target}))
                if answered_at(target) >= CAT_MAX_PER_LEVEL:  # 重访定档
                    decisions.append(_cat_decision(
                        "重访定档",
                        f"回到 {target}：该档此前已作答满 {CAT_MAX_PER_LEVEL} 题，"
                        f"升档与降档证据并存 → 定档 {target}。",
                        level=target))
                    finished = True
        elif streak_bad >= CAT_STREAK:
            if level_idx == 0:  # A1 保底
                decisions.append(_cat_decision(
                    "保底定档",
                    f"A1 已是最低档且连续答错 2 题（{trail[-2]['id']}、{trail[-1]['id']}）→ 保底定档 A1。",
                    level="A1"))
                finished = True
            else:
                target = LEVELS[level_idx - 1]
                level_idx -= 1
                streak_ok = streak_bad = 0  # 换档即清零：连击只统计同一档内的连续作答
                decisions.append(_cat_decision(
                    "连错降档",
                    f"{current} 连续答错 2 题（{trail[-2]['id']}、{trail[-1]['id']}）→ 降入 {target}。",
                    **{"from": current, "to": target}))
                if answered_at(target) >= CAT_MAX_PER_LEVEL:  # 重访定档
                    decisions.append(_cat_decision(
                        "重访定档",
                        f"回到 {target}：该档此前已作答满 {CAT_MAX_PER_LEVEL} 题，"
                        f"升档与降档证据并存 → 定档 {target}。",
                        level=target))
                    finished = True
        elif answered_at(current) >= CAT_MAX_PER_LEVEL:  # 1 对 1 错：混合表现
            decisions.append(_cat_decision(
                "混合定档",
                f"{current} 作答满 {CAT_MAX_PER_LEVEL} 题且未触发升/降档（1 对 1 错）→ 定档 {current}。",
                level=current))
            finished = True

    level_counts = {lv: answered_at(lv) for lv in LEVELS}
    if not finished:
        # 未定档：给出下一题；当前档题量耗尽则就地定档（降级防御）
        nxt = _cat_select(questions, used_ids, LEVELS[level_idx], len(trail))
        if nxt is not None:
            return {
                "finished": False,
                "level": LEVELS[level_idx],
                "asked": len(trail),
                "trail": trail,
                "decisions": decisions,
                "level_counts": level_counts,
                "next_question": nxt,
                "rules_zh": CAT_RULES_ZH,
            }
        decisions.append(_cat_decision(
            "无题可出定档", f"{LEVELS[level_idx]} 档已无可用题，就地定档 {LEVELS[level_idx]}。",
            level=LEVELS[level_idx]))

    correct_n = sum(1 for t in trail if t["correct"])
    final_level = LEVELS[level_idx]
    rate = round(correct_n / len(trail), 4) if trail else 0.0
    return {
        "finished": True,
        "level": final_level,
        "asked": len(trail),
        "correct": correct_n,
        "rate": rate,
        "weak_skill": weak_skill(trail),
        "start_level": CAT_START_LEVEL,
        "trail": trail,
        "decisions": decisions,
        "level_counts": level_counts,
        "rules_zh": CAT_RULES_ZH,
    }


def explain_adaptive_vs_full(cat_result: dict, full_result: dict) -> str:
    """TASK-0080 验收：自适应定级与全量测试结果偏差可解释。

    两次结果一致 → 互相印证；不一致属预期（CAT 每档至多 2 题、总题量小，抽样误差大），
    写明规则：以题量更大的全量测试为定档依据，1 档以内差距视为正常抽样波动。
    """
    cat_level = cat_result.get("level") if isinstance(cat_result, dict) else None
    full_level = full_result.get("level") if isinstance(full_result, dict) else None
    if not cat_level or not full_level:
        return "定级结果缺少 level 字段，无法对照解释。"
    asked = cat_result.get("asked") or len(cat_result.get("trail") or [])
    if cat_level == full_level:
        return (
            f"自适应定级与全量测试结果一致（{cat_level}）：CAT 抽样 {asked} 题"
            f"（每档至多 {CAT_MAX_PER_LEVEL} 题）即可定位，与全量测试口径互相印证，结果可信。"
        )
    direction = (
        "自适应抽样恰好命中强项、每档仅 2 题未覆盖到短板"
        if WEIGHT.get(cat_level, 0) > WEIGHT.get(full_level, 0)
        else "自适应抽样恰好命中薄弱点、其余题目在全量测试中弥补了短板"
    )
    return (
        f"自适应定级为 {cat_level}（抽样 {asked} 题），全量测试为 {full_level}，"
        f"两者不一致属预期：CAT 每档至多作答 {CAT_MAX_PER_LEVEL} 题、总题量小，存在抽样误差——{direction}。"
        f"规则：以题量更大的全量测试（{full_level}）为定档依据，两次结果相差 1 档以内视为正常抽样波动。"
    )


def next_retest_at(last_taken_at: str | None = None, days: int = CAT_RETEST_DAYS,
                   now: str | None = None) -> str:
    """定期重测提醒：以上次定级时间（缺省当前时刻）+ days 天，UTC ISO8601 秒精度 + Z。

    last_taken_at / now 须为 db.now_iso() 同款格式（%Y-%m-%dT%H:%M:%SZ）；
    解析失败按无上次记录处理（回落当前时刻），不抛异常。
    """
    base: datetime | None = None
    for candidate in (last_taken_at, now):
        if candidate:
            try:
                base = datetime.strptime(candidate, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                base = None
        if base is not None:
            break
    if base is None:
        base = datetime.now(timezone.utc)
    return (base + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
