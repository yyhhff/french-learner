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
        # TASK-0114 VN 定义（S9 零网络）：从冻结源读取，避免重跑生成器丢失。
        "vnDefs": read_json("vn_defs"),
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
