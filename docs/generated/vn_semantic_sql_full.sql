-- ============================================================================
-- TASK-0125/0126 P7 语义判定结算层 · 完整可执行 SQL（由 vn_semantic_sql_build.py 生成）
-- 基底：12-08 上云原文 data/cache/vn_sql_blocks/11.sql + 13.sql
-- 变换：vn_semantic_sql_patch.sql §0-§6；speech_act/门槛/consent/幂等 LOCKED 未动
-- 执行顺序：§0-§3 新函数 → §4 vn_settlement(11参) → §5 vn_step_atomic(12参) → §6 DCL
--   （DCL 必须在两个函数 CREATE 之后；签名逐字对齐）
-- 灰度：vn_semantic_mode() 默认 shadow；切 enforce 单独执行（见文末）
-- 注意：db_exec_sql 单次仅一条语句，须拆条执行；本文件用 -- ==== 分隔每条。
-- ============================================================================

-- ---- §0 vn_semantic_mode ----
CREATE OR REPLACE FUNCTION vn_semantic_mode() RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT 'shadow'::text;   -- off | shadow | enforce；真机签收后由用户拍板改为 enforce
$fn$;

-- ==== 下一条语句 ====

-- ---- §1 vn_semantic_normalize ----
CREATE OR REPLACE FUNCTION vn_semantic_normalize(p_text text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT regexp_replace(
           regexp_replace(lower(p_text), '[^\w\s]', '', 'g'),  -- 去标点/符号（\w 保留字母数字）
           '\s+', ' ', 'g')                                    -- 折叠空白
$fn$;
-- 注：\w 在 PG 默认保留 [A-Za-z0-9_] 及数据库 locale 字母；é/è 等去附标由前端/影子脚本侧
--     已在 evidence_fr 上做过，服务端只做保守匹配。完整 unaccent 版见 §1b（可选）。
--

-- ==== 下一条语句 ====

-- ---- §2 vn_validate_semantic_verdict ----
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

-- ==== 下一条语句 ====

-- ---- §3 vn_semantic_delta ----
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

-- ==== 下一条语句 ====

-- ---- §4 vn_settlement(11参) ----
CREATE OR REPLACE FUNCTION vn_settlement(
  p_event_id text, p_old_state jsonb, p_results jsonb, p_turn_ids jsonb,
  p_turn_count integer, p_agree_text_id text, p_agree_uttered boolean,
  p_versions jsonb, p_now text,
  p_semantic_delta integer DEFAULT 0, p_semantic_char text DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE SET search_path=public AS $fn$
DECLARE
  v_cfg jsonb := vn_frozen_cfg();
  v_meta jsonb := vn_frozen_event_meta(p_event_id);
  v_effects jsonb := coalesce(v_meta->'effects','{}'::jsonb);
  v_pattern jsonb := vn_frozen_pattern(p_event_id);
  v_state jsonb := coalesce(p_old_state,'{}'::jsonb);
  v_levels jsonb := coalesce(v_state->'level','{}'::jsonb);
  v_aff jsonb := coalesce(v_state->'affinity','{}'::jsonb);
  v_flags jsonb := coalesce(v_state->'flags','[]'::jsonb);
  v_locks jsonb := coalesce(v_state->'locks','{}'::jsonb);
  v_last jsonb := coalesce(p_results->(greatest(jsonb_array_length(p_results),1)-1),'{}'::jsonb);
  v_speech_flags jsonb := '[]'::jsonb;
  v_forbidden_hits jsonb := '[]'::jsonb;
  v_global_hit boolean := false;
  v_character text; v_gate text; v_mult numeric; v_gain numeric;
  v_projected integer; v_old_level integer; v_new_level integer; v_target integer;
  v_flag text; v_new_flags jsonb := '[]'::jsonb; v_branch_ref text;
  v_before integer; v_after integer; v_delta numeric; v_m numeric;
  v_aff_changes jsonb := '{}'::jsonb; v_level_changes jsonb := '{}'::jsonb;
  v_world jsonb; v_fired jsonb; v_pick jsonb; v_xp integer; v_ach jsonb := '[]'::jsonb;
  v_response jsonb; v_failed jsonb; v_pool_entry jsonb; v_prefix text; v_req_flag text;
  v_norm text; v_folded text; v_bad boolean;
  v_lock_days integer; v_boundary_delta integer; v_changes jsonb;
  r record; c record;
BEGIN
  -- 汇总 speech 证据
  FOR r IN SELECT value AS s FROM jsonb_array_elements(coalesce(p_results,'[]'::jsonb)) LOOP
    FOR c IN SELECT value AS f FROM jsonb_array_elements_text(coalesce(r.s->'flags_set','[]'::jsonb)) LOOP
      IF NOT (v_speech_flags ? c.f) THEN v_speech_flags := v_speech_flags || to_jsonb(c.f); END IF;
    END LOOP;
    FOR c IN SELECT value AS h FROM jsonb_array_elements_text(coalesce(r.s->'forbidden_hits','[]'::jsonb)) LOOP
      IF NOT (v_forbidden_hits ? c.h) THEN v_forbidden_hits := v_forbidden_hits || to_jsonb(c.h); END IF;
    END LOOP;
    v_norm := coalesce(r.s->>'normalized_text','');
    v_folded := replace(v_norm,' ','');
    IF jsonb_array_length(vn_any_of_hits(
         jsonb_build_object('phrases', v_cfg->'global_forbidden'), v_norm, v_folded, '{}'::jsonb)) > 0 THEN
      v_global_hit := true;
    END IF;
  END LOOP;

  -- 41005：全局 forbidden 或 pattern forbidden 一票否决（计算状态但不落库）
  IF v_global_hit OR jsonb_array_length(v_forbidden_hits) > 0 THEN
    v_boundary_delta := (v_cfg->'boundary'->>'affinity_delta')::integer;
    v_lock_days := (v_cfg->'boundary'->>'lock_days')::integer;
    v_changes := jsonb_build_object('affinity_delta', v_boundary_delta,
                                    'lock_days', v_lock_days,
                                    'forbidden_hits', v_forbidden_hits);
    v_character := v_meta->>'character';
    IF v_character IS NOT NULL AND (v_cfg->'romanceable') ? v_character THEN
      v_before := coalesce((v_aff->>v_character)::integer,0);
      v_after := greatest(0, v_before + v_boundary_delta);
      v_aff := jsonb_set(v_aff, ARRAY[v_character], to_jsonb(v_after));
      v_locks := jsonb_set(v_locks, ARRAY[v_character],
                to_jsonb(to_char((p_now::timestamp + (v_lock_days || ' days')::interval)
                                 AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')));
      v_changes := v_changes || jsonb_build_object(v_character,
        jsonb_build_object('from',v_before,'to',v_after,'delta',v_after-v_before));
    END IF;
    v_state := v_state || jsonb_build_object('affinity',v_aff,'locks',v_locks);
    v_response := jsonb_build_object(
      'code',41005,'step_no',(coalesce((v_state->>'step_no')::integer,0)+1),
      'replayed',false,'state_json',vn_state_project(v_state),'flags_set','[]'::jsonb,
      'branch_ref',NULL,'level_changes','{}'::jsonb,'affinity_changes',v_changes,
      'xp_granted',0,'achievements','[]'::jsonb,
      'evidence',jsonb_build_object('pattern_id',p_event_id,'forbidden_hits',v_forbidden_hits,
        'on_fail',v_last->>'on_fail','versions',p_versions),
      'data',jsonb_build_object('on_fail',v_last->>'on_fail',
        'boundary_on_violation',jsonb_build_object('affinity_delta',v_boundary_delta,'lock_days',v_lock_days)),
      'message','这句话越过了对方的边界，先停一停','trace_written',false);
    RETURN jsonb_build_object('response',v_response,'state',v_state);
  END IF;

  -- 41004：任一 speech_act 未过（state 完全不变）
  SELECT s.value INTO v_failed FROM jsonb_array_elements(coalesce(p_results,'[]'::jsonb)) AS s(value)
   WHERE (s.value->>'passed')::boolean IS NOT TRUE LIMIT 1;
  IF v_failed IS NOT NULL THEN
    v_response := jsonb_build_object(
      'code',41004,'step_no',(coalesce((v_state->>'step_no')::integer,0)+1),
      'replayed',false,'state_json',vn_state_project(v_state),'flags_set','[]'::jsonb,
      'branch_ref',NULL,'level_changes','{}'::jsonb,'affinity_changes','{}'::jsonb,
      'xp_granted',0,'achievements','[]'::jsonb,
      'evidence',jsonb_build_object('pattern_id',p_event_id,'misses',v_failed->'misses',
        'reason',v_failed->>'reason','on_fail',v_failed->>'on_fail','versions',p_versions),
      'message','这句话还没说出要求的意思，再试一次吧～','trace_written',false);
    RETURN jsonb_build_object('response',v_response,'state',v_state);
  END IF;

  -- 预估 gate（对齐 Python 823-843：按 projected level 判 L2→L3 / L3→L4）
  v_character := v_meta->>'character';
  IF v_character IS NOT NULL AND NOT ((v_cfg->'romanceable') ? v_character) THEN v_character := NULL; END IF;
  IF v_character IS NOT NULL THEN
    v_mult := (v_cfg->'characters'->v_character->>'advance_mult')::numeric;
    IF v_cfg->'characters'->v_character->'phase_gate' IS NOT NULL
       AND v_flags ? (v_cfg->'characters'->v_character->'phase_gate'->>'flag') THEN
      v_mult := (v_cfg->'characters'->v_character->>'advance_mult_inner')::numeric;
    END IF;
    v_gain := coalesce((v_effects->'affinity_delta'->>v_character)::numeric,0) * coalesce(v_mult,1);
    v_projected := vn_level_for_points(
      (coalesce((v_aff->>v_character)::integer,0) + round(v_gain)::integer)::integer);
    v_old_level := coalesce((v_levels->>v_character)::integer,0);
    IF v_old_level = 3 AND v_projected >= 4 THEN v_gate := 'consent_L3_L4';
    ELSIF v_old_level = 2 AND v_projected >= 3 THEN v_gate := 'consent_L2_L3'; END IF;
  END IF;

  -- 41006：consent 双闸（五种 message，41007 永不分配）
  IF v_gate IS NOT NULL THEN
    IF v_character = 'ines' AND (v_cfg->'privacy'->>'ines') = 'private'
       AND p_event_id NOT IN ('ines_tu_shift','nuit_deadline','mot_sur_papier',
                              'elle_ne_regarde_pas','doctor_headache','bibliotheque','titre_de_sejour') THEN
      v_response := jsonb_build_object('code',41006,
        'data',jsonb_build_object('reason','privacy_scope','gate',v_gate,'message','privacy_scope_blocked'),
        'message','同意闸门未通过（需要池内同意句）','trace_written',false);
      RETURN jsonb_build_object('response',v_response,'state',v_state);
    END IF;
    v_req_flag := v_cfg->'characters'->v_character->'phase_gate'->>'flag';
    IF v_gate = 'consent_L2_L3' AND v_req_flag IS NOT NULL
       AND NOT (v_flags ? v_req_flag) AND NOT (v_speech_flags ? v_req_flag) THEN
      v_response := jsonb_build_object('code',41006,
        'data',jsonb_build_object('reason','phase_gate','flag',v_req_flag,'message','phase_gate_unmet'),
        'message','同意闸门未通过（需要池内同意句）','trace_written',false);
      RETURN jsonb_build_object('response',v_response,'state',v_state);
    END IF;
    SELECT value INTO v_pool_entry FROM jsonb_array_elements(v_cfg->'pool') AS p(value)
     WHERE p.value->>'text_id' = p_agree_text_id LIMIT 1;
    IF v_pool_entry IS NULL THEN
      v_response := jsonb_build_object('code',41006,
        'data',jsonb_build_object('reason','agree_text_id_required','gate',v_gate),
        'message','同意闸门未通过（需要池内同意句）','trace_written',false);
      RETURN jsonb_build_object('response',v_response,'state',v_state);
    END IF;
    v_prefix := CASE WHEN v_gate = 'consent_L2_L3' THEN 'consent_l2l3_' ELSE 'consent_l3l4_' END;
    IF left(coalesce(p_agree_text_id,''), length(v_prefix)) <> v_prefix THEN
      v_response := jsonb_build_object('code',41006,
        'data',jsonb_build_object('reason','agree_text_id_wrong_gate','gate',v_gate),
        'message','同意闸门未通过（需要池内同意句）','trace_written',false);
      RETURN jsonb_build_object('response',v_response,'state',v_state);
    END IF;
    IF coalesce(p_agree_uttered,false) IS NOT TRUE THEN
      v_response := jsonb_build_object('code',41006,
        'data',jsonb_build_object('reason','agree_text_not_uttered','gate',v_gate),
        'message','同意闸门未通过（需要池内同意句）','trace_written',false);
      RETURN jsonb_build_object('response',v_response,'state',v_state);
    END IF;
  END IF;

  -- flags 单调只增：effects.flags_set + speech flags，白名单过滤、去重
  FOR r IN
    SELECT value AS f FROM jsonb_array_elements_text(coalesce(v_effects->'flags_set','[]'::jsonb))
    UNION ALL SELECT value FROM jsonb_array_elements_text(v_speech_flags) LOOP
    v_flag := r.f;
    IF v_flag IS NOT NULL AND v_flag <> ''
       AND (v_cfg->'flag_whitelist') ? v_flag
       AND NOT (v_flags ? v_flag) AND NOT (v_new_flags ? v_flag) THEN
      v_new_flags := v_new_flags || to_jsonb(v_flag);
    END IF;
  END LOOP;
  v_flags := v_flags || v_new_flags;

  -- branch_ref
  FOR r IN SELECT value AS b FROM jsonb_array_elements(coalesce(v_pattern->'branch_on_match','[]'::jsonb)) LOOP
    IF r.b->>'flag' IS NOT NULL AND v_speech_flags ? (r.b->>'flag') THEN
      v_branch_ref := r.b->>'route'; EXIT;
    END IF;
  END LOOP;

  -- affinity + level（一次最多升一级）
  FOR r IN SELECT key AS name, value AS dv FROM jsonb_each_text(coalesce(v_effects->'affinity_delta','{}'::jsonb)) LOOP
    CONTINUE WHEN NOT ((v_cfg->'romanceable') ? r.name);
    v_before := coalesce((v_aff->>r.name)::integer,0);
    v_m := coalesce((v_cfg->'characters'->r.name->>'advance_mult')::numeric,1);
    IF v_cfg->'characters'->r.name->'phase_gate' IS NOT NULL
       AND v_flags ? (v_cfg->'characters'->r.name->'phase_gate'->>'flag') THEN
      v_m := coalesce((v_cfg->'characters'->r.name->>'advance_mult_inner')::numeric, v_m);
    END IF;
    v_delta := r.dv::numeric * v_m;
    IF p_semantic_char IS NOT NULL AND r.name = p_semantic_char THEN
      v_delta := v_delta + p_semantic_delta;   -- 单步语义微调封顶 ±1（§3 保证）
    END IF;
    v_after := greatest(0, v_before + round(v_delta)::integer);
    v_aff := jsonb_set(v_aff, ARRAY[r.name], to_jsonb(v_after));
    IF v_before <> v_after THEN
      v_aff_changes := v_aff_changes || jsonb_build_object(r.name,
        jsonb_build_object('from',v_before,'to',v_after,'delta',v_after-v_before));
    END IF;
    v_new_level := vn_level_for_points(v_after);
    v_old_level := coalesce((v_levels->>r.name)::integer,0);
    IF v_new_level > v_old_level THEN
      v_new_level := least(v_new_level, v_old_level + 1);
      v_levels := jsonb_set(v_levels, ARRAY[r.name], to_jsonb(v_new_level));
      v_level_changes := v_level_changes || jsonb_build_object(r.name,
        jsonb_build_object('from',v_old_level,'to',v_new_level));
    END IF;
  END LOOP;
  IF v_character IS NOT NULL AND v_gate IS NOT NULL THEN
    v_target := CASE WHEN v_gate = 'consent_L2_L3' THEN 3 ELSE 4 END;
    v_old_level := coalesce((v_levels->>v_character)::integer,0);
    IF v_old_level < v_target THEN
      v_levels := jsonb_set(v_levels, ARRAY[v_character], to_jsonb(least(v_old_level+1, v_target)));
      v_level_changes := v_level_changes || jsonb_build_object(v_character,
        jsonb_build_object('from',v_old_level,'to',least(v_old_level+1,v_target)));
    END IF;
  END IF;

  -- world / fired / tick / 选下一幕
  v_world := coalesce(v_state->'world','{}'::jsonb);
  FOR r IN SELECT key AS k, value AS dv FROM jsonb_each_text(coalesce(v_effects->'state_delta','{}'::jsonb)) LOOP
    v_world := jsonb_set(v_world, ARRAY[r.k],
      to_jsonb(coalesce((v_world->>r.k)::numeric,0) + r.dv::numeric));
  END LOOP;
  v_fired := coalesce(v_state->'fired','[]'::jsonb) || jsonb_build_array(p_event_id);
  -- 去重保序
  SELECT coalesce(jsonb_agg(s.value ORDER BY s.mn),'[]'::jsonb) INTO v_fired
    FROM (SELECT f.value, min(f.ord) AS mn
            FROM jsonb_array_elements_text(v_fired) WITH ORDINALITY AS f(value,ord)
           GROUP BY f.value) AS s;
  v_pick := vn_pick_event(jsonb_build_object(
    'level',v_levels,'affinity',v_aff,'flags',v_flags,'fired',v_fired,
    'world',v_world,'tick',coalesce((v_state->>'tick')::integer,0),
    'prng',coalesce((v_state->>'prng')::numeric,(v_state->>'prng_state')::numeric,0)));
  v_xp := least(p_turn_count * 3, 12);
  IF v_effects->>'achievement' IS NOT NULL THEN
    v_ach := v_ach || to_jsonb(v_effects->>'achievement');
  END IF;
  IF v_new_flags ? 'bought_bread' AND NOT (v_ach ? 'pain_chaud') THEN
    v_ach := v_ach || to_jsonb('pain_chaud'::text);
  END IF;

  v_state := v_state || jsonb_build_object(
    'level',v_levels,'affinity',v_aff,'flags',v_flags,'locks',v_locks,'world',v_world,
    'fired',v_fired,'tick',coalesce((v_state->>'tick')::integer,0)+1,
    'step_no',coalesce((v_state->>'step_no')::integer,0)+1,
    'prng',(v_pick->>'prng')::bigint,'prev_event_id',p_event_id,
    'scene_event_id',v_pick->'id','choices',coalesce(v_pick->'choices','[]'::jsonb));
  v_response := jsonb_build_object(
    'code',0,'step_no',v_state->>'step_no','replayed',false,
    'state_json',vn_state_project(v_state),'flags_set',v_new_flags,
    'branch_ref',v_branch_ref,'level_changes',v_level_changes,
    'affinity_changes',v_aff_changes,'xp_granted',v_xp,'achievements',v_ach,
    'evidence',jsonb_build_object('pattern_id',p_event_id,
      'matched_groups',v_last->'hit_groups','forbidden_hits',v_forbidden_hits,
      'agree_text_id',p_agree_text_id,'versions',p_versions,
      'turn_ids',p_turn_ids,'consent_gate',v_gate,
      'branch_ref',v_branch_ref,'on_fail',v_last->>'on_fail',
      'slot_injected',(v_last->>'slot_injected')::boolean));
  RETURN jsonb_build_object('response',v_response,'state',v_state);
END $fn$;

-- ==== 下一条语句 ====

-- ---- §5 vn_step_atomic(12参) ----
CREATE OR REPLACE FUNCTION vn_step_atomic(
  p_run_id uuid, p_owner_id text /* deprecated 占位：NULL/'' 忽略，非空须等于 auth.uid() */,
  p_idempotency_key text, p_step_no integer,
  p_content_version text, p_affinity_config_version text,
  p_event_id text, p_state_json jsonb /* deprecated 占位，函数体不读 */,
  p_response_json jsonb /* 仅读 evidence.agree_text_id / client_version 作审计引用 */,
  p_dialogue_turn_ids jsonb, p_choice_id text,
  p_semantic_verdict jsonb DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $fn$
DECLARE
  v_owner text;
  v_run vn_runs%ROWTYPE;
  v_first jsonb;
  v_claimed integer;
  v_event text;
  v_pattern jsonb;
  v_slots jsonb;
  v_due jsonb;
  v_turn record;
  v_speech jsonb;
  v_fr text;
  v_results jsonb := '[]'::jsonb;
  v_turn_count integer := 0;
  v_agree text;
  v_agree_text text;
  v_agree_norm text;
  v_agree_uttered boolean := false;
  v_versions jsonb;
  v_settle jsonb;
  v_response jsonb;
  v_now text;
  v_sem jsonb;
  v_sem_fr text;
  v_sem_char text;
  v_sem_delta integer := 0;
BEGIN
  -- ① owner：auth.uid() 是唯一真相；p_owner_id 仅作 deprecated 声称校验
  IF auth.uid() IS NULL THEN
    RETURN jsonb_build_object('code',41008,'message','无权访问这份存档');
  END IF;
  v_owner := auth.uid()::text;
  IF coalesce(p_owner_id, '') <> '' AND p_owner_id <> v_owner THEN
    RETURN jsonb_build_object('code',41008,'message','无权访问这份存档');
  END IF;
  SELECT * INTO v_run FROM vn_runs
   WHERE run_id = p_run_id AND owner_id = v_owner FOR UPDATE;
  IF NOT FOUND THEN
    RETURN jsonb_build_object('code',41008,'message','无权访问这份存档');
  END IF;

  -- ② 双版本（与存档比，不信客户端结算值）
  IF v_run.content_version <> p_content_version
     OR v_run.affinity_config_version <> p_affinity_config_version THEN
    RETURN jsonb_build_object('code',41002,'message','双版本不符');
  END IF;

  -- ③ 幂等重放
  SELECT response_json INTO v_first FROM vn_trace
   WHERE run_id = p_run_id AND idempotency_key = p_idempotency_key;
  IF FOUND THEN
    RETURN v_first || jsonb_build_object('replayed', true);
  END IF;

  -- ④ 步号单调
  IF p_step_no <> v_run.step_no + 1 THEN
    RETURN jsonb_build_object('code',41001,'message','步号跳步');
  END IF;

  -- ⑤ 事件 / choice 权威映射
  v_event := coalesce(p_event_id, v_run.state_json->>'scene_event_id');
  IF v_event IS NULL
     OR (v_run.state_json ? 'scene_event_id' AND v_event <> v_run.state_json->>'scene_event_id')
     OR p_choice_id IS NULL
     OR p_choice_id NOT IN (v_event, v_event || ':continue', 'continue:' || v_event) THEN
    RETURN jsonb_build_object('code',41001,'message','非法 choice_id / 跳步');
  END IF;
  v_pattern := vn_frozen_pattern(v_event);
  IF v_pattern IS NULL THEN
    RETURN jsonb_build_object('code',41001,'message','未知冻结 pattern');
  END IF;

  -- ⑥ 轮次跨 run 复用防重
  IF EXISTS (
    SELECT 1 FROM vn_trace t,
         jsonb_array_elements_text(t.dialogue_turn_ids) AS old_id,
         jsonb_array_elements_text(p_dialogue_turn_ids) AS new_id
    WHERE t.owner_id = v_owner
      AND t.run_id <> p_run_id
      AND old_id.value = new_id.value
  ) THEN
    RETURN jsonb_build_object('code',41009,'message','对话轮已消费');
  END IF;
  IF jsonb_typeof(p_dialogue_turn_ids) <> 'array'
     OR jsonb_array_length(p_dialogue_turn_ids) = 0 THEN
    RETURN jsonb_build_object('code',41003,'message','语言证据缺失');
  END IF;

  -- ⑦ 槽位：冻结白名单首值 + 到期词卡（due_word）
  v_slots := vn_frozen_slots(v_event);
  IF position('{{due_word}}' in v_pattern::text) > 0 THEN
    SELECT jsonb_build_object('due_word', w.word) INTO v_due
      FROM review_logs r JOIN word_cards w ON w.id = r.card_id
     WHERE r.owner_id = v_owner AND w.owner_id = v_owner
       AND r.next_due <= to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')
     ORDER BY r.next_due, r.id LIMIT 1;
    IF v_due IS NOT NULL THEN v_slots := v_slots || v_due; END IF;
  END IF;

  -- ⑧ 权威文本 + 规则判定（收集全部结果，交给 vn_settlement 出失败码）
  FOR v_turn IN SELECT value FROM jsonb_array_elements(p_dialogue_turn_ids) AS x(value) LOOP
    BEGIN
      SELECT fr INTO v_fr FROM dialogue_turns
       WHERE id = (v_turn.value #>> '{}')::bigint
         AND owner_id = v_owner AND role = 'user';
    EXCEPTION WHEN invalid_text_representation THEN
      RETURN jsonb_build_object('code',41009,'message','对话轮 id 非法');
    END;
    IF v_fr IS NULL THEN
      RETURN jsonb_build_object('code',41009,'message','对话轮不属本用户');
    END IF;
    v_speech := vn_speech_act_match(v_fr, v_pattern, v_slots);
    v_results := v_results || jsonb_build_array(v_speech);
    v_turn_count := v_turn_count + 1;
  END LOOP;

  -- ⑧b 语义判定（TASK-0125/0126）：校验失败整对象置 NULL，不拒绝步骤；redline 41010 拒绝
  v_sem := vn_validate_semantic_verdict(p_semantic_verdict, v_fr);
  IF v_sem IS NOT NULL AND (v_sem->>'redline_flag')::boolean THEN
    RETURN jsonb_build_object('code',41010,'message','检测到违反服务安全边界的内容');
  END IF;
  v_sem_char := coalesce(nullif(vn_frozen_slots(v_event)->>'character',''), NULL);
  v_sem_delta := vn_semantic_delta(v_sem, v_sem_char);

  -- ⑨ consent 同意句：仅取引用，权威文本必须在 dialogue_turns 中真实存在（不限 role）
  v_agree := nullif(p_response_json#>>'{evidence,agree_text_id}', '');
  IF v_agree IS NOT NULL THEN
    SELECT p.value->>'text' INTO v_agree_text
      FROM jsonb_array_elements(vn_frozen_cfg()->'pool') AS p(value)
     WHERE p.value->>'text_id' = v_agree LIMIT 1;
    IF v_agree_text IS NOT NULL THEN
      v_agree_norm := vn_normalize(v_agree_text);
      SELECT EXISTS (
        SELECT 1 FROM dialogue_turns d
         WHERE d.owner_id = v_owner AND vn_normalize(coalesce(d.fr,'')) = v_agree_norm
      ) INTO v_agree_uttered;
    END IF;
  END IF;

  -- ⑩ SQL 内结算（p_state_json / p_response_json 的结算字段完全不参与）
  v_now := to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"');
  v_versions := jsonb_build_object(
    'content_version', p_content_version,
    'affinity_config_version', p_affinity_config_version,
    'client_version', coalesce(p_response_json#>>'{evidence,client_version}',''));
  v_settle := vn_settlement(v_event, v_run.state_json, v_results, p_dialogue_turn_ids,
                            v_turn_count, v_agree, coalesce(v_agree_uttered,false),
                            v_versions, v_now, v_sem_delta, v_sem_char);
  v_response := v_settle->'response';
  IF coalesce((v_response->>'code')::integer, 0) <> 0 THEN
    RETURN v_response;  -- 41004/41005/41006：零 trace、零 run 更新
  END IF;

  -- ⑪ 语义观测写入 response_json（shadow 也写，供分析；不改 state）
  v_response := v_response || CASE
    WHEN v_sem IS NULL THEN jsonb_build_object('semantic_mode', vn_semantic_mode(),
                                              'semantic_verdict', NULL)
    ELSE jsonb_build_object('semantic_mode', vn_semantic_mode(),
                            'semantic_verdict', v_sem, 'semantic_delta', v_sem_delta) END;

  -- ⑪b 原子占位 + 落库（只写 SQL 自己算出的 state / response）
  INSERT INTO vn_trace (run_id, owner_id, step_no, event_id, choice_id,
                        dialogue_turn_ids, idempotency_key, content_version,
                        affinity_config_version, state_json, response_json,
                        created_at, status)
  VALUES (p_run_id, v_owner, p_step_no, v_event, p_choice_id,
          p_dialogue_turn_ids, p_idempotency_key, p_content_version,
          p_affinity_config_version, v_settle->'state', v_response, v_now, 'ok')
  ON CONFLICT (run_id, idempotency_key) DO NOTHING
  RETURNING step_no INTO v_claimed;
  IF v_claimed IS NULL THEN
    SELECT response_json INTO v_first FROM vn_trace
     WHERE run_id = p_run_id AND idempotency_key = p_idempotency_key;
    RETURN COALESCE(v_first, '{}'::jsonb) || jsonb_build_object('replayed', true);
  END IF;
  UPDATE vn_runs SET state_json = v_settle->'state', step_no = p_step_no,
         updated_at = v_now
   WHERE run_id = p_run_id AND owner_id = v_owner;
  RETURN v_response;
END $fn$;

-- ==== 下一条语句 ====

-- ---- §6 DCL ----
-- §6 DCL：函数签名变更后重新授权（原 11 参授权对新签名无效，必须更新）
REVOKE ALL ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,jsonb)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,jsonb)
  TO authenticated;
REVOKE ALL ON FUNCTION vn_validate_semantic_verdict(jsonb,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_delta(jsonb,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_normalize(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_semantic_mode() FROM PUBLIC, anon, authenticated;
