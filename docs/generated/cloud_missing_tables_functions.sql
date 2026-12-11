-- TASK-0140 · 云端缺失表 + 缺失 RPC 一次性补齐（手机端 "could not found the table/function" 根治）
-- 目标应用：wbapp_EJ9n73H0NPfXIMXefG2J9F（PostgREST / WorkBuddy 托管 PostgreSQL）
--
-- 本脚本做什么：
--   建 6 张表：input_texts / input_lines / input_words / reading_logs /
--              pronunciation_progress / grammar_error_log
--              （前 4 张为任务指定；input_lines 被 api.js:472 inputDetail 直接查询，
--                grammar_error_log 是 log_grammar_error 的落库表，本地 grammar.py:279 同源）
--   建 4 个函数：log_grammar_error / upsert_pron_progress /
--                collect_input_words / complete_reading
--   依赖顺序：§1 建表+索引 → §2 RLS/授权 → §3 函数 → §4 函数授权（函数必须先存在，
--             否则 REVOKE/GRANT ON FUNCTION 报 "function does not exist"，见 VN_CLOUD_SQL_EXEC.md:15）
--
-- 契约对齐（deploy_workbuddy/frontend/js/api.js）：
--   log_grammar_error(p_tag,p_scene_id,p_user_text,p_recast_text,p_source) → integer 同类累计次数
--     （api.js:279-287 接受 number 或 {count}/{error_count}；语义=grammar.on_recast 先 log 后 tag_count）
--   upsert_pron_progress(p_rule_id,p_stage,p_self_assessed) → jsonb 单行对象（非数组！
--     api.js:909 用 normalizeRow 而非 normalizeRows，PostgREST 对 RETURNS TABLE 会返回数组，故用 jsonb）
--   collect_input_words(p_text_id,p_words) → jsonb {text_id,collected,already_existed,skipped}
--     （api.js:921 对 collected 做 normalizeRows，故 collected 必须是对象数组、snake_case 字段）
--   complete_reading(p_text_id) → jsonb {first_time,read_count}（reading.js:128-132）
--
-- 权限：参照云端 vn_* 既有范式（docs/VN_CLOUD_SQL_EXEC.md:20/49-56）——
--   用户数据函数 REVOKE PUBLIC/anon + GRANT authenticated；以 auth.uid() 定 owner，
--   anon 调用一律先报 "auth.uid() is null"，不产生脏数据。
--   公开语料表 anon/authenticated 只读；用户表只放行本人 SELECT/INSERT/UPDATE。
--
-- 偏差（有意为之，见交付说明）：
--   a) self_assessed 用 INTEGER 0/1（与本地 db.py:206 及 api.js:27-35 dbBoolFields 一致；
--      CLOUD_MIGRATION_MAP 写 BOOLEAN，但 api.js 注释明确云列实为 INTEGER）。
--   b) complete_reading 只写 reading_logs，不写 skill_events/xp_events/users
--      （这三张表云端不存在；前端只读 first_time/read_count，不受影响）。
--   c) 不写 users.xp / skill_events：避免引用不存在的表导致 RPC 整体失败。
--
-- 上云后核验（按顺序执行）：
--   SELECT p.proname, pg_get_function_arguments(p.oid) AS args
--     FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
--    WHERE n.nspname='public'
--      AND p.proname IN ('log_grammar_error','upsert_pron_progress',
--                        'collect_input_words','complete_reading')
--    ORDER BY p.proname;
--   SELECT tablename FROM pg_tables WHERE schemaname='public'
--     AND tablename IN ('input_texts','input_lines','input_words','reading_logs',
--                       'pronunciation_progress','grammar_error_log')
--    ORDER BY tablename;
--   -- 预期：4 行函数 + 6 行表；参数依次为
--   -- log_grammar_error: p_tag text, p_scene_id text, p_user_text text, p_recast_text text, p_source text
--   -- upsert_pron_progress: p_rule_id text, p_stage text, p_self_assessed integer
--   -- collect_input_words: p_text_id text, p_words text[]
--   -- complete_reading: p_text_id text
--
-- 纯 PostgreSQL DDL，幂等（IF NOT EXISTS / CREATE OR REPLACE / DO 守卫），可直接整段执行。


-- ============================================================ §1 表 + 索引

-- 6.1 公开语料：短文
CREATE TABLE IF NOT EXISTS public.input_texts (
  id          text PRIMARY KEY,
  title       text NOT NULL,
  format      text NOT NULL,
  cefr_level  text NOT NULL,
  topic       text NOT NULL,
  body_fr     text NOT NULL,
  body_cn     text NOT NULL,
  audio_url   text,
  audio_text  text,
  word_count  integer NOT NULL,
  sort_order  integer NOT NULL DEFAULT 0,
  created_at  text NOT NULL,
  updated_at  text NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_input_texts_level
  ON public.input_texts (cefr_level, sort_order, id);

-- 6.2 公开语料：句子（api.js:472 直接 select，之前缺表也会报 table not found）
CREATE TABLE IF NOT EXISTS public.input_lines (
  id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  text_id   text NOT NULL REFERENCES public.input_texts(id) ON DELETE CASCADE,
  seq       integer NOT NULL,
  speaker   text,
  fr        text NOT NULL,
  cn        text NOT NULL,
  audio_url text,
  UNIQUE (text_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_input_lines_text ON public.input_lines (text_id, seq);

-- 6.3 公开语料：生词；word_card_id 只由 collect_input_words RPC 回填
CREATE TABLE IF NOT EXISTS public.input_words (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  text_id       text NOT NULL REFERENCES public.input_texts(id) ON DELETE CASCADE,
  line_seq      integer,
  word          text NOT NULL,
  meaning       text NOT NULL,
  pos           text,
  cefr_level    text,
  example       text,
  pronunciation text,
  word_card_id  bigint,
  UNIQUE (text_id, word)
);
CREATE INDEX IF NOT EXISTS idx_input_words_text
  ON public.input_words (text_id, line_seq, word);

-- 6.4 用户表：已读记录（本地 db.py:175）
CREATE TABLE IF NOT EXISTS public.reading_logs (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id   text NOT NULL DEFAULT auth.uid(),
  text_id    text NOT NULL,
  cefr_level text,
  title      text,
  created_at text NOT NULL,
  UNIQUE (owner_id, text_id)
);
CREATE INDEX IF NOT EXISTS idx_reading_owner_created
  ON public.reading_logs (owner_id, created_at);

-- 6.5 用户表：读音规则掌握度（本地 db.py:200；self_assessed=INTEGER 0/1）
CREATE TABLE IF NOT EXISTS public.pronunciation_progress (
  owner_id           text NOT NULL DEFAULT auth.uid(),
  rule_id            text NOT NULL,
  stage              text NOT NULL DEFAULT 'seen'
                     CHECK (stage IN ('seen', 'learned', 'confident')),
  practice_count     integer NOT NULL DEFAULT 0,
  last_practiced_at  text,
  self_assessed      integer NOT NULL DEFAULT 0,
  PRIMARY KEY (owner_id, rule_id)
);
CREATE INDEX IF NOT EXISTS idx_pron_progress_owner
  ON public.pronunciation_progress (owner_id);
CREATE INDEX IF NOT EXISTS idx_pron_progress_owner_stage
  ON public.pronunciation_progress (owner_id, stage);

-- 6.6 用户表：语法错误流水（本地 grammar.py:280；log_grammar_error 计数源）
CREATE TABLE IF NOT EXISTS public.grammar_error_log (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id    text NOT NULL DEFAULT auth.uid(),
  tag         text NOT NULL,
  scene_id    text,
  user_text   text,
  recast_text text,
  source      text,
  created_at  text NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_grammar_owner_tag
  ON public.grammar_error_log (owner_id, tag, created_at DESC);


-- ============================================================ §2 RLS + 表授权

ALTER TABLE public.input_texts            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.input_lines            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.input_words            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reading_logs           ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pronunciation_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.grammar_error_log      ENABLE ROW LEVEL SECURITY;

-- CREATE POLICY 不幂等，用 DO 守卫；重复执行整段脚本不报错。
DO $ddl$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='input_texts'
                   AND policyname='input_texts_public_select') THEN
    CREATE POLICY input_texts_public_select ON public.input_texts
      FOR SELECT TO anon, authenticated USING (true);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='input_lines'
                   AND policyname='input_lines_public_select') THEN
    CREATE POLICY input_lines_public_select ON public.input_lines
      FOR SELECT TO anon, authenticated USING (true);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='input_words'
                   AND policyname='input_words_public_select') THEN
    CREATE POLICY input_words_public_select ON public.input_words
      FOR SELECT TO anon, authenticated USING (true);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='reading_logs'
                   AND policyname='reading_logs_self_select') THEN
    CREATE POLICY reading_logs_self_select ON public.reading_logs
      FOR SELECT TO authenticated USING (owner_id = auth.uid());
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='reading_logs'
                   AND policyname='reading_logs_self_insert') THEN
    CREATE POLICY reading_logs_self_insert ON public.reading_logs
      FOR INSERT TO authenticated WITH CHECK (owner_id = auth.uid());
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='pronunciation_progress'
                   AND policyname='pronunciation_progress_self_select') THEN
    CREATE POLICY pronunciation_progress_self_select ON public.pronunciation_progress
      FOR SELECT TO authenticated USING (owner_id = auth.uid());
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='pronunciation_progress'
                   AND policyname='pronunciation_progress_self_insert') THEN
    CREATE POLICY pronunciation_progress_self_insert ON public.pronunciation_progress
      FOR INSERT TO authenticated WITH CHECK (owner_id = auth.uid());
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='pronunciation_progress'
                   AND policyname='pronunciation_progress_self_update') THEN
    CREATE POLICY pronunciation_progress_self_update ON public.pronunciation_progress
      FOR UPDATE TO authenticated USING (owner_id = auth.uid())
      WITH CHECK (owner_id = auth.uid());
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='grammar_error_log'
                   AND policyname='grammar_error_log_self_select') THEN
    CREATE POLICY grammar_error_log_self_select ON public.grammar_error_log
      FOR SELECT TO authenticated USING (owner_id = auth.uid());
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies
                 WHERE schemaname='public' AND tablename='grammar_error_log'
                   AND policyname='grammar_error_log_self_insert') THEN
    CREATE POLICY grammar_error_log_self_insert ON public.grammar_error_log
      FOR INSERT TO authenticated WITH CHECK (owner_id = auth.uid());
  END IF;
END $ddl$;

-- 语料只读；用户表只给 authenticated（写路径走 SECURITY DEFINER RPC）。
GRANT SELECT ON public.input_texts            TO anon, authenticated;
GRANT SELECT ON public.input_lines            TO anon, authenticated;
GRANT SELECT ON public.input_words            TO anon, authenticated;
GRANT SELECT, INSERT ON public.reading_logs           TO authenticated;
GRANT SELECT, INSERT, UPDATE ON public.pronunciation_progress TO authenticated;
GRANT SELECT, INSERT ON public.grammar_error_log      TO authenticated;


-- ============================================================ §3 四个 RPC

-- ① log_grammar_error：记一条语法错误，返回当前用户同类累计次数。
--    语义与本地 grammar.on_recast（grammar.py:412-413：先 log_error 再 tag_count）一致，
--    api.js:283-287 的 PUSH_THRESHOLD=3 判定因此不会漂移。
CREATE OR REPLACE FUNCTION public.log_grammar_error(
  p_tag         text,
  p_scene_id    text,
  p_user_text   text,
  p_recast_text text,
  p_source      text
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $fn$
DECLARE
  v_uid   text := auth.uid();
  v_count integer;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'log_grammar_error: auth.uid() is null';
  END IF;
  IF p_tag IS NULL OR btrim(p_tag) = '' THEN
    RETURN 0;
  END IF;
  INSERT INTO public.grammar_error_log
    (owner_id, tag, scene_id, user_text, recast_text, source, created_at)
  VALUES
    (v_uid, p_tag, p_scene_id, p_user_text, p_recast_text, p_source,
     to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'));
  SELECT count(*)::integer INTO v_count
    FROM public.grammar_error_log
   WHERE owner_id = v_uid AND tag = p_tag;
  RETURN v_count;
END $fn$;

-- ② upsert_pron_progress：返回单个 jsonb 对象（不是数组！api.js:909 normalizeRow）。
--    practice_count 服务端 +1；self_assessed 只增不减；stage 非法值按"未传"处理。
CREATE OR REPLACE FUNCTION public.upsert_pron_progress(
  p_rule_id       text,
  p_stage         text,
  p_self_assessed integer
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $fn$
DECLARE
  v_uid       text := auth.uid();
  v_ts        text := to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"');
  v_new_stage text;
  v_old_stage text;
  v_old_self  integer;
  v_count     integer;
  v_self      integer;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'upsert_pron_progress: auth.uid() is null';
  END IF;
  IF p_rule_id IS NULL OR btrim(p_rule_id) = '' THEN
    RAISE EXCEPTION 'upsert_pron_progress: p_rule_id is required';
  END IF;
  IF p_stage IN ('seen', 'learned', 'confident') THEN
    v_new_stage := p_stage;
  ELSE
    v_new_stage := NULL;  -- 非法/缺省 → 保留旧值（新记录用 seen）
  END IF;

  -- 同一 (owner,rule) 并发串行化：不依赖唯一约束写法，重跑不重复建行。
  PERFORM pg_advisory_xact_lock(hashtext(v_uid || ':pron:' || p_rule_id));

  SELECT stage, self_assessed, practice_count
    INTO v_old_stage, v_old_self, v_count
    FROM public.pronunciation_progress
   WHERE owner_id = v_uid AND rule_id = p_rule_id;

  IF NOT FOUND THEN
    v_count := 1;
    v_self  := CASE WHEN COALESCE(p_self_assessed, 0) > 0 THEN 1 ELSE 0 END;
    INSERT INTO public.pronunciation_progress
      (owner_id, rule_id, stage, practice_count, last_practiced_at, self_assessed)
    VALUES
      (v_uid, p_rule_id, COALESCE(v_new_stage, 'seen'), v_count, v_ts, v_self);
  ELSE
    v_count := COALESCE(v_count, 0) + 1;
    IF p_self_assessed IS NULL THEN
      v_self := COALESCE(v_old_self, 0);
    ELSE
      v_self := CASE WHEN COALESCE(v_old_self, 0) = 1 OR p_self_assessed > 0
                     THEN 1 ELSE 0 END;
    END IF;
    UPDATE public.pronunciation_progress
       SET stage = COALESCE(v_new_stage, v_old_stage),
           practice_count = v_count,
           last_practiced_at = v_ts,
           self_assessed = v_self
     WHERE owner_id = v_uid AND rule_id = p_rule_id;
  END IF;

  RETURN jsonb_build_object(
    'rule_id', p_rule_id,
    'stage', COALESCE(v_new_stage, v_old_stage, 'seen'),
    'practice_count', v_count,
    'last_practiced_at', v_ts,
    'self_assessed', v_self
  );
END $fn$;

-- ③ collect_input_words：多表原子写 + 回填 input_words.word_card_id。
--    幂等：同上 (owner,word) advisory lock + 先查后插；重跑只回填、不重复建卡/复习记录。
--    文本不存在返回 JSON null（api.js:919 → null → apiError，与本地 404 语义一致）。
CREATE OR REPLACE FUNCTION public.collect_input_words(
  p_text_id text,
  p_words   text[]
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $fn$
DECLARE
  v_uid       text := auth.uid();
  v_ts        text := to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"');
  v_rec       record;
  v_word      text;
  v_meaning   text;
  v_card_id   bigint;
  v_existed   boolean;
  v_card_json jsonb;
  v_collected jsonb := '[]'::jsonb;
  v_already   jsonb := '[]'::jsonb;
  v_skipped   jsonb := '[]'::jsonb;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'collect_input_words: auth.uid() is null';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.input_texts WHERE id = p_text_id) THEN
    RETURN 'null'::jsonb;
  END IF;

  FOR v_rec IN
    SELECT iw.*
      FROM public.input_words iw
     WHERE iw.text_id = p_text_id
       AND (p_words IS NULL OR cardinality(p_words) = 0 OR iw.word = ANY (p_words))
     ORDER BY (iw.line_seq IS NULL), iw.line_seq, iw.word
  LOOP
    v_word    := v_rec.word;
    v_meaning := v_rec.meaning;
    IF v_word IS NULL OR btrim(v_word) = '' OR v_meaning IS NULL OR btrim(v_meaning) = '' THEN
      v_skipped := v_skipped || jsonb_build_array(COALESCE(v_word, ''));
      CONTINUE;
    END IF;

    PERFORM pg_advisory_xact_lock(hashtext(v_uid || ':card:' || v_word));
    SELECT c.id INTO v_card_id
      FROM public.word_cards c
     WHERE c.owner_id = v_uid AND c.word = v_word;
    v_existed := FOUND;

    IF NOT v_existed THEN
      INSERT INTO public.word_cards
        (owner_id, word, meaning, pos, example, pronunciation, cefr_level,
         source_scene_id, created_at)
      VALUES
        (v_uid, v_word, v_meaning, v_rec.pos, v_rec.example, v_rec.pronunciation,
         v_rec.cefr_level, NULL, v_ts)
      RETURNING id INTO v_card_id;
      -- 与本地 create_card（db.py:745-752）同源：初始复习态 next_due=now，ease=2.5
      INSERT INTO public.review_logs
        (owner_id, card_id, repetitions, ease_factor, interval_days,
         next_due, last_reviewed_at, total_reviews)
      VALUES
        (v_uid, v_card_id, 0, 2.5, 0, v_ts, NULL, 0);
    END IF;

    UPDATE public.input_words iw
       SET word_card_id = v_card_id
     WHERE iw.id = v_rec.id;

    SELECT to_jsonb(c) INTO v_card_json
      FROM public.word_cards c
     WHERE c.id = v_card_id;
    v_collected := v_collected || jsonb_build_array(v_card_json);
    IF v_existed THEN
      v_already := v_already || jsonb_build_array(v_word);
    END IF;
  END LOOP;

  RETURN jsonb_build_object(
    'text_id', p_text_id,
    'collected', v_collected,
    'already_existed', v_already,
    'skipped', v_skipped
  );
END $fn$;

-- ④ complete_reading：幂等首读；只写 reading_logs（云端暂无 skill_events/xp_events/users）。
CREATE OR REPLACE FUNCTION public.complete_reading(
  p_text_id text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $fn$
DECLARE
  v_uid    text := auth.uid();
  v_ts     text := to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"');
  v_title  text;
  v_level  text;
  v_first  boolean := false;
  v_count  integer;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'complete_reading: auth.uid() is null';
  END IF;
  SELECT title, cefr_level INTO v_title, v_level
    FROM public.input_texts
   WHERE id = p_text_id;
  IF NOT FOUND THEN
    RETURN 'null'::jsonb;
  END IF;

  PERFORM pg_advisory_xact_lock(hashtext(v_uid || ':read:' || p_text_id));
  IF NOT EXISTS (SELECT 1 FROM public.reading_logs
                  WHERE owner_id = v_uid AND text_id = p_text_id) THEN
    INSERT INTO public.reading_logs
      (owner_id, text_id, cefr_level, title, created_at)
    VALUES
      (v_uid, p_text_id, v_level, v_title, v_ts);
    v_first := true;
  END IF;

  SELECT count(*)::integer INTO v_count
    FROM public.reading_logs
   WHERE owner_id = v_uid;
  RETURN jsonb_build_object('first_time', v_first, 'read_count', v_count);
END $fn$;


-- ============================================================ §4 函数授权（必须在 §3 之后）

REVOKE ALL ON FUNCTION public.log_grammar_error(text,text,text,text,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.upsert_pron_progress(text,text,integer) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.collect_input_words(text,text[]) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.complete_reading(text) FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION public.log_grammar_error(text,text,text,text,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.upsert_pron_progress(text,text,integer) TO authenticated;
GRANT EXECUTE ON FUNCTION public.collect_input_words(text,text[]) TO authenticated;
GRANT EXECUTE ON FUNCTION public.complete_reading(text) TO authenticated;
