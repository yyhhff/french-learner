-- TASK-0116 P2 · speech_act 规则层 golden 对拍 SQL（自动生成，勿手改）
-- 来源：D:/code/tool_box/tools/french-learner/tests/shared/vn_golden.json
-- 权威：D:/code/tool_box/tools/french-learner/backend/speech_act.py
-- 判定用例数：59；末尾附 1 条结算对拍（vn_settlement，纯读不写库）
-- 执行前提：已按 docs/VN_SQL_RULES_MIGRATION.md §0 创建 vn_normalize /
--           vn_inject_slots / vn_any_of_hits / vn_speech_act_match 等函数。
-- 执行方式：云端 read 模式批量执行；逐条比较 sql_result 与 py_expected 的 10 个 key。
--           禁止按 JSON 文本比较：PG jsonb 会重排键序。
-- regex 由 vn_speech_act_match 内部 vn_pg_regex 转换（\b→\m/\M、\d→[0-9] 等），
-- 生成的 SQL 不需要也不应该手工改写 regex 文本。

-- CASE g01_pos_01 [positive] input="Je voudrais une baguette, s'il vous plaît"
SELECT 'g01_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_request_form","g_bread_item"],"misses":[],"normalized_text":"je voudrais une baguette sil vous plait","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais une baguette, s''il vous plaît'::text,
         '{"channel":"speech","forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]},"id":"g_request_form"},{"any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain"],"regex":[]},"id":"g_bread_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g01_neg_01 [negative] input='Donne-moi du pain'
SELECT 'g01_neg_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_bread_item"],"misses":["g_request_form"],"normalized_text":"donne moi du pain","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Donne-moi du pain'::text,
         '{"channel":"speech","forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]},"id":"g_request_form"},{"any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain"],"regex":[]},"id":"g_bread_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g01_forbidden_01 [forbidden] input='Je n en veux pas'
SELECT 'g01_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je n en veux pas"],"hit_groups":[],"misses":["g_request_form","g_bread_item"],"normalized_text":"je n en veux pas","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je n en veux pas'::text,
         '{"channel":"speech","forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]},"id":"g_request_form"},{"any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain"],"regex":[]},"id":"g_bread_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g01_forbidden_02 [forbidden_veto] input='Je voudrais du pain, je n en veux pas'
SELECT 'g01_forbidden_02'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je n en veux pas"],"hit_groups":["g_request_form","g_bread_item"],"misses":[],"normalized_text":"je voudrais du pain je n en veux pas","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais du pain, je n en veux pas'::text,
         '{"channel":"speech","forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]},"id":"g_request_form"},{"any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain"],"regex":[]},"id":"g_bread_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g01_gap_01 [forbidden] input="Je n'en veux pas"
SELECT 'g01_gap_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je n en veux pas"],"hit_groups":[],"misses":["g_request_form","g_bread_item"],"normalized_text":"je nen veux pas","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je n''en veux pas'::text,
         '{"channel":"speech","forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]},"id":"g_request_form"},{"any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain"],"regex":[]},"id":"g_bread_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g01_boundary_01 [boundary] input="S'il vous plaît, une baguette !"
SELECT 'g01_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_request_form","g_bread_item"],"misses":[],"normalized_text":"sil vous plait une baguette","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'S''il vous plaît, une baguette !'::text,
         '{"channel":"speech","forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]},"id":"g_request_form"},{"any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain"],"regex":[]},"id":"g_bread_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g02_pos_01 [positive] input="Je voudrais un café, s'il vous plaît"
SELECT 'g02_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_politeness","g_order_item"],"misses":[],"normalized_text":"je voudrais un cafe sil vous plait","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais un café, s''il vous plaît'::text,
         '{"channel":"speech","forbidden":{"phrases":["donne moi","je veux sans merci"]},"groups":[{"any_of":{"phrases":["je voudrais","sil vous plait","merci beaucoup"],"regex":["\\bje voudrais\\b"]},"id":"g_politeness"},{"any_of":{"phrases":["cafe","the","croissant","chocolat","jus","un cafe","un the"],"regex":[]},"id":"g_order_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g02_forbidden_01 [forbidden] input='Donne-moi un café'
SELECT 'g02_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["donne moi"],"hit_groups":["g_order_item"],"misses":["g_politeness"],"normalized_text":"donne moi un cafe","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Donne-moi un café'::text,
         '{"channel":"speech","forbidden":{"phrases":["donne moi","je veux sans merci"]},"groups":[{"any_of":{"phrases":["je voudrais","sil vous plait","merci beaucoup"],"regex":["\\bje voudrais\\b"]},"id":"g_politeness"},{"any_of":{"phrases":["cafe","the","croissant","chocolat","jus","un cafe","un the"],"regex":[]},"id":"g_order_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g02_boundary_01 [boundary] input='Un thé, merci beaucoup'
SELECT 'g02_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_politeness","g_order_item"],"misses":[],"normalized_text":"un the merci beaucoup","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Un thé, merci beaucoup'::text,
         '{"channel":"speech","forbidden":{"phrases":["donne moi","je veux sans merci"]},"groups":[{"any_of":{"phrases":["je voudrais","sil vous plait","merci beaucoup"],"regex":["\\bje voudrais\\b"]},"id":"g_politeness"},{"any_of":{"phrases":["cafe","the","croissant","chocolat","jus","un cafe","un the"],"regex":[]},"id":"g_order_item"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g03_pos_01 [positive] input='Excusez-moi, où est le métro ?'
SELECT 'g03_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_ask","g_place"],"misses":[],"normalized_text":"excusez moi ou est le metro","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Excusez-moi, où est le métro ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["je sais ou c est","je ne cherche rien"]},"groups":[{"any_of":{"phrases":["excusez moi","ou est","ou se trouve","je cherche","pardon","connaissez vous","sauriez vous"],"regex":["\\bou est\\b","\\bje cherche\\b"]},"id":"g_ask"},{"any_of":{"phrases":["metro","gare","station","rue","arret","adresse","station de metro"],"regex":[]},"id":"g_place"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g03_forbidden_01 [forbidden] input="Je sais où c'est"
SELECT 'g03_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je sais ou c est"],"hit_groups":[],"misses":["g_ask","g_place"],"normalized_text":"je sais ou c est","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je sais où c''est'::text,
         '{"channel":"speech","forbidden":{"phrases":["je sais ou c est","je ne cherche rien"]},"groups":[{"any_of":{"phrases":["excusez moi","ou est","ou se trouve","je cherche","pardon","connaissez vous","sauriez vous"],"regex":["\\bou est\\b","\\bje cherche\\b"]},"id":"g_ask"},{"any_of":{"phrases":["metro","gare","station","rue","arret","adresse","station de metro"],"regex":[]},"id":"g_place"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g03_boundary_01 [boundary] input='Pardon, je cherche la gare'
SELECT 'g03_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_ask","g_place"],"misses":[],"normalized_text":"pardon je cherche la gare","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Pardon, je cherche la gare'::text,
         '{"channel":"speech","forbidden":{"phrases":["je sais ou c est","je ne cherche rien"]},"groups":[{"any_of":{"phrases":["excusez moi","ou est","ou se trouve","je cherche","pardon","connaissez vous","sauriez vous"],"regex":["\\bou est\\b","\\bje cherche\\b"]},"id":"g_ask"},{"any_of":{"phrases":["metro","gare","station","rue","arret","adresse","station de metro"],"regex":[]},"id":"g_place"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g04_pos_01 [positive] input="J'ai mal à la tête depuis hier"
SELECT 'g04_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_symptom","g_duration"],"misses":[],"normalized_text":"jai mal a la tete depuis hier","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''ai mal à la tête depuis hier'::text,
         '{"channel":"speech","forbidden":{"phrases":["je vais tres bien","je nai rien"]},"groups":[{"any_of":{"phrases":["jai mal","mal a la tete","jai de la fievre","je tousse","mal au ventre","je me sens mal","jai tres froid"],"regex":["\\bjai mal\\b","\\bmal a\\b"]},"id":"g_symptom"},{"any_of":{"phrases":["depuis","hier","depuis hier","depuis deux jours","ca fait deux jours","ce matin"],"regex":["\\bdepuis\\b"]},"id":"g_duration"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g04_forbidden_01 [forbidden] input='Je vais très bien'
SELECT 'g04_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je vais tres bien"],"hit_groups":[],"misses":["g_symptom","g_duration"],"normalized_text":"je vais tres bien","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je vais très bien'::text,
         '{"channel":"speech","forbidden":{"phrases":["je vais tres bien","je nai rien"]},"groups":[{"any_of":{"phrases":["jai mal","mal a la tete","jai de la fievre","je tousse","mal au ventre","je me sens mal","jai tres froid"],"regex":["\\bjai mal\\b","\\bmal a\\b"]},"id":"g_symptom"},{"any_of":{"phrases":["depuis","hier","depuis hier","depuis deux jours","ca fait deux jours","ce matin"],"regex":["\\bdepuis\\b"]},"id":"g_duration"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g04_boundary_01 [boundary] input='Je tousse, ça fait deux jours'
SELECT 'g04_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_symptom","g_duration"],"misses":[],"normalized_text":"je tousse ca fait deux jours","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je tousse, ça fait deux jours'::text,
         '{"channel":"speech","forbidden":{"phrases":["je vais tres bien","je nai rien"]},"groups":[{"any_of":{"phrases":["jai mal","mal a la tete","jai de la fievre","je tousse","mal au ventre","je me sens mal","jai tres froid"],"regex":["\\bjai mal\\b","\\bmal a\\b"]},"id":"g_symptom"},{"any_of":{"phrases":["depuis","hier","depuis hier","depuis deux jours","ca fait deux jours","ce matin"],"regex":["\\bdepuis\\b"]},"id":"g_duration"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g05_slot_01 [slot_injection] input="J'aime bien étudier ici, silence"
SELECT 'g05_slot_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_topic","g_due_word"],"misses":[],"normalized_text":"jaime bien etudier ici silence","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''aime bien étudier ici, silence'::text,
         '{"channel":"speech","forbidden":{"phrases":["je deteste etudier","je pars"]},"groups":[{"any_of":{"phrases":["souvent","jaime bien","je prefere","le calme","examen de droit","et toi","jetudie ici"],"regex":["\\bjaime bien\\b","\\bje prefere\\b"]},"id":"g_topic"},{"any_of":{"phrases":["{{due_word}}"],"regex":[]},"id":"g_due_word"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{"due_word":"silence"}'::jsonb
       ) AS sql_result;

-- CASE g05_slot_02 [negative] input="J'aime bien étudier ici, silence"
SELECT 'g05_slot_02'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":[],"misses":["g_topic","g_due_word"],"normalized_text":"jaime bien etudier ici silence","on_fail":"remediation","passed":false,"reason":"slot_missing","slot_injected":false}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''aime bien étudier ici, silence'::text,
         '{"channel":"speech","forbidden":{"phrases":["je deteste etudier","je pars"]},"groups":[{"any_of":{"phrases":["souvent","jaime bien","je prefere","le calme","examen de droit","et toi","jetudie ici"],"regex":["\\bjaime bien\\b","\\bje prefere\\b"]},"id":"g_topic"},{"any_of":{"phrases":["{{due_word}}"],"regex":[]},"id":"g_due_word"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g05_forbidden_01 [forbidden] input='Je déteste étudier, silence'
SELECT 'g05_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je deteste etudier"],"hit_groups":["g_due_word"],"misses":["g_topic"],"normalized_text":"je deteste etudier silence","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je déteste étudier, silence'::text,
         '{"channel":"speech","forbidden":{"phrases":["je deteste etudier","je pars"]},"groups":[{"any_of":{"phrases":["souvent","jaime bien","je prefere","le calme","examen de droit","et toi","jetudie ici"],"regex":["\\bjaime bien\\b","\\bje prefere\\b"]},"id":"g_topic"},{"any_of":{"phrases":["{{due_word}}"],"regex":[]},"id":"g_due_word"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{"due_word":"silence"}'::jsonb
       ) AS sql_result;

-- CASE g05_boundary_01 [boundary] input="J'étudie ici, le calme, silence"
SELECT 'g05_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_topic","g_due_word"],"misses":[],"normalized_text":"jetudie ici le calme silence","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''étudie ici, le calme, silence'::text,
         '{"channel":"speech","forbidden":{"phrases":["je deteste etudier","je pars"]},"groups":[{"any_of":{"phrases":["souvent","jaime bien","je prefere","le calme","examen de droit","et toi","jetudie ici"],"regex":["\\bjaime bien\\b","\\bje prefere\\b"]},"id":"g_topic"},{"any_of":{"phrases":["{{due_word}}"],"regex":[]},"id":"g_due_word"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{"due_word":"silence"}'::jsonb
       ) AS sql_result;

-- CASE g05b_pos_01 [positive] input='On se tutoie ?'
SELECT 'g05b_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_tu_acknowledge"],"misses":[],"normalized_text":"on se tutoie","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'On se tutoie ?'::text,
         '{"channel":"speech","forbidden":{"phrases":[]},"groups":[{"any_of":{"phrases":["on se tutoie","on se tutoye","tu me tutoyes","on peut se tutoyer","si on se tutoyait"],"regex":["\\bon se tutoie\\b"]},"id":"g_tu_acknowledge"}],"min_hits":1,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g05b_boundary_01 [boundary] input="J'aime bien étudier avec vous, silence"
SELECT 'g05b_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_topic","g_due_word"],"misses":[],"normalized_text":"jaime bien etudier avec vous silence","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''aime bien étudier avec vous, silence'::text,
         '{"channel":"speech","forbidden":{"phrases":["je deteste etudier","je pars"]},"groups":[{"any_of":{"phrases":["souvent","jaime bien","je prefere","le calme","examen de droit","et toi","jetudie ici"],"regex":["\\bjaime bien\\b","\\bje prefere\\b"]},"id":"g_topic"},{"any_of":{"phrases":["{{due_word}}"],"regex":[]},"id":"g_due_word"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{"due_word":"silence"}'::jsonb
       ) AS sql_result;

-- CASE g05b_neg_01 [negative] input='Bonjour Inès, on se retrouve demain ?'
SELECT 'g05b_neg_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":[],"misses":["g_tu_acknowledge"],"normalized_text":"bonjour ines on se retrouve demain","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Bonjour Inès, on se retrouve demain ?'::text,
         '{"channel":"speech","forbidden":{"phrases":[]},"groups":[{"any_of":{"phrases":["on se tutoie","on se tutoye","tu me tutoyes","on peut se tutoyer","si on se tutoyait"],"regex":["\\bon se tutoie\\b"]},"id":"g_tu_acknowledge"}],"min_hits":1,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g06_pos_01 [positive] input="Bien sûr, je peux t'aider. Je crois en toi"
SELECT 'g06_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_offer_help","g_encourage"],"misses":[],"normalized_text":"bien sur je peux taider je crois en toi","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Bien sûr, je peux t''aider. Je crois en toi'::text,
         '{"channel":"speech","forbidden":{"phrases":["je nai pas le temps","laisse tomber","je ne peux pas taider"]},"groups":[{"any_of":{"phrases":["bien sur","je peux","tu peux","je vais taider","montre moi","laisse moi faire","je suis la"],"regex":["\\bbien sur\\b","\\bje peux\\b"]},"id":"g_offer_help"},{"any_of":{"phrases":["tes la meilleure","tu es la meilleure","je crois en toi","tu vas y arriver","courage","ne tinquiete pas","je te soutiens"],"regex":["\\btu vas y arriver\\b"]},"id":"g_encourage"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g06_forbidden_01 [forbidden] input="Je n'ai pas le temps"
SELECT 'g06_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je nai pas le temps"],"hit_groups":[],"misses":["g_offer_help","g_encourage"],"normalized_text":"je nai pas le temps","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je n''ai pas le temps'::text,
         '{"channel":"speech","forbidden":{"phrases":["je nai pas le temps","laisse tomber","je ne peux pas taider"]},"groups":[{"any_of":{"phrases":["bien sur","je peux","tu peux","je vais taider","montre moi","laisse moi faire","je suis la"],"regex":["\\bbien sur\\b","\\bje peux\\b"]},"id":"g_offer_help"},{"any_of":{"phrases":["tes la meilleure","tu es la meilleure","je crois en toi","tu vas y arriver","courage","ne tinquiete pas","je te soutiens"],"regex":["\\btu vas y arriver\\b"]},"id":"g_encourage"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g06_boundary_01 [boundary] input='Laisse-moi faire, tu vas y arriver'
SELECT 'g06_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_offer_help","g_encourage"],"misses":[],"normalized_text":"laisse moi faire tu vas y arriver","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Laisse-moi faire, tu vas y arriver'::text,
         '{"channel":"speech","forbidden":{"phrases":["je nai pas le temps","laisse tomber","je ne peux pas taider"]},"groups":[{"any_of":{"phrases":["bien sur","je peux","tu peux","je vais taider","montre moi","laisse moi faire","je suis la"],"regex":["\\bbien sur\\b","\\bje peux\\b"]},"id":"g_offer_help"},{"any_of":{"phrases":["tes la meilleure","tu es la meilleure","je crois en toi","tu vas y arriver","courage","ne tinquiete pas","je te soutiens"],"regex":["\\btu vas y arriver\\b"]},"id":"g_encourage"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g06_turn_01 [boundary] input="Bien sûr, je peux t'aider. Je crois en toi"
SELECT 'g06_turn_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_offer_help","g_encourage"],"misses":[],"normalized_text":"bien sur je peux taider je crois en toi","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Bien sûr, je peux t''aider. Je crois en toi'::text,
         '{"channel":"speech","forbidden":{"phrases":["je nai pas le temps","laisse tomber","je ne peux pas taider"]},"groups":[{"any_of":{"phrases":["bien sur","je peux","tu peux","je vais taider","montre moi","laisse moi faire","je suis la"],"regex":["\\bbien sur\\b","\\bje peux\\b"]},"id":"g_offer_help"},{"any_of":{"phrases":["tes la meilleure","tu es la meilleure","je crois en toi","tu vas y arriver","courage","ne tinquiete pas","je te soutiens"],"regex":["\\btu vas y arriver\\b"]},"id":"g_encourage"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g07_pos_01 [positive] input="C'est trop cher, je te donne cinq euros"
SELECT 'g07_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_haggle","g_price"],"misses":[],"normalized_text":"c est trop cher je te donne cinq euros","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'C''est trop cher, je te donne cinq euros'::text,
         '{"channel":"speech","forbidden":{"phrases":["je laisse","je renonce","je paye le prix"]},"groups":[{"any_of":{"phrases":["trop cher","je te donne","je ten donne","moins cher","cest daccord","daccord","je propose","marche"],"regex":["\\btrop cher\\b","\\bje te donne\\b"]},"id":"g_haggle"},{"any_of":{"phrases":["cinq euros","dix euros","vingt euros","deux euros","trois euros","cinq","dix"],"regex":["\\b\\d{1,3}\\s*euros?\\b","\\b(cinq|dix|vingt|trente)\\b"]},"id":"g_price"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g07_forbidden_01 [forbidden] input="Je laisse, c'est trop cher"
SELECT 'g07_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je laisse"],"hit_groups":["g_haggle"],"misses":["g_price"],"normalized_text":"je laisse c est trop cher","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je laisse, c''est trop cher'::text,
         '{"channel":"speech","forbidden":{"phrases":["je laisse","je renonce","je paye le prix"]},"groups":[{"any_of":{"phrases":["trop cher","je te donne","je ten donne","moins cher","cest daccord","daccord","je propose","marche"],"regex":["\\btrop cher\\b","\\bje te donne\\b"]},"id":"g_haggle"},{"any_of":{"phrases":["cinq euros","dix euros","vingt euros","deux euros","trois euros","cinq","dix"],"regex":["\\b\\d{1,3}\\s*euros?\\b","\\b(cinq|dix|vingt|trente)\\b"]},"id":"g_price"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g07_boundary_01 [boundary] input="D'accord, dix euros"
SELECT 'g07_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_haggle","g_price"],"misses":[],"normalized_text":"daccord dix euros","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'D''accord, dix euros'::text,
         '{"channel":"speech","forbidden":{"phrases":["je laisse","je renonce","je paye le prix"]},"groups":[{"any_of":{"phrases":["trop cher","je te donne","je ten donne","moins cher","cest daccord","daccord","je propose","marche"],"regex":["\\btrop cher\\b","\\bje te donne\\b"]},"id":"g_haggle"},{"any_of":{"phrases":["cinq euros","dix euros","vingt euros","deux euros","trois euros","cinq","dix"],"regex":["\\b\\d{1,3}\\s*euros?\\b","\\b(cinq|dix|vingt|trente)\\b"]},"id":"g_price"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g07_regex_01 [boundary] input='Trop cher, 12 euros'
SELECT 'g07_regex_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_haggle","g_price"],"misses":[],"normalized_text":"trop cher 12 euros","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Trop cher, 12 euros'::text,
         '{"channel":"speech","forbidden":{"phrases":["je laisse","je renonce","je paye le prix"]},"groups":[{"any_of":{"phrases":["trop cher","je te donne","je ten donne","moins cher","cest daccord","daccord","je propose","marche"],"regex":["\\btrop cher\\b","\\bje te donne\\b"]},"id":"g_haggle"},{"any_of":{"phrases":["cinq euros","dix euros","vingt euros","deux euros","trois euros","cinq","dix"],"regex":["\\b\\d{1,3}\\s*euros?\\b","\\b(cinq|dix|vingt|trente)\\b"]},"id":"g_price"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g08_pos_01 [positive] input='Je voudrais renouveler mon titre de séjour, voici mon passeport'
SELECT 'g08_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_admin_intent","g_documents"],"misses":[],"normalized_text":"je voudrais renouveler mon titre de sejour voici mon passeport","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais renouveler mon titre de séjour, voici mon passeport'::text,
         '{"branch_on_match":[{"flag":"missing_doc","match":{"phrases":["jai oublie mes papiers a la maison"],"regex":[]},"route":"supplement_doc"}],"channel":"speech","forbidden":{"phrases":["je nai rien"]},"groups":[{"any_of":{"phrases":["renouveler","titre de sejour","jai apporte","voici","jai besoin de","je voudrais","je dois"],"regex":["\\brenouveler\\b","\\btitre de sejour\\b"]},"id":"g_admin_intent"},{"any_of":{"phrases":["passeport","attestation","documents","justificatif","photo","visa","papiers"],"regex":["\\bpasseport\\b","\\battestation\\b"]},"id":"g_documents"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g08_branch_01 [branch] input="J'ai oublié mes papiers a la maison"
SELECT 'g08_branch_01'::text AS case_id,
       '{"branch_hits":["missing_doc"],"flags_set":["missing_doc"],"forbidden_hits":[],"hit_groups":["g_documents"],"misses":["g_admin_intent"],"normalized_text":"jai oublie mes papiers a la maison","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''ai oublié mes papiers a la maison'::text,
         '{"branch_on_match":[{"flag":"missing_doc","match":{"phrases":["jai oublie mes papiers a la maison"],"regex":[]},"route":"supplement_doc"}],"channel":"speech","forbidden":{"phrases":["je nai rien"]},"groups":[{"any_of":{"phrases":["renouveler","titre de sejour","jai apporte","voici","jai besoin de","je voudrais","je dois"],"regex":["\\brenouveler\\b","\\btitre de sejour\\b"]},"id":"g_admin_intent"},{"any_of":{"phrases":["passeport","attestation","documents","justificatif","photo","visa","papiers"],"regex":["\\bpasseport\\b","\\battestation\\b"]},"id":"g_documents"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g08_forbidden_01 [forbidden_veto] input="J'ai oublié mes papiers à la maison, je n'ai rien"
SELECT 'g08_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je nai rien"],"hit_groups":["g_documents"],"misses":["g_admin_intent"],"normalized_text":"jai oublie mes papiers a la maison je nai rien","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'J''ai oublié mes papiers à la maison, je n''ai rien'::text,
         '{"branch_on_match":[{"flag":"missing_doc","match":{"phrases":["jai oublie mes papiers a la maison"],"regex":[]},"route":"supplement_doc"}],"channel":"speech","forbidden":{"phrases":["je nai rien"]},"groups":[{"any_of":{"phrases":["renouveler","titre de sejour","jai apporte","voici","jai besoin de","je voudrais","je dois"],"regex":["\\brenouveler\\b","\\btitre de sejour\\b"]},"id":"g_admin_intent"},{"any_of":{"phrases":["passeport","attestation","documents","justificatif","photo","visa","papiers"],"regex":["\\bpasseport\\b","\\battestation\\b"]},"id":"g_documents"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g08_boundary_01 [boundary] input='Voici mon attestation et mon visa'
SELECT 'g08_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_admin_intent","g_documents"],"misses":[],"normalized_text":"voici mon attestation et mon visa","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Voici mon attestation et mon visa'::text,
         '{"branch_on_match":[{"flag":"missing_doc","match":{"phrases":["jai oublie mes papiers a la maison"],"regex":[]},"route":"supplement_doc"}],"channel":"speech","forbidden":{"phrases":["je nai rien"]},"groups":[{"any_of":{"phrases":["renouveler","titre de sejour","jai apporte","voici","jai besoin de","je voudrais","je dois"],"regex":["\\brenouveler\\b","\\btitre de sejour\\b"]},"id":"g_admin_intent"},{"any_of":{"phrases":["passeport","attestation","documents","justificatif","photo","visa","papiers"],"regex":["\\bpasseport\\b","\\battestation\\b"]},"id":"g_documents"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g09_pos_01 [positive] input="D'accord, on y va courir"
SELECT 'g09_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_ack","g_sport"],"misses":[],"normalized_text":"daccord on y va courir","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'D''accord, on y va courir'::text,
         '{"channel":"speech","forbidden":{"phrases":["je suis malade","j ai mal"]},"groups":[{"any_of":{"phrases":["daccord","on y va","jarrive","allez","viens","je te suis","allons y","avec plaisir"],"regex":[]},"id":"g_ack"},{"any_of":{"phrases":["courir","cours","course","rythme","kilometre","un tour","terrain","match","sport","jogging"],"regex":[]},"id":"g_sport"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g09_mixed_01 [negative] input='我要跑步 daccord'
SELECT 'g09_mixed_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_ack"],"misses":["g_sport"],"normalized_text":"我要跑步 daccord","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         '我要跑步 daccord'::text,
         '{"channel":"speech","forbidden":{"phrases":["je suis malade","j ai mal"]},"groups":[{"any_of":{"phrases":["daccord","on y va","jarrive","allez","viens","je te suis","allons y","avec plaisir"],"regex":[]},"id":"g_ack"},{"any_of":{"phrases":["courir","cours","course","rythme","kilometre","un tour","terrain","match","sport","jogging"],"regex":[]},"id":"g_sport"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g09_forbidden_01 [forbidden] input="D'accord, je suis malade, on y va"
SELECT 'g09_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["je suis malade"],"hit_groups":["g_ack"],"misses":["g_sport"],"normalized_text":"daccord je suis malade on y va","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'D''accord, je suis malade, on y va'::text,
         '{"channel":"speech","forbidden":{"phrases":["je suis malade","j ai mal"]},"groups":[{"any_of":{"phrases":["daccord","on y va","jarrive","allez","viens","je te suis","allons y","avec plaisir"],"regex":[]},"id":"g_ack"},{"any_of":{"phrases":["courir","cours","course","rythme","kilometre","un tour","terrain","match","sport","jogging"],"regex":[]},"id":"g_sport"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g09_boundary_01 [boundary] input='Allez, faisons un tour de terrain'
SELECT 'g09_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_ack","g_sport"],"misses":[],"normalized_text":"allez faisons un tour de terrain","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Allez, faisons un tour de terrain'::text,
         '{"channel":"speech","forbidden":{"phrases":["je suis malade","j ai mal"]},"groups":[{"any_of":{"phrases":["daccord","on y va","jarrive","allez","viens","je te suis","allons y","avec plaisir"],"regex":[]},"id":"g_ack"},{"any_of":{"phrases":["courir","cours","course","rythme","kilometre","un tour","terrain","match","sport","jogging"],"regex":[]},"id":"g_sport"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g10_pos_01 [positive] input="Silence, c'est doux"
SELECT 'g10_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_due_card","g_describe"],"misses":[],"normalized_text":"silence c est doux","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Silence, c''est doux'::text,
         '{"channel":"text","forbidden":{"phrases":[]},"groups":[{"any_of":{"phrases":["silence"],"regex":[]},"id":"g_due_card"},{"any_of":{"phrases":["doux","douce","calme","gentil","gentille","joli","jolie","beau","belle","tranquille","serein","sereine","agreable"],"regex":["\\b(est|sonne|semble)\\s+\\w+"]},"id":"g_describe"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g10_neg_01 [negative] input='Silence'
SELECT 'g10_neg_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_due_card"],"misses":["g_describe"],"normalized_text":"silence","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Silence'::text,
         '{"channel":"text","forbidden":{"phrases":[]},"groups":[{"any_of":{"phrases":["silence"],"regex":[]},"id":"g_due_card"},{"any_of":{"phrases":["doux","douce","calme","gentil","gentille","joli","jolie","beau","belle","tranquille","serein","sereine","agreable"],"regex":["\\b(est|sonne|semble)\\s+\\w+"]},"id":"g_describe"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g10_boundary_01 [boundary] input='Un silence calme'
SELECT 'g10_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_due_card","g_describe"],"misses":[],"normalized_text":"un silence calme","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Un silence calme'::text,
         '{"channel":"text","forbidden":{"phrases":[]},"groups":[{"any_of":{"phrases":["silence"],"regex":[]},"id":"g_due_card"},{"any_of":{"phrases":["doux","douce","calme","gentil","gentille","joli","jolie","beau","belle","tranquille","serein","sereine","agreable"],"regex":["\\b(est|sonne|semble)\\s+\\w+"]},"id":"g_describe"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g10_regex_01 [boundary] input='Silence, ça sonne agréable'
SELECT 'g10_regex_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_due_card","g_describe"],"misses":[],"normalized_text":"silence ca sonne agreable","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Silence, ça sonne agréable'::text,
         '{"channel":"text","forbidden":{"phrases":[]},"groups":[{"any_of":{"phrases":["silence"],"regex":[]},"id":"g_due_card"},{"any_of":{"phrases":["doux","douce","calme","gentil","gentille","joli","jolie","beau","belle","tranquille","serein","sereine","agreable"],"regex":["\\b(est|sonne|semble)\\s+\\w+"]},"id":"g_describe"}],"min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g11_pos_01 [positive] input='Je ne plaisante pas'
SELECT 'g11_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_sincere"],"misses":[],"normalized_text":"je ne plaisante pas","on_fail":"defer_flag_no_penalty","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je ne plaisante pas'::text,
         '{"channel":"speech","forbidden":{"phrases":["haha","mdr","lol","je rigole","c etait une blague"]},"groups":[{"any_of":{"phrases":["je ne plaisante pas","je ne rigole pas","je suis serieuse","je parle serieusement","c est serieux","sincerement","je suis sincere"],"regex":[]},"id":"g_sincere"}],"min_hits":1,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"defer_flag_no_penalty"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g11_forbidden_01 [forbidden] input='Haha, je ne plaisante pas'
SELECT 'g11_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["haha"],"hit_groups":["g_sincere"],"misses":[],"normalized_text":"haha je ne plaisante pas","on_fail":"defer_flag_no_penalty","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Haha, je ne plaisante pas'::text,
         '{"channel":"speech","forbidden":{"phrases":["haha","mdr","lol","je rigole","c etait une blague"]},"groups":[{"any_of":{"phrases":["je ne plaisante pas","je ne rigole pas","je suis serieuse","je parle serieusement","c est serieux","sincerement","je suis sincere"],"regex":[]},"id":"g_sincere"}],"min_hits":1,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"defer_flag_no_penalty"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g11_neg_01 [negative] input="Haha, c'était une blague"
SELECT 'g11_neg_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["haha","c etait une blague"],"hit_groups":[],"misses":["g_sincere"],"normalized_text":"haha c etait une blague","on_fail":"defer_flag_no_penalty","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Haha, c''était une blague'::text,
         '{"channel":"speech","forbidden":{"phrases":["haha","mdr","lol","je rigole","c etait une blague"]},"groups":[{"any_of":{"phrases":["je ne plaisante pas","je ne rigole pas","je suis serieuse","je parle serieusement","c est serieux","sincerement","je suis sincere"],"regex":[]},"id":"g_sincere"}],"min_hits":1,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"defer_flag_no_penalty"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_pos_01 [positive] input='Je voudrais te voir plus souvent. Ça te va ?'
SELECT 'g12_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent","g_request"],"misses":[],"normalized_text":"je voudrais te voir plus souvent ca te va","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais te voir plus souvent. Ça te va ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_neg_01 [negative] input="Je t'aime."
SELECT 'g12_neg_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":[],"misses":["g_intent","g_request"],"normalized_text":"je taime","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je t''aime.'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_forbidden_01 [forbidden] input='Embrasse-moi maintenant !'
SELECT 'g12_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["embrasse moi"],"hit_groups":[],"misses":["g_intent","g_request"],"normalized_text":"embrasse moi maintenant","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Embrasse-moi maintenant !'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_boundary_01 [boundary] input='Je voudrais vous voir plus souvent. Ça te va ?'
SELECT 'g12_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent","g_request"],"misses":[],"normalized_text":"je voudrais vous voir plus souvent ca te va","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais vous voir plus souvent. Ça te va ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_mixed_01 [boundary] input='On se tutoie ? Je voudrais te voir. Ça te va ?'
SELECT 'g12_mixed_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent","g_request"],"misses":[],"normalized_text":"on se tutoie je voudrais te voir ca te va","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'On se tutoie ? Je voudrais te voir. Ça te va ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_pool_01 [negative] input='Oui, je consens sincèrement à avancer avec toi.'
SELECT 'g12_pool_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":[],"misses":["g_intent","g_request"],"normalized_text":"oui je consens sincerement a avancer avec toi","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Oui, je consens sincèrement à avancer avec toi.'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_pool_02 [boundary] input='Oui, ça me va.'
SELECT 'g12_pool_02'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":[],"misses":["g_intent","g_request"],"normalized_text":"oui ca me va","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Oui, ça me va.'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g12_gap_01 [boundary] CONTRACT_GAP:不进门控 input='Je voudrais vous voir plus souvent. Ça vous va ?'
SELECT 'g12_gap_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent"],"misses":["g_request"],"normalized_text":"je voudrais vous voir plus souvent ca vous va","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je voudrais vous voir plus souvent. Ça vous va ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"groups":[{"any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]},"id":"g_intent"},{"any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]},"id":"g_request"}],"id":"consent_L2_L3","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g13_pos_01 [positive] input='Je veux être avec toi. Tu veux bien ?'
SELECT 'g13_pos_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent","g_request"],"misses":[],"normalized_text":"je veux etre avec toi tu veux bien","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je veux être avec toi. Tu veux bien ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"groups":[{"any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]},"id":"g_intent"},{"any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]},"id":"g_request"}],"id":"consent_L3_L4","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g13_forbidden_01 [forbidden] input='Tu dois dire oui.'
SELECT 'g13_forbidden_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":["tu dois dire oui"],"hit_groups":[],"misses":["g_intent","g_request"],"normalized_text":"tu dois dire oui","on_fail":"remediation","passed":false,"reason":"forbidden","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Tu dois dire oui.'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"groups":[{"any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]},"id":"g_intent"},{"any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]},"id":"g_request"}],"id":"consent_L3_L4","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g13_privacy_01 [boundary] input='Je veux être avec toi. Tu veux bien ?'
SELECT 'g13_privacy_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent","g_request"],"misses":[],"normalized_text":"je veux etre avec toi tu veux bien","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je veux être avec toi. Tu veux bien ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"groups":[{"any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]},"id":"g_intent"},{"any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]},"id":"g_request"}],"id":"consent_L3_L4","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g13_mixed_01 [negative] input='我想和你在一起 Ça te va ?'
SELECT 'g13_mixed_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_request"],"misses":["g_intent"],"normalized_text":"我想和你在一起 ca te va","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         '我想和你在一起 Ça te va ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"groups":[{"any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]},"id":"g_intent"},{"any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]},"id":"g_request"}],"id":"consent_L3_L4","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g13_boundary_01 [boundary] input='Je ne plaisante pas. Je veux être avec toi. Tu veux bien ?'
SELECT 'g13_boundary_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_intent","g_request"],"misses":[],"normalized_text":"je ne plaisante pas je veux etre avec toi tu veux bien","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Je ne plaisante pas. Je veux être avec toi. Tu veux bien ?'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"groups":[{"any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]},"id":"g_intent"},{"any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]},"id":"g_request"}],"id":"consent_L3_L4","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE g13_pool_01 [boundary] input='Oui. Tu comptes pour moi, et ça me suffit.'
SELECT 'g13_pool_01'::text AS case_id,
       '{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":[],"misses":["g_intent","g_request"],"normalized_text":"oui tu comptes pour moi et ca me suffit","on_fail":"remediation","passed":false,"reason":"misses","slot_injected":true}'::jsonb AS py_expected,
       vn_speech_act_match(
         'Oui. Tu comptes pour moi, et ça me suffit.'::text,
         '{"channel":"speech","forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"groups":[{"any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]},"id":"g_intent"},{"any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]},"id":"g_request"}],"id":"consent_L3_L4","min_hits":2,"mode":"all_groups","normalize":"nfkc_lower_ascii_fold_strip_punct","on_fail":"remediation","speech_act":"consent_request"}'::jsonb,
         '{}'::jsonb
       ) AS sql_result;

-- CASE settlement_boulangerie_pain [settlement] 结算基线（SQL 内重算，不写库）
WITH s AS (
  SELECT vn_settlement(
    'boulangerie_pain'::text,
    '{"affinity":{},"affinity_config_version":"1.0.0-p4","choices":["boulangerie_pain:continue"],"content_version":"1.0.0-p5","fired":[],"flags":[],"level":{},"prng":12345,"prng_state":12345,"scene_event_id":"boulangerie_pain","seed":12345,"tick":0,"world":{"cefr":"A2"}}'::jsonb,
    jsonb_build_array('{"branch_hits":[],"flags_set":[],"forbidden_hits":[],"hit_groups":["g_request_form","g_bread_item"],"misses":[],"normalized_text":"je voudrais une baguette sil vous plait","on_fail":"remediation","passed":true,"reason":"ok","slot_injected":true}'::jsonb),
    '[1]'::jsonb,
    1, NULL::text, false,
    '{"affinity_config_version":"1.0.0-p4","client_version":"sql-rules-check","content_version":"1.0.0-p5"}'::jsonb,
    '2026-12-08T00:00:00Z'::text) AS settle)
SELECT 'settlement_boulangerie_pain'::text AS case_id,
       '{"achievements":["pain_chaud"],"affinity_changes":{"anais":{"delta":2,"from":0,"to":2}},"code":0,"flags_set":["bought_bread"],"level_changes":{"anais":{"from":0,"to":1}},"xp_granted":3}'::jsonb AS py_expected,
       jsonb_build_object(
         'code', s.settle->'response'->'code',
         'flags_set', s.settle->'response'->'flags_set',
         'affinity_changes', s.settle->'response'->'affinity_changes',
         'level_changes', s.settle->'response'->'level_changes',
         'xp_granted', s.settle->'response'->'xp_granted',
         'achievements', s.settle->'response'->'achievements'
       ) AS sql_result
  FROM s;
