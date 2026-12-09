"""构建期生成前端只读公开语料：frontend/js/generated/static-data.js。

只导出白名单字段；任何敏感键（答案/评分细则/中文解析）进入公开对象立即 fail-fast。
运行：python content_pipeline/export_static_data.py
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = ROOT / "data" / "input"
BACKEND_DIR = ROOT / "backend"
OUTPUT = ROOT / "frontend" / "js" / "generated" / "static-data.js"

SENSITIVE_KEYS = frozenset({
    "answer_idx", "answer", "answer_key", "rubric", "rubric_zh",
    "explanation_zh", "model_answer_fr", "password_hash",
})

ASSESSMENT_FIELDS = ("id", "level", "skill", "question", "options")
PAPER_SUMMARY_FIELDS = ("id", "exam_type", "title", "description_zh", "question_count", "total_points")
PUBLIC_FIELDS_BY_TYPE = {
    "choice": ("id", "type", "section", "prompt_fr", "audio_text", "options", "points"),
    "writing": ("id", "type", "section", "prompt_zh", "min_words", "points"),
    "speaking": ("id", "type", "section", "prompt_zh", "prompt_fr", "points"),
}
GRAMMAR_FIELDS = ("id", "tag", "tag_label", "level", "title", "summary", "examples", "patterns")
RULE_SUMMARY_FIELDS = ("id", "group", "title", "tier")
RULE_DETAIL_FIELDS = (
    "id", "group", "title", "description_zh", "examples",
    "audio_text", "shadow_text_fr", "shadow_mode", "tier", "tags", "focus", "patterns",
)
EXAMPLE_FIELDS = ("word_fr", "meaning_zh", "note_zh", "phonetic")

# TASK-0122 P5：VN 公开呈现投影（与 deploy_workbuddy_cloud 同构）。
VN_EVENT_FIELDS = ("id", "family", "weight", "scene_id", "choices",
                   "required_pattern_id", "channel", "slots", "conditions",
                   "character", "display")
VN_CONSENT_PATTERN_FIELDS = ("id", "channel", "min_hits")
VN_DISPLAY_FIELDS = ("intro_fr", "intro_cn", "npc_lines_fr", "npc_lines_cn",
                    "success_line_fr", "fail_line_fr")
VN_ENDING_FIELDS = ("title_zh", "title_fr", "ending_line_fr")
VN_TURN_MIN_FALLBACK = {"bibliotheque": 4, "nuit_deadline": 2}
VN_ERROR_MSGS_FALLBACK = {
    41001: "当前抉择不合法或步号跳步",
    41002: "内容/关系版本与存档不符，请刷新后再来",
    41003: "语言证据缺失或不匹配",
    41004: "这句话还没说出要求的意思，再试一次吧～",
    41005: "这句话越过了对方的边界，先停一停",
    41006: "同意闸门未通过（需要池内同意句）",
    41008: "无权访问这份存档",
    41009: "该对话轮已使用或不属于本局",
}


def fail(message: str) -> "NoReturn":
    raise SystemExit(f"[export_static_data] 失败：{message}")


def read_json(name: str) -> Any:
    path = INPUT_DIR / f"{name}.json"
    if not path.is_file():
        fail(f"缺少语料 {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        fail(f"无法解析 {path}: {exc}")


def backend_constant(module: str, name: str) -> Any:
    path = BACKEND_DIR / f"{module}.py"
    if not path.is_file():
        fail(f"缺少后端模块 {path}")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, ast.AnnAssign) else []
        )
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            try:
                return ast.literal_eval(node.value)
            except (ValueError, TypeError) as exc:
                fail(f"无法静态求值 {module}.{name}: {exc}")
    fail(f"{path} 中找不到常量 {name}")


def whitelist(obj: Any, fields: tuple[str, ...], label: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        fail(f"{label} 不是对象")
    missing = [f for f in fields if f not in obj]
    if missing:
        fail(f"{label} 缺少字段 {missing}")
    return {f: obj[f] for f in fields}


def assert_no_sensitive(value: Any, label: str) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in SENSITIVE_KEYS:
                fail(f"公开对象 {label} 含敏感键 {key!r}")
            assert_no_sensitive(child, f"{label}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            assert_no_sensitive(child, f"{label}[{i}]")


def vn_router_constant(name: str, fallback: dict[str, Any]) -> dict[str, Any]:
    """从 vn.py 静态读取展示常量；读不到退回冻结兜底，绝不猜判定结果。"""
    path = BACKEND_DIR / "routers" / "vn.py"
    if not path.is_file():
        return dict(fallback)
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError):
        return dict(fallback)
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, ast.AnnAssign) else []
        )
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            try:
                value = ast.literal_eval(node.value)
                return dict(value) if isinstance(value, dict) else dict(fallback)
            except (ValueError, TypeError):
                return dict(fallback)
    return dict(fallback)


def vn_event_character(event: dict, romanceable: set[str]) -> str | None:
    """与后端 _character_of 同口径：slots.character 中首个可攻略角色。"""
    for name in ((event.get("slots") or {}).get("character") or []):
        if isinstance(name, str) and name in romanceable:
            return name
    return None


def vn_display(event: dict, character: str | None) -> dict[str, Any]:
    """公开呈现字段：角色专属台词优先，缺省回退通用 text_template。

    绝不导出 required_utterance / groups / forbidden / effects 等判定字段。
    """
    text = event.get("text_template") or {}
    lines = ((event.get("character_lines") or {}).get(character) or {}) if character else {}
    if not isinstance(lines, dict):
        lines = {}
    npc_fr = lines.get("npc_lines_fr", text.get("npc_lines_fr") or [])
    npc_cn = lines.get("npc_lines_cn") or []
    display = {
        "intro_fr": lines.get("intro_fr", text.get("intro_fr") or ""),
        "intro_cn": lines.get("intro_cn", text.get("intro_cn") or ""),
        "npc_lines_fr": [str(x) for x in npc_fr if isinstance(x, str)],
        "npc_lines_cn": [str(x) for x in npc_cn if isinstance(x, str)],
        "success_line_fr": lines.get("success_line_fr", text.get("success_line_fr") or ""),
        "fail_line_fr": lines.get("fail_line_fr", text.get("fail_line_fr") or ""),
    }
    return whitelist(display, VN_DISPLAY_FIELDS, f"VN 呈现 {event.get('id')}/{character}")


def vn_defs() -> dict[str, Any]:
    """从冻结源生成 defs：判定字段白名单 + P5 只读呈现投影。"""
    events_doc = read_json("vn_events")
    affinity = read_json("vn_affinity")
    content_version = events_doc.get("content_version")
    affinity_config_version = affinity.get("affinity_config_version")
    if not isinstance(content_version, str) or not content_version:
        fail("vn_events.json 缺少顶层 content_version（S9 defs 必须原样下发）")
    if not isinstance(affinity_config_version, str) or not affinity_config_version:
        fail("vn_affinity.json 缺少顶层 affinity_config_version（S9 defs 必须原样下发）")
    romanceable = set(affinity.get("romanceable") or [])

    public_events = []
    for event in events_doc.get("events") or []:
        if not isinstance(event, dict) or not isinstance(event.get("id"), str):
            fail("vn_events.json 存在无 id 的 event")
        eid = event["id"]
        pattern = ((event.get("text_template") or {}).get("required_utterance") or {})
        conds = event.get("conditions") or {}
        conditions = {key: conds[key] for key in
                      ("cefr_min", "cefr_max", "level_min", "cooldown_days") if key in conds}
        character = vn_event_character(event, romanceable)
        row = {
            "id": eid,
            "family": event.get("family"),
            "weight": event.get("weight"),
            "scene_id": eid,
            "choices": [eid + ":continue"],
            "required_pattern_id": eid,
            "channel": pattern.get("channel"),
            "slots": sorted((event.get("slots") or {}).keys()),
            "conditions": conditions,
            "character": character,
            "display": vn_display(event, character),
        }
        public_events.append(whitelist(row, VN_EVENT_FIELDS, f"VN 事件 {eid}"))

    endings: dict[str, Any] = {}
    for char, text in ((events_doc.get("ending_template") or {}).get("character_text") or {}).items():
        if isinstance(text, dict):
            endings[char] = {k: text.get(k, "") for k in VN_ENDING_FIELDS}

    consent = affinity.get("consent_gate") or {}
    patterns = []
    for pattern in consent.get("required_patterns") or []:
        if not isinstance(pattern, dict):
            fail("vn_affinity.json consent_gate.required_patterns 存在非对象项")
        patterns.append({
            "id": pattern.get("id"),
            "channel": pattern.get("channel"),
            "min_hits": pattern.get("min_hits"),
        })
    pool_rows = [row for row in (consent.get("npc_agreement_pool") or [])
                 if isinstance(row, dict) and isinstance(row.get("text_id"), str)]
    pool = {row["text_id"] for row in pool_rows}
    agree_texts = {row["text_id"]: row.get("text", "") for row in pool_rows}
    return {
        "content_version": content_version,
        "affinity_config_version": affinity_config_version,
        "events": public_events,
        "characters": sorted(romanceable),
        "thresholds": {k: v for k, v in (affinity.get("thresholds") or {}).items()
                       if not str(k).startswith("_")},
        "cefr_gate": {k: v for k, v in (affinity.get("cefr_gate") or {}).items()
                      if not str(k).startswith("_")},
        "flag_whitelist": list(affinity.get("flag_whitelist") or []),
        "endings": endings,
        "consent": {
            "patterns": [{k: p.get(k) for k in VN_CONSENT_PATTERN_FIELDS} for p in patterns],
            "agree_text_ids": sorted(pool),
            "agree_texts": agree_texts,
        },
        "choice_id_format": "{event_id}:continue（等价：{event_id} / continue:{event_id}）",
        "turn_min": vn_router_constant("_TURN_MIN", VN_TURN_MIN_FALLBACK),
        "xp_rule": "min(本步通过 speech_act_match 的轮数 × 3, 12)，只读、零 xp_events 写入",
        "error_codes": vn_router_constant("_ERR_MSGS", VN_ERROR_MSGS_FALLBACK),
    }


def build() -> dict[str, Any]:
    questions = read_json("assessment_questions").get("questions")
    if not isinstance(questions, list):
        fail("assessment_questions.questions 不是数组")
    public_questions = [whitelist(q, ASSESSMENT_FIELDS, f"题目 {q.get('id')}") for q in questions]

    papers = read_json("exam_papers").get("papers")
    if not isinstance(papers, list):
        fail("exam_papers.papers 不是数组")
    summaries: list[dict[str, Any]] = []
    details: dict[str, Any] = {}
    for paper in papers:
        pid = paper.get("id") if isinstance(paper, dict) else None
        items = paper.get("questions") if isinstance(paper, dict) else None
        if not isinstance(pid, str) or not isinstance(items, list):
            fail(f"试卷结构非法：{pid}")
        summary = whitelist(paper, PAPER_SUMMARY_FIELDS[:4], f"试卷 {pid}")
        summary["question_count"] = len(items)
        summary["total_points"] = sum(int(q.get("points", 0)) for q in items if isinstance(q, dict))
        summaries.append(summary)
        public_questions_paper = []
        for q in items:
            allowed = PUBLIC_FIELDS_BY_TYPE.get(q.get("type")) if isinstance(q, dict) else None
            if not allowed:
                fail(f"试卷 {pid} 存在未知题型")
            public_questions_paper.append(whitelist(q, allowed, f"试卷题目 {q.get('id')}"))
        detail = dict(summary)
        detail["questions"] = public_questions_paper
        details[pid] = detail

    cards = read_json("grammar_cards").get("cards")
    if not isinstance(cards, list):
        fail("grammar_cards.cards 不是数组")
    error_tags = backend_constant("grammar", "ERROR_TAGS")
    public_cards = []
    for card in cards:
        row = whitelist(card, ("id", "tag", "level", "title", "summary", "examples", "patterns"), f"语法卡 {card.get('id')}")
        row["tag_label"] = error_tags.get(row["tag"], "")
        public_cards.append(whitelist(row, GRAMMAR_FIELDS, f"语法卡 {row['id']}"))
    if len(public_cards) > 50:
        fail(f"语法卡数量 {len(public_cards)} 超过 50")

    rules = read_json("pronunciation_rules").get("rules")
    if not isinstance(rules, list):
        fail("pronunciation_rules.rules 不是数组")
    rule_summaries = []
    rule_details = {}
    for rule in rules:
        rid = rule.get("id") if isinstance(rule, dict) else None
        if not isinstance(rid, str):
            fail("读音规则缺少 id")
        rule_summaries.append(whitelist(rule, RULE_SUMMARY_FIELDS, f"读音规则 {rid}"))
        detail = whitelist(rule, tuple(f for f in RULE_DETAIL_FIELDS if f in rule), f"读音规则 {rid}")
        detail["examples"] = [
            whitelist(ex, EXAMPLE_FIELDS, f"读音规则 {rid} 例词")
            for ex in rule.get("examples", [])
        ]
        rule_details[rid] = detail

    focus = read_json("pron_coach_focus")
    tags_meta = focus.get("tags_meta")
    if not isinstance(tags_meta, dict):
        fail("pron_coach_focus.tags_meta 不是对象")
    focus_tags = [
        whitelist({"key": key, "label": value.get("label") or value.get("name") or key},
                  ("key", "label"), f"focus tag {key}")
        if isinstance(value, dict) else {"key": key, "label": str(value)}
        for key, value in tags_meta.items()
    ]

    data = {
        "assessmentQuestions": public_questions,
        "examPapers": summaries,
        "examPaperDetails": details,
        "grammarCards": public_cards,
        "pronRules": rule_summaries,
        "pronRuleDetails": rule_details,
        "pronCoachTags": focus_tags,
        "roadmapDefs": backend_constant("common", "ROADMAP_DEFS"),
        "vnRoadmapDefs": backend_constant("common", "VN_ROADMAP_DEFS"),
        # TASK-0114/0122 VN 定义（S9 零网络 + P5 呈现）：从冻结源生成，避免重跑生成器丢失。
        "vnDefs": vn_defs(),
        "feedbackCategories": backend_constant("db", "FEEDBACK_CATEGORIES"),
        "grammarErrorTags": error_tags,
    }
    assert_no_sensitive(data, "static-data")
    return data


def main() -> None:
    data = build()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    OUTPUT.write_text(
        "// AUTO-GENERATED by content_pipeline/export_static_data.py — 请勿手改。\n"
        "// 仅含公开字段；答案与评分细则留在后端。\n"
        f"export const STATIC_DATA = {payload};\n",
        encoding="utf-8",
    )
    print(f"[export_static_data] 已生成 {OUTPUT.relative_to(ROOT)}（敏感键检查通过）")


if __name__ == "__main__":
    main()
