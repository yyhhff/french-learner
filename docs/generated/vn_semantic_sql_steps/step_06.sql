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

  IF v_run.content_version <> p_content_version
     OR v_run.affinity_config_version <> p_affinity_config_version THEN
    RETURN jsonb_build_object('code',41002,'message','双版本不符');
  END IF;

  SELECT response_json INTO v_first FROM vn_trace
   WHERE run_id = p_run_id AND idempotency_key = p_idempotency_key;
  IF FOUND THEN
    RETURN v_first || jsonb_build_object('replayed', true);
  END IF;

  IF p_step_no <> v_run.step_no + 1 THEN
    RETURN jsonb_build_object('code',41001,'message','步号跳步');
  END IF;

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

  v_slots := vn_frozen_slots(v_event);
  IF position('{{due_word}}' in v_pattern::text) > 0 THEN
    SELECT jsonb_build_object('due_word', w.word) INTO v_due
      FROM review_logs r JOIN word_cards w ON w.id = r.card_id
     WHERE r.owner_id = v_owner AND w.owner_id = v_owner
       AND r.next_due <= to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')
     ORDER BY r.next_due, r.id LIMIT 1;
    IF v_due IS NOT NULL THEN v_slots := v_slots || v_due; END IF;
  END IF;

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

  v_sem := vn_validate_semantic_verdict(p_semantic_verdict, v_fr);
  IF v_sem IS NOT NULL AND (v_sem->>'redline_flag')::boolean THEN
    RETURN jsonb_build_object('code',41010,'message','检测到违反服务安全边界的内容');
  END IF;
  v_sem_char := coalesce(nullif(vn_frozen_slots(v_event)->>'character',''), NULL);
  v_sem_delta := vn_semantic_delta(v_sem, v_sem_char);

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

  v_response := v_response || CASE
    WHEN v_sem IS NULL THEN jsonb_build_object('semantic_mode', vn_semantic_mode(),
                                              'semantic_verdict', NULL)
    ELSE jsonb_build_object('semantic_mode', vn_semantic_mode(),
                            'semantic_verdict', v_sem, 'semantic_delta', v_sem_delta) END;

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
