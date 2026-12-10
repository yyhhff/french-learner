CREATE OR REPLACE FUNCTION vn_semantic_mode() RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT 'shadow'::text;   -- off | shadow | enforce；真机签收后由用户拍板改为 enforce
$fn$;
