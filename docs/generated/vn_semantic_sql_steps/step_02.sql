CREATE OR REPLACE FUNCTION vn_semantic_normalize(p_text text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT regexp_replace(
           regexp_replace(lower(p_text), '[^\w\s]', '', 'g'),  -- 去标点/符号（\w 保留字母数字）
           '\s+', ' ', 'g')                                    -- 折叠空白
$fn$;
