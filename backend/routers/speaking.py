"""v4.0 说得出口 · 口语四维体检第一增量（TASK-0080）：聚合层 + 体检报告 API。

MASTER_PLAN §5 v4.0：口语四维体检报告，数据全部来自既有积累——
- 流利度 = ASR 词级时间戳算语速（词/分钟）与停顿分布
- 准确度 = 对话重述（recast）触发率趋势（按时间窗）
- 复杂度 = 词汇多样性（unique/total）+ 句式多样性
- 互动性 = 对话轮次维持（平均轮数/会话）

数据源现状（诚实边界）：
- 准确度 / 复杂度 / 互动性 ← dialogue_turns 真实对话轮（role='user' 且 created_at IS NOT NULL，
  种子预置行 created_at IS NULL 天然排除）；
- 流利度 ← 词级时间戳。TASK-0086 起跟读评分脱敏数值已落库（pron_score_logs，纯 {start,end}
  数值对，无音频/转写/法语词文本），本端点读回 → fluency_from_timings 接线出分；
  无有效记录时仍诚实降级 status='数据积累中'（不出假分），另给 xp_events(source='shadow')
  的练习足迹作积累证据（只展示不计分）。

车道边界（docs/MASTER_PLAN.md §4）：
- speaking_reports 快照表在本模块 init_tables() 内自建，不动 db.py 公共区；
- pron_coach.py 只读复用（normalize_words 归一化口径与其保持一致，不改他人车道文件）；
- ROADMAP_DEFS 不在此点亮（集成会话负责）；零 GLM/网络调用（纯数据聚合）。
- B1 内部判据与阈值依据：docs/SPEAKING_B1_CRITERIA.md（与本模块同增量产出）。

阈值常量说明：WPM/停顿口径镜像 pron_coach.score_pronunciation 的维度 2
（舒适语速 90–260 wpm、gap>0.5s 计停顿——2026-11-21 TASK-0085 阈值校准后口径），
保证「体检报告」与「跟读即时分」不互相矛盾。
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone

from fastapi import APIRouter, Depends

import db
import pron_coach
from common import current_uid, logger, ok

router = APIRouter()

# ---------------------------------------------------------------- 判据常量（详见 docs/SPEAKING_B1_CRITERIA.md）

STATUS_PENDING = "数据积累中"

WPM_COMFORT_LOW = 90      # 法语舒适语速下限（同 pron_coach 维度2口径）
WPM_COMFORT_HIGH = 260    # 上限（TASK-0085 校准：覆盖标准 TTS 实测 178-235，法语母语 ~200wpm）
PAUSE_GAP_SEC = 0.5       # 词间隙超过该值计一次停顿（TASK-0085 校准：容忍 TTS 呼吸间隙）
PAUSE_PENALTY_EACH = 12   # 每次停顿扣分
PAUSE_PENALTY_CAP = 40    # 停顿扣分封顶
SPEED_PENALTY_CAP = 30    # 语速偏离扣分封顶
FLU_MIN_RECORDS = 1       # 时间戳记录少于该数 → 降级

ACC_MIN_USER_TURNS = 5    # 用户轮少于该数 → 准确度降级
ACC_WINDOW_DAYS = 7       # 趋势时间窗宽度
TREND_BAND = 0.05         # 窗间触发率差超过该值才判趋势

CPX_MIN_TURNS = 3         # 发言轮少于该数 → 复杂度降级
CPX_MIN_WORDS = 30        # 总词数少于该数 → 降级（TTR 样本太小不可信）
TTR_LOW = 0.15            # TTR 线性映射 0 分点（B1 判据文档同源）
TTR_HIGH = 0.60           # TTR 线性映射 100 分点

SESSION_GAP_MINUTES = 30  # 用户发言间隔超过 30 分钟视为新会话
ENG_MIN_SESSIONS = 2      # 会话数少于该数 → 互动性降级（单会话看不出"维持"）
ENGAGE_TARGET_TURNS = 8.0  # 平均轮数/会话 达到 8 记满分（B1 内部线 6）

# 综合分权重：准确度最高（沟通可懂性优先），其余三维均衡
WEIGHTS = {"fluency": 0.25, "accuracy": 0.30, "complexity": 0.25, "engagement": 0.20}

DIM_NAMES = {
    "fluency": "流利度",
    "accuracy": "准确度",
    "complexity": "复杂度",
    "engagement": "互动性",
}

SOURCES = {
    "fluency": "跟读评分脱敏数值（pron_score_logs 的 {start,end} 数值对，无音频/任何文本）算语速与停顿；"
               "无有效记录时仅展示发音教练练习足迹（xp_events source=shadow，不计分）",
    "accuracy": "对话重述记录：dialogue_turns 触发纠错的轮数（role='assistant' AND is_correction=1）"
                "占真实用户发言轮（role='user'）的比例，按 7 天时间窗看趋势",
    "complexity": "用户发言文本（dialogue_turns.role='user' 的 fr）：词汇多样性 unique/total（TTR）"
                  "+ 句式四类（陈述/疑问/感叹/复合）覆盖度",
    "engagement": "用户发言轮（dialogue_turns.role='user'）按 30 分钟无发言间隔聚成会话 → 平均轮数/会话",
}

PATTERN_TYPES = ("statement", "question", "exclamation", "compound")

# 疑问句首词（normalize_words 归一化后：去重音小写、撇号移除 → qu'est-ce → questce）
_INTERROGATIVE_STARTS = {
    "questce", "qui", "que", "quoi", "ou", "quand", "comment", "pourquoi",
    "combien", "quel", "quelle", "quels", "quelles",
}
# 复合句连接词（词内匹配，归一化后）
_CONNECTIVES = {"et", "mais", "donc", "car", "ou", "si", "comme", "parce"}


# ---------------------------------------------------------------- 小工具

def _r1(x) -> float | None:
    return None if x is None else round(float(x), 1)


def _r3(x) -> float | None:
    return None if x is None else round(float(x), 3)


def _parse_ts(value) -> datetime | None:
    """ISO8601Z（db.now_iso 口径 %Y-%m-%dT%H:%M:%SZ）→ aware datetime；坏值返回 None。"""
    try:
        return datetime.strptime(str(value), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _dim(key: str) -> dict:
    """维度骨架：无数据即诚实降级（score=None + status=数据积累中），绝不出假分。"""
    return {
        "key": key,
        "name": DIM_NAMES[key],
        "weight": WEIGHTS[key],
        "source": SOURCES[key],
        "score": None,
        "status": STATUS_PENDING,
        "metrics": {},
    }


def _window_label(idx: int) -> str:
    return "近7天" if idx == 0 else f"{idx * 7 + 1}–{(idx + 1) * 7}天前"


# ---------------------------------------------------------------- 流利度（词级时间戳 → 语速/停顿）

def _fluency_of_record(words: list) -> dict | None:
    """单条词级时间戳记录 → {wpm, pauses, span_sec, words, score}；时间戳不足返回 None。

    口径与 pron_coach.score_pronunciation 维度 2 一致：语速落 90–260 wpm 不扣分，
    偏离按 (差值/3 或 /6) 扣（封顶 30）；gap>0.5s 计停顿，每次扣 12（封顶 40）。
    """
    timed = []
    for w in words or []:
        try:
            s, e = float(w.get("start")), float(w.get("end"))
        except (TypeError, ValueError, AttributeError):
            continue
        if e > s:
            timed.append((s, e))
    if len(timed) < 2:
        return None
    timed.sort()
    span = timed[-1][1] - timed[0][0]
    if span <= 0:
        return None
    wpm = 60.0 * len(timed) / span
    gaps = [timed[k + 1][0] - timed[k][1] for k in range(len(timed) - 1)]
    pauses = sum(1 for g in gaps if g > PAUSE_GAP_SEC)
    if wpm < WPM_COMFORT_LOW:
        speed_penalty = min(SPEED_PENALTY_CAP, int((WPM_COMFORT_LOW - wpm) / 3))
    elif wpm > WPM_COMFORT_HIGH:
        speed_penalty = min(SPEED_PENALTY_CAP, int((wpm - WPM_COMFORT_HIGH) / 6))
    else:
        speed_penalty = 0
    score = max(0, 100 - min(PAUSE_PENALTY_CAP, pauses * PAUSE_PENALTY_EACH) - speed_penalty)
    return {"wpm": wpm, "pauses": pauses, "span_sec": span, "words": len(timed), "score": score}


def fluency_from_timings(records: list, shadow_evidence: dict | None = None) -> dict:
    """流利度聚合：records = ASR 词级时间戳数组列表（[ [{word,start,end},…], … ]）。

    无有效记录 → 诚实降级（score=None/status=数据积累中）；
    shadow_evidence 为发音教练练习足迹（可选），只透传展示、永不参与计分。
    """
    dim = _dim("fluency")
    dim["practice_footprint"] = shadow_evidence or {}
    per = [r for r in (_fluency_of_record(x) for x in (records or [])) if r]
    if len(per) < FLU_MIN_RECORDS:
        dim["metrics"] = {"records": len(per)}
        return dim

    pause_histogram = {"0": 0, "1-2": 0, "3-5": 0, "6+": 0}
    for r in per:
        p = r["pauses"]
        bucket = "0" if p == 0 else "1-2" if p <= 2 else "3-5" if p <= 5 else "6+"
        pause_histogram[bucket] += 1

    dim["score"] = round(statistics.fmean(r["score"] for r in per))
    dim["status"] = "ok"
    dim["metrics"] = {
        "records": len(per),
        "mean_wpm": _r1(statistics.fmean(r["wpm"] for r in per)),
        "mean_pauses_per_min": _r1(
            statistics.fmean(60.0 * r["pauses"] / r["span_sec"] for r in per)
        ),
        "pause_histogram": pause_histogram,
        "records_detail": [
            {"wpm": _r1(r["wpm"]), "pauses": r["pauses"], "score": r["score"]} for r in per
        ],
        "thresholds": {
            "wpm_comfort": [WPM_COMFORT_LOW, WPM_COMFORT_HIGH],
            "pause_gap_sec": PAUSE_GAP_SEC,
        },
    }
    return dim


# ---------------------------------------------------------------- 准确度（recast 触发率趋势）

def accuracy_from_recasts(user_turns: list, recast_rows: list,
                          window_days: int = ACC_WINDOW_DAYS) -> dict:
    """准确度聚合：recast 触发率 + 按时间窗趋势。

    user_turns / recast_rows 均为含 created_at（ISO8601Z）的 dict 列表。
    时间窗：以最近一条发言为锚往回每 window_days 一窗（0=近7天，1=8–14天前…）；
    触发率越低越准：score = 100 × (1 − 总触发率)；坏时间戳行计入总数、不入窗（unknown_time_turns）。
    用户轮 < ACC_MIN_USER_TURNS → 诚实降级。
    """
    dim = _dim("accuracy")
    user_turns = user_turns or []
    recast_rows = recast_rows or []
    n_user, n_recast = len(user_turns), len(recast_rows)
    ts_user = [t for t in (_parse_ts(r.get("created_at")) for r in user_turns) if t]
    ts_recast = [t for t in (_parse_ts(r.get("created_at")) for r in recast_rows) if t]

    windows_map: dict[int, dict] = {}
    anchor = None
    if ts_user:
        anchor = max(ts_user)
        if ts_recast:
            anchor = max(anchor, max(ts_recast))
        for t in ts_user:
            idx = int((anchor - t).total_seconds() // (window_days * 86400))
            windows_map.setdefault(idx, {"user_turns": 0, "recasts": 0})
            windows_map[idx]["user_turns"] += 1
        for t in ts_recast:
            idx = int((anchor - t).total_seconds() // (window_days * 86400))
            windows_map.setdefault(idx, {"user_turns": 0, "recasts": 0})
            windows_map[idx]["recasts"] += 1

    windows = []
    for idx in sorted(windows_map):
        w = windows_map[idx]
        windows.append({
            "label": _window_label(idx),
            "user_turns": w["user_turns"],
            "recasts": w["recasts"],
            "trigger_rate": _r3(w["recasts"] / w["user_turns"]) if w["user_turns"] else None,
        })

    overall_rate = (n_recast / n_user) if n_user else None
    recent = windows_map.get(0)
    older = [w for i, w in windows_map.items() if i > 0 and w["user_turns"] > 0]
    older_turns = sum(w["user_turns"] for w in older)
    older_recasts = sum(w["recasts"] for w in older)
    older_rate = (older_recasts / older_turns) if older_turns else None
    if not recent or recent["user_turns"] == 0 or older_rate is None:
        trend = "insufficient"
    elif recent["recasts"] / recent["user_turns"] < older_rate - TREND_BAND:
        trend = "improving"
    elif recent["recasts"] / recent["user_turns"] > older_rate + TREND_BAND:
        trend = "worsening"
    else:
        trend = "flat"

    dim["metrics"] = {
        "total_user_turns": n_user,
        "total_recasts": n_recast,
        "trigger_rate": _r3(overall_rate),
        "windows": windows,
        "trend": trend,
        "unknown_time_turns": n_user - len(ts_user),
        "min_turns_required": ACC_MIN_USER_TURNS,
    }
    if n_user >= ACC_MIN_USER_TURNS and overall_rate is not None:
        dim["score"] = round(100 * (1 - overall_rate))
        dim["status"] = "ok"
    return dim


# ---------------------------------------------------------------- 复杂度（词汇多样性 + 句式多样性）

def _classify_sentence(text) -> str:
    """单句句式分类（优先级：疑问 > 感叹 > 复合 > 陈述；启发式口径见 B1 判据文档）。"""
    t = str(text or "")
    if "?" in t:
        return "question"
    if "!" in t:
        return "exclamation"
    toks = pron_coach.normalize_words(t)
    if toks and toks[0] in _INTERROGATIVE_STARTS:
        return "question"
    if any(tok in _CONNECTIVES for tok in toks):
        return "compound"
    return "statement"


def complexity_from_turns(user_turns: list) -> dict:
    """复杂度聚合：词汇多样性 TTR（unique/total，归一化复用 pron_coach.normalize_words）
    + 句式多样性（四类覆盖度）。综合分 = 0.6 × TTR 分 + 0.4 × 句式覆盖分。
    发言轮 < CPX_MIN_TURNS 或总词 < CPX_MIN_WORDS → 诚实降级（TTR 小样本不可信）。
    """
    dim = _dim("complexity")
    texts = [str(r.get("fr") or "") for r in (user_turns or [])]
    words: list[str] = []
    for t in texts:
        words.extend(pron_coach.normalize_words(t))
    total, unique = len(words), len(set(words))
    ttr = (unique / total) if total else None
    pattern_counts: dict[str, int] = {}
    for t in texts:
        k = _classify_sentence(t)
        pattern_counts[k] = pattern_counts.get(k, 0) + 1
    variety = (len(pattern_counts) / len(PATTERN_TYPES)) if texts else 0.0

    dim["metrics"] = {
        "turns": len(texts),
        "total_words": total,
        "unique_words": unique,
        "ttr": _r3(ttr),
        "pattern_counts": pattern_counts,
        "pattern_types_covered": len(pattern_counts),
        "pattern_variety": _r3(variety),
        "mean_words_per_turn": _r1(total / len(texts)) if texts else None,
        "thresholds": {"ttr_low": TTR_LOW, "ttr_high": TTR_HIGH,
                       "min_turns": CPX_MIN_TURNS, "min_words": CPX_MIN_WORDS},
    }
    if len(texts) >= CPX_MIN_TURNS and total >= CPX_MIN_WORDS and ttr is not None:
        lex_score = max(0.0, min(100.0, (ttr - TTR_LOW) / (TTR_HIGH - TTR_LOW) * 100))
        dim["score"] = round(0.6 * lex_score + 0.4 * variety * 100)
        dim["status"] = "ok"
    return dim


# ---------------------------------------------------------------- 互动性（轮次维持）

def engagement_from_turns(user_turns: list,
                          gap_minutes: int = SESSION_GAP_MINUTES) -> dict:
    """互动性聚合：用户发言按时间间隔聚成会话（gap > gap_minutes 切分），看平均轮数/会话。

    场景切换不切会话（只看时间连续性）；坏时间戳行不计入会话（unknown_time_turns）。
    会话数 < ENG_MIN_SESSIONS → 诚实降级（单会话看不出"维持"）。
    score = min(100, 平均轮数 / ENGAGE_TARGET_TURNS × 100)。
    """
    dim = _dim("engagement")
    user_turns = user_turns or []
    ts = sorted(t for t in (_parse_ts(r.get("created_at")) for r in user_turns) if t)
    sessions: list[int] = []
    cur = 0
    for prev, nxt in zip(ts, ts[1:]):
        cur += 1
        if (nxt - prev).total_seconds() > gap_minutes * 60:
            sessions.append(cur)
            cur = 0
    if ts:
        cur += 1  # 最后一段（单轮会话也计数）
        sessions.append(cur)

    n_sessions = len(sessions)
    avg = statistics.fmean(sessions) if sessions else None
    dim["metrics"] = {
        "sessions": n_sessions,
        "total_user_turns": len(ts),
        "avg_turns_per_session": _r1(avg),
        "max_turns_in_session": max(sessions) if sessions else 0,
        "unknown_time_turns": len(user_turns) - len(ts),
        "session_gap_minutes": gap_minutes,
        "target_turns_per_session": ENGAGE_TARGET_TURNS,
    }
    if n_sessions >= ENG_MIN_SESSIONS and avg is not None:
        dim["score"] = round(min(100.0, avg / ENGAGE_TARGET_TURNS * 100))
        dim["status"] = "ok"
    return dim


# ---------------------------------------------------------------- 综合与 CEFR 参考档

def cefr_ref_from_score(score) -> str:
    """综合分 → CEFR 口语参考档（内部判据映射，非考试结论；B2+ 需真人实践，不映射）。"""
    if score is None:
        return STATUS_PENDING
    if score >= 85:
        return "B1"
    if score >= 70:
        return "A2+"
    if score >= 55:
        return "A2"
    if score >= 40:
        return "A1+"
    return "A1"


def build_report(user_id: int, dimensions: dict) -> dict:
    """四维 → 报告体：综合分只对有数据的维度加权；有效维 < 2 时不出综合分（诚实降级）。"""
    valid = {k: d["score"] for k, d in dimensions.items() if d.get("score") is not None}
    overall = None
    if len(valid) >= 2:
        wsum = sum(WEIGHTS[k] for k in valid)
        overall = round(sum(WEIGHTS[k] * s for k, s in valid.items()) / wsum)
    if overall is None:
        note = "有效维度不足 2 个，暂不出综合分与参考档；继续积累对话与跟读数据后会自动点亮"
    elif len(valid) < len(dimensions):
        note = "综合分仅对有数据的维度加权（缺数据的维度未计入），数据补齐后口径会变化"
    else:
        note = "四维全量加权平均"
    return {
        "user_id": user_id,
        "generated_at": db.now_iso(),
        "overall": {
            "score": overall,
            "cefr_ref": cefr_ref_from_score(overall),
            "valid_dimensions": sorted(valid),
            "weights": dict(WEIGHTS),
            "note": note,
        },
        "dimensions": dimensions,
        "honesty": {
            "cefr_disclaimer": "CEFR 参考档由内部四维判据映射，仅供学习参考，不是考试结论",
            "b2_boundary": "B2 及以上需真人交流实践验证，本产品不做判断（MASTER_PLAN v4.0 诚实边界）",
            "b1_criteria_doc": "docs/SPEAKING_B1_CRITERIA.md",
        },
    }


# ---------------------------------------------------------------- 快照表（模块自建，不动 db.py 公共区）

def init_tables() -> None:
    """幂等建 speaking_reports（报告快照）；失败不阻断启动（报告端点仍可实时返回）。"""
    try:
        conn = db.get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS speaking_reports (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id         INTEGER NOT NULL DEFAULT 1,
                    overall_score   REAL,
                    cefr_ref        TEXT,
                    dimensions_json TEXT NOT NULL,
                    created_at      TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_speaking_reports_user
                    ON speaking_reports (user_id, created_at);
                """
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 — 快照是增益功能，不阻断启动
        logger.warning("speaking_reports 建表异常（报告快照将不可用）：%s", exc)


# ---------------------------------------------------------------- 端点

def _shadow_footprint(rows: list) -> dict:
    """发音教练练习足迹（xp_events source='shadow'，detail=band）：只展示不计分。"""
    by_band: dict[str, int] = {}
    for r in rows or []:
        band = str(r.get("detail") or "unknown")
        by_band[band] = by_band.get(band, 0) + int(r.get("n") or 0)
    return {"attempts_by_band": by_band, "total": sum(by_band.values())}


def _fetch(conn, sql: str, params: tuple) -> list[dict]:
    """单块查询降级：缺表/坏行/断连都按"无数据"处理，绝不 500。"""
    if conn is None:
        return []
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    except Exception as exc:  # noqa: BLE001 — 单块失败只影响该数据源
        logger.warning("speaking 报告查询降级（%s…）：%s", sql[:46], exc)
        return []


@router.get("/api/speaking/report")
async def speaking_report(uid: int = Depends(current_uid)):
    """GET 口语四维体检报告：聚合既有数据 → 四维分 + CEFR 参考档，并落快照 speaking_reports。

    - 体检是纯数据聚合（零 GLM/网络调用）；任何数据块失败都按该维无数据诚实降级。
    - GET 但带副作用：每次调用写一条快照（显式动作、量极小）；快照失败不阻断返回。
    - 流利度读 pron_score_logs 脱敏数值对（TASK-0086）；无有效记录时诚实降级，见模块 docstring。
    """
    init_tables()  # 幂等兜底：启动钩子失败/独立调用端点时快照仍可用

    conn = None
    try:
        conn = db.get_conn()
    except Exception as exc:  # noqa: BLE001 — DB 断连时全维降级
        logger.warning("speaking 报告：DB 连接失败，全维降级：%s", exc)

    user_turns = _fetch(
        conn,
        "SELECT scene_id, fr, created_at FROM dialogue_turns "
        "WHERE user_id = ? AND role = 'user' AND created_at IS NOT NULL ORDER BY id ASC",
        (uid,),
    )
    recast_rows = _fetch(
        conn,
        "SELECT scene_id, recast_of, created_at FROM dialogue_turns "
        "WHERE user_id = ? AND role = 'assistant' AND is_correction = 1 AND created_at IS NOT NULL",
        (uid,),
    )
    shadow_rows = _fetch(
        conn,
        "SELECT detail, COUNT(*) AS n FROM xp_events WHERE user_id = ? AND source = 'shadow' "
        "GROUP BY detail",
        (uid,),
    )
    timing_rows = _fetch(
        conn,
        "SELECT timings_json FROM pron_score_logs WHERE user_id = ? ORDER BY id ASC",
        (uid,),
    )
    if conn is not None:
        conn.close()

    # TASK-0086 流利度接线：跟读评分脱敏数值落库（pron_score_logs，纯 {start,end} 数值对）→ 读回出分。
    # 口径说明：fluency_from_timings 内部（_fluency_of_record）只消费 start/end 数值、从不读
    # word 文本，故落库结构 [{"start":…,"end":…}] 直接 json.loads 即为所需 [[{start,end},…]]，
    # 全程零文本（落库侧 routers/pron_coach.py 提取时已丢弃 word 字段）。缺表/坏行按无数据降级。
    timing_records: list = []
    for row in timing_rows:
        try:
            parsed = json.loads(row.get("timings_json") or "[]")
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, list):
            timing_records.append(parsed)

    dimensions = {
        "fluency": fluency_from_timings(timing_records, _shadow_footprint(shadow_rows)),
        "accuracy": accuracy_from_recasts(user_turns, recast_rows),
        "complexity": complexity_from_turns(user_turns),
        "engagement": engagement_from_turns(user_turns),
    }
    payload = build_report(uid, dimensions)

    snapshot_id = None
    try:
        conn2 = db.get_conn()
        try:
            cur = conn2.execute(
                "INSERT INTO speaking_reports (user_id, overall_score, cefr_ref, dimensions_json, "
                "created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    uid,
                    payload["overall"]["score"],
                    payload["overall"]["cefr_ref"],
                    json.dumps(dimensions, ensure_ascii=False),
                    db.now_iso(),
                ),
            )
            conn2.commit()
            snapshot_id = cur.lastrowid
        finally:
            conn2.close()
    except Exception as exc:  # noqa: BLE001 — 快照失败报告照常返回
        logger.warning("speaking 快照落库失败（报告照常返回）：%s", exc)

    payload["snapshot_id"] = snapshot_id

    # 历史快照列表（最近 10 条，倒序）：验收项「快照累积，历史可见」（TASK-0080 D2）
    try:
        conn3 = db.get_conn()
        try:
            rows = conn3.execute(
                "SELECT overall_score, cefr_ref, created_at FROM speaking_reports "
                "WHERE user_id = ? ORDER BY id DESC LIMIT 10",
                (uid,),
            ).fetchall()
        finally:
            conn3.close()
        payload["history"] = [
            {"overall_score": r[0], "cefr_ref": r[1], "created_at": r[2]} for r in rows
        ]
    except Exception as exc:  # noqa: BLE001 — 历史是增益功能，失败不阻断报告
        logger.warning("speaking 历史快照读取失败（报告照常返回）：%s", exc)

    return ok(payload)
