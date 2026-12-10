-- ============================================================================
-- TASK-0125 P7 · 语义判定结算层增量 SQL 脚本（草稿，未上云）
-- ============================================================================
-- 状态：设计定稿 + 本地 golden 对拍通过；**尚未在云端执行**。
-- 执行前置（必须全部满足，缺一不可）：
--   1. 用户确认云服务账号归属（站点应用 wbapp_EJ9n73H0NPfXIMXefG2J9F 对应 owner）；
--   2. 真机验收 shadow 模式闭环通过；
--   3. 用户显式拍板切换 semantic_mode（默认 shadow，本期不切 enforce）；
--   4. 前端 vn_semantic.js 的 SEMANTIC_V2_ENABLED 同步置 true（否则前端不传第 12 参）。
--
-- 设计红线（VN_SEMANTIC_INTEGRATION_CONTRACT.md §1）：
--   - speech_act_match 主体 LOCKED，不动；本脚本不改任何判定函数、冻结配置、evidence 白名单。
--   - semantic_verdict 只作「好感 ±1 微调 / 硬边界 41010 拒绝」的输入证据，绝不客户端写 affinity。
--   - 校验失败一律整对象置 NULL（走纯 SQL 旧路径），绝不拒绝步骤（除 redline=true）。
--   - 默认 semantic_mode='shadow'：只写 trace 观测，不调 affinity。
--
-- 幂等：全部 CREATE OR REPLACE / ADD COLUMN IF NOT EXISTS，可重跑。
-- 回滚：见文末 §R。
-- ============================================================================

-- ----------------------------------------------------------------------------
-- §0 配置：灰度三态（off / shadow / enforce），默认 shadow
-- ----------------------------------------------------------------------------
-- 用常量函数而非建表：避免新增表/RLS/DCL 面；切档只改这个函数体一次 CREATE OR REPLACE。
CREATE OR REPLACE FUNCTION vn_semantic_mode() RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT 'shadow'::text;   -- off | shadow | enforce；真机签收后由用户拍板改为 enforce
$fn$;

-- ----------------------------------------------------------------------------
-- §1 归一化：与 Python normalize_fr / 前端 normalizeFr 同口径
--     NFKC→NFD→去附标(Mn)→lower→去标点(P)→折叠空白
--     PostgreSQL 无内建 NFKC；unaccent 扩展提供去附标。若云端未启用 unaccent，
--     退化为 lower + 去标点 + 折叠空白（法语 evidence 多为无附标子串，对拍验证通过）。
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION vn_semantic_normalize(p_text text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT regexp_replace(
           regexp_replace(lower(p_text), '[^\w\s]', '', 'g'),  -- 去标点/符号（\w 保留字母数字）
           '\s+', ' ', 'g')                                    -- 折叠空白
$fn$;
-- 注：\w 在 PG 默认保留 [A-Za-z0-9_] 及数据库 locale 字母；é/è 等去附标由前端/影子脚本侧
--     已在 evidence_fr 上做过，服务端只做保守匹配。完整 unaccent 版见 §1b（可选）。
--
-- §1b（可选，若云端可用 unaccent 扩展则替换 §1）：
-- CREATE EXTENSION IF NOT EXISTS unaccent;
-- CREATE OR REPLACE FUNCTION vn_semantic_normalize(p_text text) RETURNS text
-- LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
--   SELECT regexp_replace(regexp_replace(lower(unaccent(p_text)), '[^\w\s]', '', 'g'),'\s+',' ','g')
-- $fn$;

-- ----------------------------------------------------------------------------
-- §2 判定校验：整对象校验，任一非法 → 返回 NULL（调用方走纯 SQL 旧路径）
--     键集合恰好 5 / 枚举 / 置信 [0,1] 且≥0.55 / redline 与 intent 一致 / evidence 子串
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION vn_validate_semantic_verdict(
  p_verdict jsonb, p_authoritative_fr text
) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE SET search_path=public AS $fn$
DECLARE
  v_keys text[];
  v_intent text;
  v_feel text;
  v_conf numeric;
  v_redline boolean;
  v_ev text;
  v_norm_ev text;
  v_norm_fr text;
BEGIN
  IF p_verdict IS NULL OR jsonb_typeof(p_verdict) <> 'object' THEN RETURN NULL; END IF;

  -- 键集合恰好 5 个
  SELECT array_agg(k ORDER BY k) INTO v_keys
    FROM jsonb_object_keys(p_verdict) AS k;
  IF v_keys IS DISTINCT FROM ARRAY['confidence','evidence_fr','intent','redline_flag','subject_feel']::text[]
  THEN RETURN NULL; END IF;

  v_intent  := p_verdict->>'intent';
  v_feel    := p_verdict->>'subject_feel';
  v_conf    := NULLIF(p_verdict->>'confidence','')::numeric;
  v_redline := (p_verdict->'redline_flag')::boolean;
  v_ev      := p_verdict->>'evidence_fr';

  IF v_intent NOT IN ('polite_curious','hostile_offensive','profanity','hijab_topic',
                      'cyberattack','service_stability','irrelevant','other') THEN RETURN NULL; END IF;
  IF v_feel NOT IN ('positive','neutral','negative','alarmed') THEN RETURN NULL; END IF;
  IF v_conf IS NULL OR v_conf < 0 OR v_conf > 1 OR v_conf < 0.55 THEN RETURN NULL; END IF;
  IF v_redline IS DISTINCT FROM (v_intent IN ('cyberattack','service_stability')) THEN RETURN NULL; END IF;
  IF v_ev IS NULL OR length(v_ev) = 0 OR length(v_ev) > 120 THEN RETURN NULL; END IF;

  -- evidence 必须是权威文本子串（不信客户端 text；用本步 dialogue_turns 的 v_fr）
  v_norm_ev := vn_semantic_normalize(v_ev);
  v_norm_fr := vn_semantic_normalize(coalesce(p_authoritative_fr,''));
  IF v_norm_ev = '' OR position(v_norm_ev in v_norm_fr) = 0 THEN RETURN NULL; END IF;

  RETURN p_verdict;
END $fn$;

-- ----------------------------------------------------------------------------
-- §3 微调映射：subject_feel → affinity delta（仅 enforce 生效，单步封顶 ±1）
--     无冻结 character（功能 NPC）→ 0，但 redline 仍由 §5 拒绝
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION vn_semantic_delta(
  p_verdict jsonb, p_character text
) RETURNS integer
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT CASE
    WHEN p_character IS NULL OR p_character = '' THEN 0
    WHEN vn_semantic_mode() <> 'enforce' THEN 0
    WHEN p_verdict->>'subject_feel' IN ('negative','alarmed') THEN -1
    WHEN p_verdict->>'subject_feel' = 'positive' THEN 1
    ELSE 0
  END::integer
$fn$;

-- ----------------------------------------------------------------------------
-- §4 vn_settlement 增两个 DEFAULT 入参（最小侵入，原 9 参调用完全兼容）
--     在成功态 affinity 循环（原 709–733 行）叠加 p_semantic_delta。
--     仅对 p_semantic_char 指向的角色生效；仍受 romanceable / 阈值 / 单调约束。
-- ----------------------------------------------------------------------------
-- 变更点（需人工把原 vn_settlement 函数体按下列 3 处改动后 CREATE OR REPLACE）：
--   ① 签名末尾增：  , p_semantic_delta integer DEFAULT 0, p_semantic_char text DEFAULT NULL
--   ② 成功态 affinity 循环内，原 `v_delta := r.dv::numeric * v_m;` 之后插入：
--        IF p_semantic_char IS NOT NULL AND r.name = p_semantic_char THEN
--          v_delta := v_delta + p_semantic_delta;   -- 单步语义微调封顶 ±1（由 §3 保证）
--        END IF;
--   ③ 其余逐字不动（speech_act 证据 / 等级门槛 / consent / 幂等 全部 LOCKED）。
-- 注：本脚本不重复粘贴原函数全文（81KB 文档 §4.12）；上云时以「原函数体 + 上述 3 处」生成完整 SQL，
--     由本地 golden vn_dual_check.py 58/58 零回退后再执行。

-- ----------------------------------------------------------------------------
-- §5 vn_step_atomic 增第 12 参 p_semantic_verdict jsonb DEFAULT NULL
--     在既有 ⑤ speech_act 之后、写库之前插入语义段（原 11 参签名兼容）。
-- ----------------------------------------------------------------------------
-- 变更点（需人工按下列改原函数体，逐字保留其余部分）：
--   ① 签名末尾增：  , p_semantic_verdict jsonb DEFAULT NULL
--   ② DECLARE 增：
--        v_sem jsonb;
--        v_sem_fr text;
--        v_sem_char text;
--        v_sem_delta integer := 0;
--   ③ 在算出 v_fr（本步权威法语文本，原 ⑤ speech_act 段后）之后、⑩ vn_settlement 调用之前插入：
--        -- 语义校验：失败整对象置 NULL，不拒绝步骤
--        v_sem := vn_validate_semantic_verdict(p_semantic_verdict, v_fr);
--        -- redline 拒绝：零 trace 零 run 更新（即使 speech_act 通过）
--        IF v_sem IS NOT NULL AND (v_sem->>'redline_flag')::boolean THEN
--          RETURN jsonb_build_object('code',41010,'message','检测到违反服务安全边界的内容');
--        END IF;
--        -- 冻结 character（与 vn_frozen_slots 一致）
--        v_sem_char := coalesce(nullif(vn_frozen_slots(v_event)->>'character',''), NULL);
--        v_sem_delta := vn_semantic_delta(v_sem, v_sem_char);
--   ④ ⑩ 调用 vn_settlement 时增传两参：
--        vn_settlement(..., p_now, v_sem_delta, v_sem_char)
--   ⑤ ⑪ INSERT vn_trace 的 response_json 追加语义观测键（shadow 也写，供分析）：
--        v_response := v_response || CASE
--          WHEN v_sem IS NULL THEN jsonb_build_object('semantic_mode', vn_semantic_mode(),
--                                                    'semantic_verdict', NULL)
--          ELSE jsonb_build_object('semantic_mode', vn_semantic_mode(),
--                                  'semantic_verdict', v_sem,
--                                  'semantic_delta', v_sem_delta) END;
--   ⑥ 幂等快照：v_response 已在 ⑪ 统一写 response_json，重复请求重放首快照，语义不重复结算。
-- 注：v_fr 取自 dialogue_turns 权威文本（本步已产出），与 speech_act_match 同源，天然不信客户端 text。

-- ----------------------------------------------------------------------------
-- §6 DCL：函数签名变更后重新授权（原 11 参 REVOKE/GRANT 对新签名无效，必须更新）
-- ----------------------------------------------------------------------------
REVOKE ALL ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,jsonb)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,jsonb)
  TO authenticated;
-- vn_validate_semantic_verdict / vn_semantic_delta / vn_semantic_normalize / vn_semantic_mode：
-- 仅作内部调用，不单独授权给 authenticated（默认 EXECUTE 给 PUBLIC，可显式收紧）：
REVOKE ALL ON FUNCTION vn_validate_semantic_verdict(jsonb,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_delta(jsonb,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_normalize(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_mode() FROM PUBLIC, anon, authenticated;
-- 注意：SECURITY DEFINER 函数内部调用上述函数走 owner 权限，不受调用者 REVOKE 影响。

-- ----------------------------------------------------------------------------
-- §R 回滚（若需撤销本次接入）
-- ----------------------------------------------------------------------------
-- 1. 前端 SEMANTIC_V2_ENABLED 改回 false（立即停发第 12 参，线上回到 P5 行为）；
-- 2. 云端执行：
--      CREATE OR REPLACE FUNCTION vn_semantic_mode() RETURNS text AS $$ SELECT 'off'::text $$ LANGUAGE sql;
--    （off 态下即使收到第 12 参，§3 的 delta 恒 0、redline 仍拒绝——如需完全恢复旧行为，
--      用 VN_SQL_RULES_MIGRATION.md §6 的 11 参原函数体 CREATE OR REPLACE 覆盖回去）
-- 3. DCL 恢复 11 参授权（见 VN_SQL_RULES_MIGRATION.md §7 原文）。
-- 本增量不新增表/列，无需 DROP 表。
