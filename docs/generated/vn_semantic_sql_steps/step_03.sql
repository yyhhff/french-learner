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

  v_norm_ev := vn_semantic_normalize(v_ev);
  v_norm_fr := vn_semantic_normalize(coalesce(p_authoritative_fr,''));
  IF v_norm_ev = '' OR position(v_norm_ev in v_norm_fr) = 0 THEN RETURN NULL; END IF;

  RETURN p_verdict;
END $fn$;
