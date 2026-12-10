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

  FOR r IN SELECT value AS b FROM jsonb_array_elements(coalesce(v_pattern->'branch_on_match','[]'::jsonb)) LOOP
    IF r.b->>'flag' IS NOT NULL AND v_speech_flags ? (r.b->>'flag') THEN
      v_branch_ref := r.b->>'route'; EXIT;
    END IF;
  END LOOP;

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
      v_delta := v_delta + coalesce(p_semantic_delta, 0);   -- 单步语义微调封顶 ±1（§3 保证）；NULL 视为不调整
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

  v_world := coalesce(v_state->'world','{}'::jsonb);
  FOR r IN SELECT key AS k, value AS dv FROM jsonb_each_text(coalesce(v_effects->'state_delta','{}'::jsonb)) LOOP
    v_world := jsonb_set(v_world, ARRAY[r.k],
      to_jsonb(coalesce((v_world->>r.k)::numeric,0) + r.dv::numeric));
  END LOOP;
  v_fired := coalesce(v_state->'fired','[]'::jsonb) || jsonb_build_array(p_event_id);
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
