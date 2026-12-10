#!/usr/bin/env python3
r"""TASK-0116 P2 · speech_act 规则层云端 SQL 对拍生成器（本地纯计算，不连数据库）。

输入：tests/shared/vn_golden.json（QA 冻结）+ backend/speech_act.py（ADR-001 权威实现）。
输出：
  1) .sql  —— 每条 golden 用例一条 SELECT，调用 vn_speech_act_match，并把 Python 期望值
               作为 py_expected 列内联，主理人在云端 read 模式批量执行后可直接逐条 diff。
  2) .json —— Python 权威实算结果（10 键全量）+ 用例元信息，作为对照基线。

用法：
  python scripts/vn_sql_rules_check.py
  python scripts/vn_sql_rules_check.py --sql-out /tmp/check.sql --json-out /tmp/expected.json
  python scripts/vn_sql_rules_check.py --no-strict   # golden 与 Python 不符时仅告警，不中断

注意：
  - 不执行任何云数据库写操作；本脚本只写本地两个输出文件。
  - 比较必须按 JSON 的 key 做，不能比较 JSON 文本：PG jsonb 不保留键序。
  - 生成的 SELECT 不改写 regex 文本：vn_speech_act_match 内部调用 vn_pg_regex
    完成 \b→\m/\M、\d→[0-9]、\s→[[:space:]]、\w→[[:alnum:]_] 转换（PG17 实测通过）。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = ROOT / "tests" / "shared" / "vn_golden.json"
SPEECH_ACT_PATH = ROOT / "backend" / "speech_act.py"
DEFAULT_SQL_OUT = ROOT / "docs" / "generated" / "vn_sql_rules_golden.sql"
DEFAULT_JSON_OUT = ROOT / "docs" / "generated" / "vn_sql_rules_expected.json"

RETURN_KEYS = [
    "passed", "on_fail", "hit_groups", "misses", "forbidden_hits",
    "branch_hits", "flags_set", "normalized_text", "slot_injected", "reason",
]
COMPARE_TUPLE = ["passed", "on_fail", "hit_groups", "flags_set"]


def load_authority(path: Path) -> Any:
    """按文件路径加载 backend/speech_act.py（backend 无 __init__.py）。"""
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"权威规则层不存在：{path}")
    spec = importlib.util.spec_from_file_location("vn_speech_act_authority", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载权威规则层：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "speech_act_match"):
        raise RuntimeError("speech_act.py 缺少 speech_act_match")
    return module


def sql_literal(value: str) -> str:
    """PostgreSQL 单引号字符串字面量（standard_conforming_strings=on）。"""
    return "'" + value.replace("'", "''") + "'"


def json_literal(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return sql_literal(text) + "::jsonb"


def build_settlement_case(authority: Any) -> dict[str, Any]:
    """结算对拍：取 backend/tests/test_vn_step_atomic.py 的 _base_state fixture。

    输入：boulangerie_pain + BREAD_TEXT + 1 个权威 turn + 冻结槽位白名单首值。
    期望值由 backend/speech_act.py + vn_events.json.effects + vn_affinity.json
    的权威公式本地推导（非 DB 端到端）；只比较 code/flags/affinity/level/xp/achievements，
    prng 与下一幕选择由主理人云端人工核（脚本不伪造抽签结果）。
    """
    events = json.loads((ROOT / "data" / "input" / "vn_events.json").read_text(encoding="utf-8"))
    affinity = json.loads((ROOT / "data" / "input" / "vn_affinity.json").read_text(encoding="utf-8"))
    event = next(e for e in events["events"] if e["id"] == "boulangerie_pain")
    pattern = event["text_template"]["required_utterance"]
    slots = {k: v[0] for k, v in (event.get("slots") or {}).items()
             if isinstance(v, list) and v}
    user_text = "Je voudrais une baguette, s'il vous plaît"
    speech = authority.speech_act_match(user_text, pattern, None, slots=slots, turn_count=1)

    old_state = {
        "level": {}, "affinity": {}, "tick": 0, "prng": 12345, "prng_state": 12345,
        "flags": [], "fired": [], "world": {"cefr": "A2"},
        "scene_event_id": "boulangerie_pain",
        "choices": ["boulangerie_pain:continue"],
        "content_version": events["content_version"],
        "affinity_config_version": affinity["affinity_config_version"],
        "seed": 12345,
    }
    effects = event["effects"]
    character = (event.get("slots") or {}).get("character", [None])[0]
    whitelist = set(affinity.get("flag_whitelist") or [])
    flags = [f for f in dict.fromkeys(list(effects.get("flags_set") or [])) if f in whitelist]
    base_gain = float((effects.get("affinity_delta") or {}).get(character, 0))
    mult = float((affinity["characters"][character] or {}).get("advance_mult") or 1)
    after = max(0, int(round(base_gain * mult)))
    before = 0
    level_before = 0
    level_after = 1  # thresholds L1=2，after=2
    achievements = [effects["achievement"]]
    expected = {
        "code": 0,
        "flags_set": flags,
        "affinity_changes": {character: {"from": before, "to": after, "delta": after - before}},
        "level_changes": {character: {"from": level_before, "to": level_after}},
        "xp_granted": min(1 * 3, 12),
        "achievements": achievements,
    }
    versions = {
        "content_version": events["content_version"],
        "affinity_config_version": affinity["affinity_config_version"],
        "client_version": "sql-rules-check",
    }
    sql = (
        "WITH s AS (\n"
        "  SELECT vn_settlement(\n"
        "    'boulangerie_pain'::text,\n"
        "    " + json_literal(old_state) + ",\n"
        "    " + "jsonb_build_array(" + json_literal(speech) + "),\n"
        "    '[1]'::jsonb,\n"
        "    1, NULL::text, false,\n"
        "    " + json_literal(versions) + ",\n"
        "    '2026-12-08T00:00:00Z'::text) AS settle)\n"
        "SELECT 'settlement_boulangerie_pain'::text AS case_id,\n"
        "       " + json_literal(expected) + " AS py_expected,\n"
        "       jsonb_build_object(\n"
        "         'code', s.settle->'response'->'code',\n"
        "         'flags_set', s.settle->'response'->'flags_set',\n"
        "         'affinity_changes', s.settle->'response'->'affinity_changes',\n"
        "         'level_changes', s.settle->'response'->'level_changes',\n"
        "         'xp_granted', s.settle->'response'->'xp_granted',\n"
        "         'achievements', s.settle->'response'->'achievements'\n"
        "       ) AS sql_result\n"
        "  FROM s;"
    )
    return {
        "id": "settlement_boulangerie_pain",
        "fixture": "backend/tests/test_vn_step_atomic.py :: World._base_state('boulangerie_pain')",
        "input_text": user_text,
        "slots": slots,
        "speech_result": speech,
        "old_state": old_state,
        "expected": expected,
        "sql": sql,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 speech_act 规则层云端 SQL 对拍脚本")
    parser.add_argument("--golden", type=Path, default=GOLDEN_PATH, help="golden JSON 路径")
    parser.add_argument("--backend", type=Path, default=SPEECH_ACT_PATH, help="speech_act.py 路径")
    parser.add_argument("--sql-out", type=Path, default=DEFAULT_SQL_OUT, help="输出 .sql 路径")
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT, help="输出对照 JSON 路径")
    parser.add_argument("--no-strict", action="store_true", help="golden 与 Python 不符时仅告警")
    args = parser.parse_args(argv)

    golden_path = args.golden.resolve()
    backend_path = args.backend.resolve()
    if not golden_path.is_file():
        print(f"[FAIL] golden 文件不存在：{golden_path}", file=sys.stderr)
        return 2

    # 允许 --backend 指向自定义副本：临时替换模块加载路径
    authority = load_authority(backend_path)

    golden = json.loads(golden_path.read_text(encoding="utf-8"))
    objects = golden.get("objects") or []
    if not isinstance(objects, list) or not objects:
        print("[FAIL] golden.objects 为空", file=sys.stderr)
        return 2

    records: list[dict[str, Any]] = []
    mismatches: list[str] = []

    for obj in objects:
        object_id = str(obj.get("id") or "")
        pattern = obj.get("pattern") or {}
        if not isinstance(pattern, dict):
            pattern = {}
        for case in obj.get("cases") or []:
            case_id = str(case.get("id") or "")
            user_text = case.get("input") or ""
            if not isinstance(user_text, str):
                user_text = str(user_text)
            # 用例级 pattern 覆盖对象级（g05b_boundary_01 走上游 ⑤ 的 pattern）
            case_pattern = case.get("pattern")
            effective_pattern = case_pattern if isinstance(case_pattern, dict) else pattern
            slots = case.get("slots")
            if not isinstance(slots, dict):
                slots = {}

            result = authority.speech_act_match(
                user_text, effective_pattern, None, slots=slots, turn_count=0
            )
            if not isinstance(result, dict) or any(k not in result for k in RETURN_KEYS):
                raise RuntimeError(f"{case_id}: Python 返回值缺 10 键契约：{sorted(result)}")

            # contract_gap / dual:false 是 QA 明示的"不进四元组门控"用例（如 g12_gap_01
            # 的 vous 矛盾），仍生成 SQL 供人工观察，但不参与严格基线校验。
            gated = not (case.get("contract_gap") is True or case.get("dual") is False)
            expected = case.get("expected") or {}
            golden_tuple = [expected.get(k) for k in COMPARE_TUPLE]
            python_tuple = [result.get(k) for k in COMPARE_TUPLE]
            if gated and golden_tuple != python_tuple:
                mismatches.append(f"{case_id}: golden={golden_tuple} python={python_tuple}")

            records.append({
                "id": case_id,
                "object_id": object_id,
                "kind": case.get("kind"),
                "contract_gap": (not gated),
                "note": case.get("note"),
                "input": user_text,
                "pattern": effective_pattern,
                "slots": slots,
                "golden_expected": expected,
                "golden_extra_expect": case.get("extra_expect") or {},
                "python_result": result,
                "compare_tuple": python_tuple,
            })

    if mismatches and not args.no_strict:
        print("[FAIL] golden 与 Python 权威实算不一致，拒绝生成基线：", file=sys.stderr)
        for line in mismatches:
            print("  " + line, file=sys.stderr)
        return 3

    settlement = build_settlement_case(authority)

    sql_out = args.sql_out.resolve()
    json_out = args.json_out.resolve()
    sql_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.parent.mkdir(parents=True, exist_ok=True)

    header = "\n".join([
        "-- TASK-0116 P2 · speech_act 规则层 golden 对拍 SQL（自动生成，勿手改）",
        f"-- 来源：{golden_path.as_posix()}",
        f"-- 权威：{backend_path.as_posix()}",
        f"-- 判定用例数：{len(records)}；末尾附 1 条结算对拍（vn_settlement，纯读不写库）",
        "-- 执行前提：已按 docs/VN_SQL_RULES_MIGRATION.md §0 创建 vn_normalize /",
        "--           vn_inject_slots / vn_any_of_hits / vn_speech_act_match 等函数。",
        "-- 执行方式：云端 read 模式批量执行；逐条比较 sql_result 与 py_expected 的 10 个 key。",
        "--           禁止按 JSON 文本比较：PG jsonb 会重排键序。",
        "-- regex 由 vn_speech_act_match 内部 vn_pg_regex 转换（\\b→\\m/\\M、\\d→[0-9] 等），",
        "-- 生成的 SQL 不需要也不应该手工改写 regex 文本。",
        "",
    ])
    lines = [header]
    for rec in records:
        gap_mark = " CONTRACT_GAP:不进门控" if rec["contract_gap"] else ""
        lines.append(
            f"-- CASE {rec['id']} [{rec['kind'] or '-'}]{gap_mark} input={rec['input']!r}"
        )
        lines.append(
            "SELECT " + sql_literal(rec["id"]) + "::text AS case_id,\n"
            "       " + json_literal(rec["python_result"]) + " AS py_expected,\n"
            "       vn_speech_act_match(\n"
            "         " + sql_literal(rec["input"]) + "::text,\n"
            "         " + json_literal(rec["pattern"]) + ",\n"
            "         " + json_literal(rec["slots"]) + "\n"
            "       ) AS sql_result;"
        )
        lines.append("")
    lines.append("-- CASE settlement_boulangerie_pain [settlement] 结算基线（SQL 内重算，不写库）")
    lines.append(settlement["sql"])
    lines.append("")
    sql_out.write_text("\n".join(lines), encoding="utf-8")

    baseline = {
        "schema_version": "1.0",
        "task": "TASK-0116",
        "source_golden": golden_path.as_posix(),
        "authority": backend_path.as_posix(),
        "contract_return_keys": RETURN_KEYS,
        "dual_compare_tuple": COMPARE_TUPLE,
        "case_count": len(records),
        "gated_case_count": sum(1 for r in records if not r["contract_gap"]),
        "contract_gap_cases": [r["id"] for r in records if r["contract_gap"]],
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "cases": records,
        "settlement_baseline": {
            k: v for k, v in settlement.items() if k != "sql"
        },
        "settlement_sql": settlement["sql"],
    }
    json_out.write_text(
        json.dumps(baseline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"[OK] golden 用例 {len(records)} 条；SQL -> {sql_out}")
    print(f"[OK] Python 期望 -> {json_out}")
    if mismatches:
        print(f"[WARN] golden 与 Python 不一致 {len(mismatches)} 条（--no-strict 已放行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
