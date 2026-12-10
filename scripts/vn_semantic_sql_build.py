#!/usr/bin/env python3
"""TASK-0126/0125：从 12-08 上云的原文块生成 P7 语义版完整 SQL。

基底（本地权威原文，12-08 上云时拆分）：
  data/cache/vn_sql_blocks/11.sql  vn_settlement  9 参
  data/cache/vn_sql_blocks/13.sql  vn_step_atomic 11 参
变换严格按 docs/generated/vn_semantic_sql_patch.sql §4/§5 的三处/六处插入点，
逐字保留其余部分（speech_act / 门槛 / consent / 幂等全 LOCKED）。

产出：docs/generated/vn_semantic_sql_full.sql（可直接逐条执行的完整函数 + 新函数 + DCL）
用法：venv python scripts/vn_semantic_sql_build.py
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCKS = ROOT / "data/cache/vn_sql_blocks"
OUT = ROOT / "docs/generated/vn_semantic_sql_full.sql"

SETTLE = (BLOCKS / "11.sql").read_text(encoding="utf-8")
STEP = (BLOCKS / "13.sql").read_text(encoding="utf-8")


def once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    assert n == 1, f"{label}: 期望恰好 1 处匹配，实际 {n}\n目标片段:\n{old[:200]}"
    return text.replace(old, new, 1)


# ---------------- vn_settlement：签名 +2 参，affinity 循环插语义微调 ----------------
s = SETTLE
s = once(
    s,
    "  p_versions jsonb, p_now text\n) RETURNS jsonb",
    "  p_versions jsonb, p_now text,\n"
    "  p_semantic_delta integer DEFAULT 0, p_semantic_char text DEFAULT NULL\n) RETURNS jsonb",
    "settle.signature",
)
s = once(
    s,
    "    v_delta := r.dv::numeric * v_m;\n    v_after := greatest(0, v_before + round(v_delta)::integer);",
    "    v_delta := r.dv::numeric * v_m;\n"
    "    IF p_semantic_char IS NOT NULL AND r.name = p_semantic_char THEN\n"
    "      v_delta := v_delta + p_semantic_delta;   -- 单步语义微调封顶 ±1（§3 保证）\n"
    "    END IF;\n"
    "    v_after := greatest(0, v_before + round(v_delta)::integer);",
    "settle.affinity_loop",
)

# ---------------- vn_step_atomic：签名 +第12参，DECLARE，语义段，⑩调用，⑪trace ----------------
t = STEP
t = once(
    t,
    "  p_dialogue_turn_ids jsonb, p_choice_id text\n) RETURNS jsonb",
    "  p_dialogue_turn_ids jsonb, p_choice_id text,\n"
    "  p_semantic_verdict jsonb DEFAULT NULL\n) RETURNS jsonb",
    "step.signature",
)
t = once(
    t,
    "  v_response jsonb;\n  v_now text;\nBEGIN",
    "  v_response jsonb;\n  v_now text;\n"
    "  v_sem jsonb;\n  v_sem_fr text;\n  v_sem_char text;\n  v_sem_delta integer := 0;\nBEGIN",
    "step.declare",
)
# 语义段插在 ⑧ 权威文本循环之后、⑨ consent 之前（此时 v_fr 是本步最后一句权威文本）
t = once(
    t,
    "  -- ⑨ consent 同意句：仅取引用，权威文本必须在 dialogue_turns 中真实存在（不限 role）",
    "  -- ⑧b 语义判定（TASK-0125/0126）：校验失败整对象置 NULL，不拒绝步骤；redline 41010 拒绝\n"
    "  v_sem := vn_validate_semantic_verdict(p_semantic_verdict, v_fr);\n"
    "  IF v_sem IS NOT NULL AND (v_sem->>'redline_flag')::boolean THEN\n"
    "    RETURN jsonb_build_object('code',41010,'message','检测到违反服务安全边界的内容');\n"
    "  END IF;\n"
    "  v_sem_char := coalesce(nullif(vn_frozen_slots(v_event)->>'character',''), NULL);\n"
    "  v_sem_delta := vn_semantic_delta(v_sem, v_sem_char);\n\n"
    "  -- ⑨ consent 同意句：仅取引用，权威文本必须在 dialogue_turns 中真实存在（不限 role）",
    "step.semantic_block",
)
# ⑩ vn_settlement 调用增两参
t = once(
    t,
    "                            v_turn_count, v_agree, coalesce(v_agree_uttered,false),\n"
    "                            v_versions, v_now);",
    "                            v_turn_count, v_agree, coalesce(v_agree_uttered,false),\n"
    "                            v_versions, v_now, v_sem_delta, v_sem_char);",
    "step.settlement_call",
)
# ⑪ trace response_json 追加语义观测（在 RETURN v_response 前的 INSERT 之前组装）
t = once(
    t,
    "  -- ⑪ 原子占位 + 落库（只写 SQL 自己算出的 state / response）\n  INSERT INTO vn_trace",
    "  -- ⑪ 语义观测写入 response_json（shadow 也写，供分析；不改 state）\n"
    "  v_response := v_response || CASE\n"
    "    WHEN v_sem IS NULL THEN jsonb_build_object('semantic_mode', vn_semantic_mode(),\n"
    "                                              'semantic_verdict', NULL)\n"
    "    ELSE jsonb_build_object('semantic_mode', vn_semantic_mode(),\n"
    "                            'semantic_verdict', v_sem, 'semantic_delta', v_sem_delta) END;\n\n"
    "  -- ⑪b 原子占位 + 落库（只写 SQL 自己算出的 state / response）\n  INSERT INTO vn_trace",
    "step.trace_observe",
)

# ---------------- §0-§3 新函数（直接取自 patch 的已定稿实现） ----------------
PATCH = (ROOT / "docs/generated/vn_semantic_sql_patch.sql").read_text(encoding="utf-8")


def extract_fn(src: str, marker: str, next_marker: str) -> str:
    i = src.index(marker)
    j = src.index(next_marker, i)
    return src[i:j].rstrip()


FN_MODE = extract_fn(PATCH, "CREATE OR REPLACE FUNCTION vn_semantic_mode()", "-- ----------------------------------------------------------------------------\n-- §1")
FN_NORM = extract_fn(PATCH, "CREATE OR REPLACE FUNCTION vn_semantic_normalize", "-- ----------------------------------------------------------------------------\n-- §2")
# patch §1b 有一段注释掉的「可选 unaccent 版」CREATE，提取时会被带进来；
# 注释本身不执行，但会干扰结构核对与阅读，去掉从 §1b 注释开始到末尾的部分。
if "\n-- §1b" in FN_NORM:
    FN_NORM = FN_NORM.split("\n-- §1b")[0].rstrip()
# 同时剔除 patch §1 内嵌的「-- 注：\w 在 PG...」之后的整段可选说明（含注释掉的重复 CREATE）
_lines = []
for _ln in FN_NORM.splitlines():
    if _ln.strip().startswith("-- CREATE OR REPLACE FUNCTION"):
        break
    _lines.append(_ln)
FN_NORM = "\n".join(_lines).rstrip()
FN_VALID = extract_fn(PATCH, "CREATE OR REPLACE FUNCTION vn_validate_semantic_verdict", "-- ----------------------------------------------------------------------------\n-- §3")
FN_DELTA = extract_fn(PATCH, "CREATE OR REPLACE FUNCTION vn_semantic_delta", "-- ----------------------------------------------------------------------------\n-- §4")

DCL = """-- §6 DCL：函数签名变更后重新授权（原 11 参授权对新签名无效，必须更新）
REVOKE ALL ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,jsonb)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,jsonb)
  TO authenticated;
REVOKE ALL ON FUNCTION vn_validate_semantic_verdict(jsonb,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_delta(jsonb,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_normalize(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_mode() FROM PUBLIC, anon, authenticated;"""

HEADER = """-- ============================================================================
-- TASK-0125/0126 P7 语义判定结算层 · 完整可执行 SQL（由 vn_semantic_sql_build.py 生成）
-- 基底：12-08 上云原文 data/cache/vn_sql_blocks/11.sql + 13.sql
-- 变换：vn_semantic_sql_patch.sql §0-§6；speech_act/门槛/consent/幂等 LOCKED 未动
-- 执行顺序：§0-§3 新函数 → §4 vn_settlement(11参) → §5 vn_step_atomic(12参) → §6 DCL
--   （DCL 必须在两个函数 CREATE 之后；签名逐字对齐）
-- 灰度：vn_semantic_mode() 默认 shadow；切 enforce 单独执行（见文末）
-- 注意：db_exec_sql 单次仅一条语句，须拆条执行；本文件用 -- ==== 分隔每条。
-- ============================================================================

"""

parts = [
    ("§0 vn_semantic_mode", FN_MODE),
    ("§1 vn_semantic_normalize", FN_NORM),
    ("§2 vn_validate_semantic_verdict", FN_VALID),
    ("§3 vn_semantic_delta", FN_DELTA),
    ("§4 vn_settlement(11参)", s),
    ("§5 vn_step_atomic(12参)", t),
    ("§6 DCL", DCL),
]
body = "\n\n-- ==== 下一条语句 ====\n\n".join(f"-- ---- {name} ----\n{sql}" for name, sql in parts)
OUT.write_text(HEADER + body + "\n", encoding="utf-8")

# 自检：关键锚点都在、LOCKED 段未被改
checks = {
    "settle 11 参签名": "p_semantic_delta integer DEFAULT 0, p_semantic_char text DEFAULT NULL" in s,
    "settle 语义微调": "v_delta := v_delta + p_semantic_delta" in s,
    "step 12 参签名": "p_semantic_verdict jsonb DEFAULT NULL" in t,
    "step 41010": "'code',41010" in t,
    "step settlement 加参": "v_versions, v_now, v_sem_delta, v_sem_char" in t,
    "step trace 观测": "'semantic_verdict', v_sem" in t,
    "LOCKED speech_act 未动": "v_speech := vn_speech_act_match(v_fr, v_pattern, v_slots);" in t,
    "LOCKED consent 未动": "consent_L2_L3" in s and "agree_text_not_uttered" in s,
    "LOCKED 幂等未动": "ON CONFLICT (run_id, idempotency_key) DO NOTHING" in t,
}
for k, ok in checks.items():
    print(("OK  " if ok else "FAIL") + " " + k)
assert all(checks.values()), "自检未全过，中止"
print(f"\n生成完成：{OUT}（{len((HEADER+body).splitlines())} 行）")
