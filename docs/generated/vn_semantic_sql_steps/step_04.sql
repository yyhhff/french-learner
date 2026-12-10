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
