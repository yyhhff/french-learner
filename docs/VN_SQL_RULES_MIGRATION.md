# VN P2 · speech_act 规则层迁移到云数据库 PL/pgSQL（TASK-0116）

> 作者：engineering-lead（程基岩）｜日期：2026-12-08
> 权威源：`backend/speech_act.py`（281 行，ADR-001 唯一判定实现）、`docs/VN_P4_CONTRACT.md` §1。
> 目标库：`wbapp_Axofthq5Vhewj6RD0IncyL`，**PG 17.11，仅 plpgsql 扩展，无 unaccent**。
> 前置：TASK-0115 的 `vn_runs` / `vn_trace` 两表与 4 个 RPC 已存在。
> **本文只给 SQL 文本，不执行任何云端写操作；DDL/DCL 由主理人统一执行。**

---

## 0. 结论与执行顺序

本包把 `normalize_text` / `speech_act_match` 完整下沉为两个纯 SQL 函数，并把 `vn_step_atomic` 改成
**服务端权威判定闸门**：owner 由 `auth.uid()` 定、判据文本从 `dialogue_turns` 按 `id + owner` 读取、
pattern 从**内嵌冻结目录**读取、slot 从冻结白名单 + 到期词卡读取；`passed=false` 时**直接返回，
零 trace / 零 run 更新**。

推荐执行顺序（全部 `CREATE OR REPLACE`，可重复执行）：

| 序 | 对象 | 类型 | 说明 |
|---|---|---|---|
| 1 | `vn_normalize(text)` | FUNC | 归一化，纯函数，无表依赖 |
| 2 | `vn_inject_slots(text,jsonb)` | FUNC | 内部：`{{key}}` 注入 |
| 3 | `vn_pg_regex(text)` | FUNC | 内部：Python re → PG ARE 转换（`\b→\m/\M`、`\d→[0-9]` 等） |
| 4 | `vn_any_of_hits(jsonb,text,text,jsonb)` | FUNC | 内部：phrases/regex 命中原语 |
| 5 | `vn_frozen_pattern(text)` | FUNC | 内部：14 条冻结 pattern 目录（12 事件 + 2 consent） |
| 6 | `vn_frozen_slots(text)` | FUNC | 内部：12 事件槽位白名单首值 |
| 7 | `vn_speech_act_match(text,jsonb,jsonb)` | FUNC | 10 键判定，签名对齐契约 |
| 8 | 结算辅助 7 函数（§4.6–§4.12） | FUNC | `vn_frozen_event_meta` → `vn_frozen_cfg` → `vn_draw` → `vn_level_for_points` → `vn_state_project` → `vn_pick_event` → `vn_settlement`（依赖顺序不可换） |
| 9 | `vn_step_atomic(...11 参...)` | FUNC | 覆盖旧函数，签名不变，内部只调用结算函数 + 落库 |
| 10 | `REVOKE/GRANT` | DCL | 必须在函数存在之后执行 |

> `vn_start` / `vn_reset` / `vn_simulate_admin` 的授权**不变**。

---

## 1. 契约对齐与已知偏差（先读，避免误判）

| 项 | Python 权威 | 本 SQL | 备注 |
|---|---|---|---|
| `vn_speech_act_match` 入参 | `(user_text, pattern, recast=None, *, slots=None, turn_count=0)` | `(user_text, pattern, slots)` | `recast`/`turn_count` 在 Python 中已被 `del`，**故意不参与判定**，故不进 SQL 签名 |
| 返回 10 键 | 插入顺序固定 | `jsonb_build_object` 按同序书写 | **PostgreSQL `jsonb` 不保留键序**（按长度/字典序规范化存储）。键名/键数/语义严格一致；对拍脚本按 key 比较，不做字符串比较 |
| 归一化 | NFKC → lower → NFD 去 M → P/S→空格 → 空白折叠 | 手工映射 + `lower()` + 组合符剥离 + P/S 映射 | 不依赖 `unaccent`；不依赖 ICU `normalize()`（见 §2） |
| `œ` / `æ` | **NFD 不分解，Python 原样保留** | 默认**保留**（`v_fold_oe_ae := false`） | 任务要求给出 `œ→oe / æ→ae` 映射，已列入表中但默认关闭：开启会与 Python/JS 字节级不一致，须同步改三端与 golden 才能启用 |
| 正则方言 | Python `re.search` | PostgreSQL ARE `~` | **`\b→\m/\M`、`\d→[0-9]`、`\s→[[:space:]]`、`\w→[[:alnum:]_]`**，经 `vn_pg_regex()` 集中转换；详见 §8 |
| 结算输入 | Python 从静态配置重算后由服务端传参 | SQL `vn_settlement` 从 `v_run.state_json` + 冻结配置自算 | `p_state_json` / `p_response_json` 的结算字段一律不读不写；前端直调下这是红线 |
| 槽位占位符 | 递归只扫字符串值 | `v_pat::text` 正则扫全文 | 冻结 pattern 的键名不含 `{{`，故等价；新配置若把占位符写进键名会偏差 |
| 字符覆盖 | Unicode 全量 | 冻结语料字符集 | `输入集合 + golden + 冻结 pattern` 已覆盖；**新字符必须补映射表**（§2） |

---

## 2. 手写字符映射表（覆盖边界）

### 2.1 法语重音 / 字母 → ASCII

下表全部在 `vn_normalize` 的 `v_accent_from[] → v_accent_to[]` 中逐项 `replace`。大小写都列，避免依赖
`lower()` 对带附加符号字符的 locale 行为。

| 组 | 映射 |
|---|---|
| a | `à á â ä ã å ā ą` / `À Á Â Ä Ã Å Ā Ą` → `a` |
| c | `ç ć č ĉ ċ` / `Ç Ć Č Ĉ Ċ` → `c` |
| e | `è é ê ë ē ę ě ĕ ė` / `È É Ê Ë Ē Ę Ě Ĕ Ė` → `e` |
| i | `ì í î ï ī į` / `Ì Í Î Ï Ī Į` → `i` |
| n | `ñ ń ň ņ` / `Ñ Ń Ň Ņ` → `n` |
| o | `ò ó ô ö õ ō ø ơ` / `Ò Ó Ô Ö Õ Ō Ø Ơ` → `o` |
| u | `ù ú û ü ū ů ű` / `Ù Ú Û Ü Ū Ů Ű` → `u` |
| y | `ý ÿ ŷ` / `Ý Ÿ Ŷ` → `y` |
| 可选（默认关） | `œ → oe`、`æ → ae`（`v_fold_oe_ae=true` 才生效；与 Python NFD 不一致） |

### 2.2 NFKC 兼容字符

| 组 | 映射 |
|---|---|
| 全角 ASCII | `U+FF01..U+FF5E` → `U+0021..U+007E`（循环 `chr(65281+i) → chr(33+i)`，含全角撇号 `＇`→`'`） |
| 全角空格 | `U+3000` → 普通空格 |
| 连字 | `ﬀ→ff`、`ﬁ→fi`、`ﬂ→fl`、`ﬃ→ffi`、`ﬄ→ffl`、`ﬅ→st`、`ﬆ→st` |

### 2.3 组合符与标点

- 组合符：剥离 `U+0300–036F`、`U+1AB0–1AFF`、`U+1DC0–1DFF`、`U+20D0–20FF`、`U+FE20–FE2F`；
  这样 `e\u0301`（预组合输入的分解形态）也折叠为 `e`。
- 撇号集合：`' ’ ‘ ʼ ʹ`。**`c'` → `空格`，其余撇号 → 删除（黏合）**，与 Python 逐字符算法一致。
- P/S → 单个空格：`! " # $ % & ( ) * + , - . / : ; < = > ? @ [ \ ] ^ _ \` { | } ~`、`« » “ ” „ … – — ― • · ° ± × ÷ € £ ¥ ¢ § ¶ © ® ™`、`U+00A0` / `U+202F`。
- **中文（Lo）保留**：`normalize_text("我在跑步")` 仍含中文，只是不会命中法语短语——与 Python 一致。

> **限制（必须写进发布检查单）**：以上只覆盖冻结语料 + golden 的字符集。新出现的重音字母、
> 非 ASCII 标点、其他 NFKC 兼容字符（如 `①`、`㎏`）需要补表；补表后必须重跑 golden 对拍。

---

## 3. SQL ①：`vn_normalize(text) → text`

```sql
CREATE OR REPLACE FUNCTION vn_normalize(p_text text)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE SET search_path=public AS $fn$
DECLARE
  -- 与 backend/speech_act.py::normalize_text 对齐；œ/æ 默认不折叠（见文档 §1）
  v_fold_oe_ae constant boolean := false;
  v_accent_from constant text[] := ARRAY[
    'à','á','â','ä','ã','å','ā','ą','À','Á','Â','Ä','Ã','Å','Ā','Ą',
    'ç','ć','č','ĉ','ċ','Ç','Ć','Č','Ĉ','Ċ',
    'è','é','ê','ë','ē','ę','ě','ĕ','ė','È','É','Ê','Ë','Ē','Ę','Ě','Ĕ','Ė',
    'ì','í','î','ï','ī','į','Ì','Í','Î','Ï','Ī','Į',
    'ñ','ń','ň','ņ','Ñ','Ń','Ň','Ņ',
    'ò','ó','ô','ö','õ','ō','ø','ơ','Ò','Ó','Ô','Ö','Õ','Ō','Ø','Ơ',
    'ù','ú','û','ü','ū','ů','ű','Ù','Ú','Û','Ü','Ū','Ů','Ű',
    'ý','ÿ','ŷ','Ý','Ÿ','Ŷ',
    'œ','Œ','æ','Æ'
  ];
  v_accent_to constant text[] := ARRAY[
    'a','a','a','a','a','a','a','a','a','a','a','a','a','a','a','a',
    'c','c','c','c','c','c','c','c','c','c',
    'e','e','e','e','e','e','e','e','e','e','e','e','e','e','e','e','e','e',
    'i','i','i','i','i','i','i','i','i','i','i','i',
    'n','n','n','n','n','n','n','n',
    'o','o','o','o','o','o','o','o','o','o','o','o','o','o','o','o',
    'u','u','u','u','u','u','u','u','u','u','u','u','u','u',
    'y','y','y','y','y','y',
    'oe','oe','ae','ae'
  ];
  -- 最后 4 项是可选 œ/æ：默认关，用替换为空等价的自身保持
  v_lig_from constant text[] := ARRAY['ﬀ','ﬁ','ﬂ','ﬃ','ﬄ','ﬅ','ﬆ'];
  v_lig_to   constant text[] := ARRAY['ff','fi','fl','ffi','ffl','st','st'];
  v_punct    constant text[] := ARRAY[
    '!','"','#','$','%','&','(',')','*','+',',','-','.','/',':',';','<','=','>','?','@',
    '[',E'\\',']','^','_','`','{','|','}','~',
    '«','»','“','”','„','…','–','—','―','•','·','°','±','×','÷','€','£','¥','¢',
    '§','¶','©','®','™',' ',' ','　'
  ];
  v_apos constant text := '''’‘ʼʹ';
  v_s text;
  v_out text := '';
  v_ch text;
  v_nxt text;
  v_len integer;
  v_i integer;
  v_j integer;
  v_mark_regex text;
BEGIN
  IF p_text IS NULL OR p_text = '' THEN RETURN ''; END IF;
  v_s := p_text;

  -- NFKC：全角 U+FF01..U+FF5E -> U+0021..U+007E
  FOR v_i IN 0..93 LOOP
    v_s := replace(v_s, chr(65281 + v_i), chr(33 + v_i));
  END LOOP;
  -- NFKC：连字
  FOR v_i IN 1..array_length(v_lig_from, 1) LOOP
    v_s := replace(v_s, v_lig_from[v_i], v_lig_to[v_i]);
  END LOOP;
  v_s := replace(v_s, '　', ' ');

  -- NFD 去组合符：直接查表折叠重音（含大写），再剥离分解形态的组合符
  FOR v_i IN 1..array_length(v_accent_from, 1) LOOP
    IF v_fold_oe_ae OR v_i <= array_length(v_accent_from, 1) - 4 THEN
      v_s := replace(v_s, v_accent_from[v_i], v_accent_to[v_i]);
    END IF;
  END LOOP;
  v_mark_regex := '[' || chr(768) || '-' || chr(879) ||
                  chr(6832) || '-' || chr(6911) ||
                  chr(7616) || '-' || chr(7647) ||
                  chr(8400) || '-' || chr(8447) ||
                  chr(65104) || '-' || chr(65135) || ']';
  v_s := regexp_replace(v_s, v_mark_regex, '', 'g');

  -- lower（此时重音已 ASCII 化，locale 影响面最小）
  v_s := lower(v_s);
  -- 再剥一次：lower('İ') 会产生 i + U+0307，Python 是 lower 后再 NFD 去 M
  v_s := regexp_replace(v_s, v_mark_regex, '', 'g');

  -- P/S -> 单个空格（撇号除外，交给下面的 c' 特例 / 黏合逻辑）
  FOR v_i IN 1..array_length(v_punct, 1) LOOP
    v_s := replace(v_s, v_punct[v_i], ' ');
  END LOOP;

  -- 逐字符：c' -> 'c '，孤立撇号 -> 删除
  v_len := char_length(v_s);
  v_i := 1;
  WHILE v_i <= v_len LOOP
    v_ch := substr(v_s, v_i, 1);
    IF strpos(v_apos, v_ch) > 0 THEN
      v_i := v_i + 1;                 -- 未被 c' 消费的撇号：黏合（删除）
      CONTINUE;
    END IF;
    IF v_ch = 'c' AND v_i < v_len THEN
      v_nxt := substr(v_s, v_i + 1, 1);
      IF strpos(v_apos, v_nxt) > 0 THEN
        v_out := v_out || 'c ';
        v_i := v_i + 2;
        CONTINUE;
      END IF;
    END IF;
    v_out := v_out || v_ch;
    v_i := v_i + 1;
  END LOOP;

  -- 空白折叠（Python " ".join(s.split()))
  RETURN btrim(regexp_replace(v_out, '[[:space:]]+', ' ', 'g'), ' ');
END $fn$;
```

> 说明：`v_punct` 里的反斜杠用 `E'\\'` 写成**单个**反斜杠字符（标准字符串 `'\\'` 会是两根反斜杠，
> 与 Python 单字符 P/S 映射不一致）。`v_mark_regex` 用 `chr()` 拼范围，避免源文件里出现不可见字符。

---

## 4. SQL ②：内部辅助函数

### 4.1 `vn_inject_slots` — `{{key}}` 注入（fail-closed 的前置）

```sql
CREATE OR REPLACE FUNCTION vn_inject_slots(p_value jsonb, p_slots jsonb)
RETURNS text LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE SET search_path=public AS $fn$
DECLARE
  v text;
  r record;
BEGIN
  IF jsonb_typeof(p_value) <> 'string' THEN RETURN NULL; END IF;
  v := p_value #>> '{}';
  -- Python 对 group(1).strip()：{{ due_word }} 与 {{due_word}} 等价
  v := regexp_replace(v, '\{\{\s*([^{}]+?)\s*\}\}', '{{\1}}', 'g');
  FOR r IN SELECT key, value FROM jsonb_each(coalesce(p_slots, '{}'::jsonb)) LOOP
    IF jsonb_typeof(r.value) = 'string' THEN
      v := replace(v, '{{' || r.key || '}}', r.value #>> '{}');
    END IF;
  END LOOP;
  -- 未注入/非字符串槽位 → 空串（调用方已先做 fail-closed）
  v := regexp_replace(v, '\{\{[^{}]*\}\}', '', 'g');
  RETURN v;
END $fn$;
```

### 4.2 `vn_pg_regex` — Python re → PostgreSQL ARE 转换（PG17 实测通过）

```sql
CREATE OR REPLACE FUNCTION vn_pg_regex(p_regex text) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE SET search_path=public AS $fn$
DECLARE
  v text := p_regex;
BEGIN
  -- \b 词边界：成对出现在首尾时精确转 \m（词首）/ \M（词尾）
  -- 实测：'je voudrais une baguette' ~ '\mje voudrais\M' -> true；
  --       'je voudraisune baguette' ~ '\mje voudrais\M' -> false
  IF left(v, 2) = '\b' THEN v := '\m' || substr(v, 3); END IF;
  IF right(v, 2) = '\b' THEN v := substr(v, 1, length(v) - 2) || '\M'; END IF;
  -- 出现在中间/孤立位置的 \b 兜底为 \y（同样表示词边界），\B -> \Y
  v := regexp_replace(v, '\\b', '\\y', 'g');
  v := regexp_replace(v, '\\B', '\\Y', 'g');
  -- class shorthand 显式化（PG ARE 虽原生支持，此处统一成文档映射表口径）
  v := regexp_replace(v, '\\d', '[0-9]', 'g');
  v := regexp_replace(v, '\\s', '[[:space:]]', 'g');
  v := regexp_replace(v, '\\w', '[[:alnum:]_]', 'g');
  RETURN v;
END $fn$;
```

> 标准字符串 `'\b'` 在 `standard_conforming_strings=on` 下就是反斜杠 + b 两个字符；
> `regexp_replace` 的模式 `'\\b'` 匹配字面量 `\b`。转换在 `vn_any_of_hits` 内**集中执行**，
> 因此 §9 生成的对拍 SQL 无需再改写 regex 文本。

### 4.3 `vn_any_of_hits` — phrases(strict+folded) / regex 命中原语

```sql
CREATE OR REPLACE FUNCTION vn_any_of_hits(
  p_any_of jsonb, p_norm text, p_folded text, p_slots jsonb
) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE SET search_path=public AS $fn$
DECLARE
  v_hits jsonb := '[]'::jsonb;
  v_candidates jsonb;
  v_resolved text;
  v_needle text;
  v_fold_needle text;
  v_pg_regex text;
  r record;
BEGIN
  IF jsonb_typeof(p_any_of) <> 'object' THEN RETURN v_hits; END IF;

  -- _as_list(phrases)：数组或单字符串
  v_candidates := CASE jsonb_typeof(p_any_of->'phrases')
    WHEN 'array' THEN p_any_of->'phrases'
    WHEN 'string' THEN jsonb_build_array(p_any_of->'phrases')
    ELSE '[]'::jsonb END;
  FOR r IN SELECT value FROM jsonb_array_elements(v_candidates) LOOP
    v_resolved := vn_inject_slots(r.value, p_slots);
    IF v_resolved IS NULL OR v_resolved = '' THEN CONTINUE; END IF;
    v_needle := vn_normalize(v_resolved);
    IF v_needle = '' THEN CONTINUE; END IF;
    v_fold_needle := replace(v_needle, ' ', '');
    IF strpos(p_norm, v_needle) > 0
       OR (v_fold_needle <> '' AND strpos(p_folded, v_fold_needle) > 0) THEN
      v_hits := v_hits || jsonb_build_array(r.value);  -- 证据返回原始 phrase
    END IF;
  END LOOP;

  -- _as_list(regex)：Python re.search -> PG ARE ~；统一经 vn_pg_regex 转换后才执行
  v_candidates := CASE jsonb_typeof(p_any_of->'regex')
    WHEN 'array' THEN p_any_of->'regex'
    WHEN 'string' THEN jsonb_build_array(p_any_of->'regex')
    ELSE '[]'::jsonb END;
  FOR r IN SELECT value FROM jsonb_array_elements(v_candidates) LOOP
    v_resolved := vn_inject_slots(r.value, p_slots);
    IF v_resolved IS NULL OR v_resolved = '' THEN CONTINUE; END IF;
    v_pg_regex := vn_pg_regex(v_resolved);
    BEGIN
      IF p_norm ~ v_pg_regex THEN
        v_hits := v_hits || jsonb_build_array(r.value);
      END IF;
    EXCEPTION WHEN invalid_regular_expression THEN
      CONTINUE;  -- 非法正则 fail-closed：永不命中（对齐 Python except re.error）
    END;
  END LOOP;
  RETURN v_hits;
END $fn$;
```

### 4.4 `vn_frozen_pattern` — 14 条冻结 pattern 目录

来源：`data/input/vn_events.json::events[].text_template.required_utterance` 与
`data/input/vn_affinity.json::consent_gate.required_patterns`。**客户端不可改**，是 `vn_step_atomic`
能安全开放给 `authenticated` 的前提。

```sql
CREATE OR REPLACE FUNCTION vn_frozen_pattern(p_pattern_id text) RETURNS jsonb
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT CASE p_pattern_id
    WHEN 'boulangerie_pain' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_request_form","any_of":{"phrases":["je voudrais","je veux","je vais prendre","je prends","donnez moi","sil vous plait"],"regex":["\\bje voudrais\\b","\\bje vais prendre\\b"]}},{"id":"g_bread_item","any_of":{"phrases":["baguette","pain","croissant","tradition","une baguette","du pain","{{item}}"],"regex":[]}}],"forbidden":{"phrases":["je n en veux pas","je ne veux rien","je renonce"]},"on_fail":"remediation","_p4_note":"P4 槽位注入标注：在 GDD R1.6 ①冻结 phrases 上追加 {{item}} 占位（取值仍来自本事件 slots.item 白名单），语义等价，不新增判定分支。"}'::jsonb
    WHEN 'premier_cafe' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_politeness","any_of":{"phrases":["je voudrais","sil vous plait","merci beaucoup"],"regex":["\\bje voudrais\\b"]}},{"id":"g_order_item","any_of":{"phrases":["cafe","the","croissant","chocolat","jus","un cafe","un the"],"regex":[]}}],"forbidden":{"phrases":["donne moi","je veux sans merci"]},"on_fail":"remediation","_p4_note":"勘误：删除带撇号的 \"s''il vous plait\"，与 strip_punct 归一化冲突且已有正确形式。"}'::jsonb
    WHEN 'ou_est_metro' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_ask","any_of":{"phrases":["excusez moi","ou est","ou se trouve","je cherche","pardon","connaissez vous","sauriez vous"],"regex":["\\bou est\\b","\\bje cherche\\b"]}},{"id":"g_place","any_of":{"phrases":["metro","gare","station","rue","arret","adresse","station de metro"],"regex":[]}}],"forbidden":{"phrases":["je sais ou c est","je ne cherche rien"]},"on_fail":"remediation"}'::jsonb
    WHEN 'doctor_headache' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_symptom","any_of":{"phrases":["jai mal","mal a la tete","jai de la fievre","je tousse","mal au ventre","je me sens mal","jai tres froid"],"regex":["\\bjai mal\\b","\\bmal a\\b"]}},{"id":"g_duration","any_of":{"phrases":["depuis","hier","depuis hier","depuis deux jours","ca fait deux jours","ce matin"],"regex":["\\bdepuis\\b"]}}],"forbidden":{"phrases":["je vais tres bien","je nai rien"]},"on_fail":"remediation"}'::jsonb
    WHEN 'bibliotheque' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_topic","any_of":{"phrases":["souvent","jaime bien","je prefere","le calme","examen de droit","et toi","jetudie ici"],"regex":["\\bjaime bien\\b","\\bje prefere\\b"]}},{"id":"g_due_word","any_of":{"phrases":["{{due_word}}"],"regex":[]}}],"forbidden":{"phrases":["je deteste etudier","je pars"]},"on_fail":"remediation","_p4_note":"{{due_word}} 为当日到期词卡注入槽位（R1.6 工程提示 1），未注入即 slot_injected=false 并 fail-closed。"}'::jsonb
    WHEN 'ines_tu_shift' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":1,"groups":[{"id":"g_tu_acknowledge","any_of":{"phrases":["on se tutoie","on se tutoye","tu me tutoyes","on peut se tutoyer","si on se tutoyait"],"regex":["\\bon se tutoie\\b"]}}],"forbidden":{"phrases":[]},"on_fail":"remediation"}'::jsonb
    WHEN 'nuit_deadline' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_offer_help","any_of":{"phrases":["bien sur","je peux","tu peux","je vais taider","montre moi","laisse moi faire","je suis la"],"regex":["\\bbien sur\\b","\\bje peux\\b"]}},{"id":"g_encourage","any_of":{"phrases":["tes la meilleure","tu es la meilleure","je crois en toi","tu vas y arriver","courage","ne tinquiete pas","je te soutiens"],"regex":["\\btu vas y arriver\\b"]}}],"forbidden":{"phrases":["je nai pas le temps","laisse tomber","je ne peux pas taider"]},"on_fail":"remediation","_p4_note":"勘误：\"je teas\" 笔误且语义过界，改为 \"je te soutiens\"。"}'::jsonb
    WHEN 'marche_aux_puces' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_haggle","any_of":{"phrases":["trop cher","je te donne","je ten donne","moins cher","cest daccord","daccord","je propose","marche"],"regex":["\\btrop cher\\b","\\bje te donne\\b"]}},{"id":"g_price","any_of":{"phrases":["cinq euros","dix euros","vingt euros","deux euros","trois euros","cinq","dix"],"regex":["\\b\\d{1,3}\\s*euros?\\b","\\b(cinq|dix|vingt|trente)\\b"]}}],"forbidden":{"phrases":["je laisse","je renonce","je paye le prix"]},"on_fail":"remediation"}'::jsonb
    WHEN 'titre_de_sejour' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_admin_intent","any_of":{"phrases":["renouveler","titre de sejour","jai apporte","voici","jai besoin de","je voudrais","je dois"],"regex":["\\brenouveler\\b","\\btitre de sejour\\b"]}},{"id":"g_documents","any_of":{"phrases":["passeport","attestation","documents","justificatif","photo","visa","papiers"],"regex":["\\bpasseport\\b","\\battestation\\b"]}}],"forbidden":{"phrases":["je nai rien"]},"on_fail":"remediation","branch_on_match":[{"flag":"missing_doc","match":{"phrases":["jai oublie mes papiers a la maison"],"regex":[]},"route":"supplement_doc","note":"不扣好感、不锁线、不判失败；补齐材料后复用本模板重判"}],"_p4_note":"⑧ 裁定：忘带材料从 forbidden 移入 branch_on_match→missing_doc 补件支线；fail-closed 时 forbidden 一票否决优先于 branch，同句双命中不置 missing_doc。须升 affinity_config_version 否则补件支线被双版本校验拒。"}'::jsonb
    WHEN 'premier_kilometre' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_ack","any_of":{"phrases":["daccord","on y va","jarrive","allez","viens","je te suis","allons y","avec plaisir"],"regex":[]}},{"id":"g_sport","any_of":{"phrases":["courir","cours","course","rythme","kilometre","un tour","terrain","match","sport","jogging"],"regex":[]}}],"forbidden":{"phrases":["je suis malade","j ai mal"]},"on_fail":"remediation"}'::jsonb
    WHEN 'mot_sur_papier' THEN '{"channel":"text","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_due_card","any_of":{"phrases":["silence"],"regex":[]}},{"id":"g_describe","any_of":{"phrases":["doux","douce","calme","gentil","gentille","joli","jolie","beau","belle","tranquille","serein","sereine","agreable"],"regex":["\\b(est|sonne|semble)\\s+\\w+"]}}],"forbidden":[],"on_fail":"remediation","_p4_note":"⑩ Manon 主场为文字通道：pattern.channel=text（键盘/便签），不走 ASR。"}'::jsonb
    WHEN 'elle_ne_regarde_pas' THEN '{"channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":1,"groups":[{"id":"g_sincere","any_of":{"phrases":["je ne plaisante pas","je ne rigole pas","je suis serieuse","je parle serieusement","c est serieux","sincerement","je suis sincere"],"regex":[]}}],"forbidden":{"phrases":["haha","mdr","lol","je rigole","c etait une blague"]},"on_fail":"defer_flag_no_penalty","_p4_note":"⑪ 反语降级保护：命中 forbidden 只延后 margot_sincere，不扣好感、不锁线；on_fail 两值枚举不新增。"}'::jsonb
    WHEN 'consent_L2_L3' THEN '{"id":"consent_L2_L3","speech_act":"consent_request","channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_intent","any_of":{"phrases":["je voudrais","je veux","jaimerais","jai envie de","tu me plais","ca me plairait","je voudrais te voir","je veux te voir"],"regex":["\\bje voudrais\\b","\\bjaimerais\\b","\\bjai envie de\\b","\\btu me plais\\b"]}},{"id":"g_request","any_of":{"phrases":["ca te va","tu veux bien","ca te dirait","ca te convient","tu es daccord","on est daccord","quen penses tu","dis moi ce que tu en penses","si tu veux bien","est ce que je peux","est ce que ca te va"],"regex":["\\bca te (va|dirait|convient)\\b","\\btu veux bien\\b","\\bquen penses tu\\b","\\best ce que je peux\\b"]}}],"forbidden":{"phrases":["embrasse moi","viens ici maintenant","reponds moi maintenant","obeis","tu dois me","tu dois accepter","je decide pour toi","tu n as pas le choix","je passe","skip"]},"on_fail":"remediation","_p4_note":"逐字实现 GDD R1.6b 冻结 phrases/regex，不补 vous 形式。B.2 golden 边界项 ''Ça vous va ?'' 属设计层开放项（contract_gap），QA 标 gap 不进门控，本轮 fail-closed 保持原样。"}'::jsonb
    WHEN 'consent_L3_L4' THEN '{"id":"consent_L3_L4","speech_act":"consent_request","channel":"speech","normalize":"nfkc_lower_ascii_fold_strip_punct","mode":"all_groups","min_hits":2,"groups":[{"id":"g_intent","any_of":{"phrases":["je veux etre avec toi","je taime","jai envie de vivre ca avec toi","tu me manques","je voudrais etre ta copine","je suis amoureuse de toi"],"regex":["\\bje veux etre avec toi\\b","\\bje taime\\b","\\bje suis amoureuse de toi\\b"]}},{"id":"g_request","any_of":{"phrases":["tu veux bien","ca te va","est ce que tu veux la meme chose","tu veux la meme chose","quen penses tu","tu es daccord","si tu veux bien","dis moi oui ou non","est ce que tu veux aussi"],"regex":["\\btu veux (bien|la meme chose|aussi)\\b","\\best ce que tu veux\\b","\\bquen penses tu\\b"]}}],"forbidden":{"phrases":["embrasse moi","viens ici maintenant","tu dois dire oui","tu n as pas le choix","je decide pour toi","je passe"]},"on_fail":"remediation"}'::jsonb
    ELSE NULL::jsonb
  END;
$fn$;
```

### 4.5 `vn_frozen_slots` — 槽位白名单首值（对齐 `_slots_for`）

```sql
CREATE OR REPLACE FUNCTION vn_frozen_slots(p_pattern_id text) RETURNS jsonb
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT CASE p_pattern_id
    WHEN 'boulangerie_pain'   THEN '{"character":"anais","item":"baguette","time":"matin"}'::jsonb
    WHEN 'premier_cafe'       THEN '{"character":"chloe","item":"cafe","time":"matin"}'::jsonb
    WHEN 'ou_est_metro'       THEN '{"character":"npc_vendeur","item":"metro","time":"matin"}'::jsonb
    WHEN 'doctor_headache'    THEN '{"character":"npc_medecin","item":"medicament","time":"matin"}'::jsonb
    WHEN 'bibliotheque'       THEN '{"character":"ines","item":"droit","time":"midi"}'::jsonb
    WHEN 'ines_tu_shift'      THEN '{"character":"ines","item":"livre","time":"midi"}'::jsonb
    WHEN 'nuit_deadline'      THEN '{"character":"anais","item":"plan","time":"soir"}'::jsonb
    WHEN 'marche_aux_puces'   THEN '{"character":"yuna","item":"vintage","time":"midi"}'::jsonb
    WHEN 'titre_de_sejour'    THEN '{"character":"npc_guichet","item":"passeport","time":"matin"}'::jsonb
    WHEN 'premier_kilometre'  THEN '{"character":"lea","item":"terrain","time":"matin"}'::jsonb
    WHEN 'mot_sur_papier'     THEN '{"character":"manon","item":"papier","time":"midi"}'::jsonb
    WHEN 'elle_ne_regarde_pas' THEN '{"character":"margot","item":"cafe","time":"soir"}'::jsonb
    ELSE '{}'::jsonb
  END;
$fn$;
```

---

### 4.6 `vn_frozen_event_meta` — 12 事件 effects / conditions / character 冻结目录

```sql
CREATE OR REPLACE FUNCTION vn_frozen_event_meta(p_event_id text) RETURNS jsonb
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT CASE p_event_id
    WHEN 'boulangerie_pain' THEN '{"id":"boulangerie_pain","weight":10,"character":"anais","effects":{"state_delta":{"relation":2,"money":-2,"satiety":1},"affinity_delta":{"anais":2},"xp":12,"achievement":"pain_chaud","flags_set":["bought_bread"]},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{"anais":1},"state":{"money":[0,50]},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":3,"requires_events":[]}}'::jsonb
    WHEN 'premier_cafe' THEN '{"id":"premier_cafe","weight":9,"character":"chloe","effects":{"state_delta":{"happiness":1,"social":1},"affinity_delta":{"chloe":1},"xp":null,"achievement":"premier_cafe","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A1","cefr_max":"A2","level_min":{},"state":{},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":5,"requires_events":[]}}'::jsonb
    WHEN 'ou_est_metro' THEN '{"id":"ou_est_metro","weight":8,"character":"npc_vendeur","effects":{"state_delta":{"happiness":1,"knowledge":1},"affinity_delta":{},"xp":null,"achievement":"sait_direction","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A1","cefr_max":"A2","level_min":{},"state":{},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":4,"requires_events":[]}}'::jsonb
    WHEN 'doctor_headache' THEN '{"id":"doctor_headache","weight":8,"character":"npc_medecin","effects":{"state_delta":{"health":3,"happiness":1,"money":-8},"affinity_delta":{"anais":2},"xp":null,"achievement":"bien_soigner","flags_set":[],"_note":"affinity_delta.anais 适用「Anaïs 陪去」实例。"},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{},"state":{"health":[0,5]},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":7,"requires_events":[]}}'::jsonb
    WHEN 'bibliotheque' THEN '{"id":"bibliotheque","weight":9,"character":"ines","effects":{"state_delta":{"knowledge":2,"relation":1},"affinity_delta":{"ines":2},"xp":null,"achievement":"habituee_bibliotheque","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{"ines":1},"state":{"due_cards_min":3},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":3,"requires_events":[]}}'::jsonb
    WHEN 'ines_tu_shift' THEN '{"id":"ines_tu_shift","weight":6,"character":"ines","effects":{"state_delta":{"relation":1},"affinity_delta":{},"xp":null,"achievement":"on_se_tutoie","flags_set":["ines_tu_shift"]},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{"ines":2},"state":{},"flags_any":[],"flags_none":["ines_tu_shift"],"season":[],"cooldown_days":0,"requires_events":["bibliotheque"]}}'::jsonb
    WHEN 'nuit_deadline' THEN '{"id":"nuit_deadline","weight":9,"character":"anais","effects":{"state_delta":{"relation":3,"happiness":1,"health":-1},"affinity_delta":{"anais":3},"xp":null,"achievement":"ensemble_nuit","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{"anais":2},"state":{"stress":[4,10]},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":5,"requires_events":["boulangerie_pain"]}}'::jsonb
    WHEN 'marche_aux_puces' THEN '{"id":"marche_aux_puces","weight":8,"character":"yuna","effects":{"state_delta":{"money":5,"happiness":1},"affinity_delta":{"yuna":2},"xp":null,"achievement":"bonne_affaire","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{"yuna":1},"state":{"money":[0,20]},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":6,"requires_events":[]}}'::jsonb
    WHEN 'titre_de_sejour' THEN '{"id":"titre_de_sejour","weight":7,"character":"npc_guichet","effects":{"state_delta":{"knowledge":3},"affinity_delta":{},"xp":null,"achievement":"rester","flags_set":[]},"conditions":{"day_range":[7,365],"cefr_min":"B1","cefr_max":"B2","level_min":{},"state":{},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":30,"requires_events":[]}}'::jsonb
    WHEN 'premier_kilometre' THEN '{"id":"premier_kilometre","weight":8,"character":"lea","effects":{"state_delta":{"health":2,"happiness":1},"affinity_delta":{"lea":1},"xp":null,"achievement":"premier_km","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A1","cefr_max":"A2","level_min":{"lea":0},"state":{"health":[3,10]},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":4,"requires_events":[]}}'::jsonb
    WHEN 'mot_sur_papier' THEN '{"id":"mot_sur_papier","weight":8,"character":"manon","effects":{"state_delta":{"knowledge":1,"relation":1},"affinity_delta":{"manon":2},"xp":null,"achievement":"mot_sur_papier","flags_set":[]},"conditions":{"day_range":[1,365],"cefr_min":"A2","cefr_max":"B1","level_min":{"manon":1},"state":{"due_cards_min":1},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":4,"requires_events":[]}}'::jsonb
    WHEN 'elle_ne_regarde_pas' THEN '{"id":"elle_ne_regarde_pas","weight":8,"character":"margot","effects":{"state_delta":{"happiness":1,"relation":1},"affinity_delta":{"margot":1},"xp":null,"achievement":"elle_ne_regarde_pas","flags_set":["margot_sincere"]},"conditions":{"day_range":[1,365],"cefr_min":"B1","cefr_max":"B2","level_min":{"margot":2},"state":{},"flags_any":[],"flags_none":[],"season":[],"cooldown_days":5,"requires_events":[]}}'::jsonb
    ELSE NULL::jsonb
  END;
$fn$;
```

### 4.7 `vn_frozen_cfg` — 关系 / 同意 / 全局 forbidden 冻结配置

```sql
CREATE OR REPLACE FUNCTION vn_frozen_cfg() RETURNS jsonb
LANGUAGE sql IMMUTABLE SET search_path=public AS $fn$
SELECT '{"thresholds":{"L1":2,"L2":5,"L3":9,"L4":14},"cefr_gate":{"L1":"A1","L2":"A2","L3":"B1","L4":"B1"},"romanceable":["chloe","anais","ines","yuna","lea","manon","margot"],"flag_whitelist":["bought_bread","missing_doc","margot_sincere","yuna_sincere","ines_tu_shift"],"boundary":{"affinity_delta":-3,"lock_days":7},"characters":{"chloe":{"advance_mult":1.4,"advance_mult_inner":null,"phase_gate":null},"anais":{"advance_mult":1.1,"advance_mult_inner":null,"phase_gate":null},"ines":{"advance_mult":0.6,"advance_mult_inner":null,"phase_gate":null},"yuna":{"advance_mult":1.2,"advance_mult_inner":0.5,"phase_gate":{"kind":"flag_set","at":"L2toL3","flag":"yuna_sincere"}},"lea":{"advance_mult":1.3,"advance_mult_inner":null,"phase_gate":null},"manon":{"advance_mult":0.5,"advance_mult_inner":null,"phase_gate":null},"margot":{"advance_mult":1.5,"advance_mult_inner":0.4,"phase_gate":{"kind":"flag_set","at":"L2toL3","flag":"margot_sincere"}}},"privacy":{"ines":"private"},"pool":[{"text_id":"consent_l2l3_oral_01","text":"Oui, ça me va.","channel":"speech","register":"tu"},{"text_id":"consent_l2l3_oral_02","text":"Oui, je veux bien.","channel":"speech","register":"tu"},{"text_id":"consent_l2l3_oral_03","text":"D''accord.","channel":"speech","register":"tu"},{"text_id":"consent_l2l3_oral_04","text":"Pourquoi pas ?","channel":"speech","register":"tu"},{"text_id":"consent_l2l3_ines_01","text":"Oui. Ça me suffit.","channel":"speech","register":"vous"},{"text_id":"consent_l2l3_ines_02","text":"Oui, très bien.","channel":"speech","register":"vous"},{"text_id":"consent_l2l3_manon_01","text":"…Oui.","channel":"text","register":"tu"},{"text_id":"consent_l2l3_manon_02","text":"Oui. Je te l''écris.","channel":"text","register":"tu"},{"text_id":"consent_l3l4_oral_01","text":"Oui. Moi aussi.","channel":"speech","register":"tu"},{"text_id":"consent_l3l4_oral_02","text":"Oui, je veux la même chose.","channel":"speech","register":"tu"},{"text_id":"consent_l3l4_oral_03","text":"Allez, j''ai dit oui, arrête de demander.","channel":"speech","register":"tu"},{"text_id":"consent_l3l4_ines_01","text":"Oui. Tu comptes pour moi, et ça me suffit.","channel":"speech","register":"tu"},{"text_id":"consent_l3l4_manon_01","text":"Oui. Je te l''écris.","channel":"text","register":"tu"},{"text_id":"consent_l3l4_manon_02","text":"Voilà. Oui.","channel":"text","register":"tu"},{"text_id":"consent_l3l4_margot_01","text":"Oui. Je ne plaisante pas.","channel":"speech","register":"tu"}],"global_forbidden":["c etait une blague","donne moi","embrasse moi","haha","j ai mal","je decide pour toi","je deteste etudier","je laisse","je n en veux pas","je nai pas le temps","je nai rien","je ne cherche rien","je ne peux pas taider","je ne veux rien","je pars","je passe","je paye le prix","je renonce","je rigole","je sais ou c est","je suis malade","je vais tres bien","je veux sans merci","laisse tomber","lol","mdr","obeis","reponds moi maintenant","skip","tu dois accepter","tu dois dire oui","tu dois me","tu n as pas le choix","viens ici maintenant"]}'::jsonb;
$fn$;
```

### 4.8 `vn_draw` — mulberry32 确定性抽签（对齐 `vn_engine.draw`）

```sql
CREATE OR REPLACE FUNCTION vn_draw(p_prng numeric)
RETURNS numeric[] LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE SET search_path=public AS $fn$
DECLARE
  m constant numeric := 4294967296;
  v bigint := mod(coalesce(p_prng,0), m)::bigint;
  t bigint;
  t1 bigint;
  t2 bigint;
  inner_v numeric;
BEGIN
  v := ((v::numeric + 1831565813) % m)::bigint;
  t := v;
  t1 := (t # (t >> 15))::bigint;
  t := ((t1::numeric * (t | 1)::numeric) % m)::bigint;
  inner_v := ((t # (t >> 7))::numeric * (t | 61)::numeric) % m;
  t2 := ((t::numeric + inner_v) % m)::bigint;
  t := t # t2;
  RETURN ARRAY[((t # (t >> 14))::numeric / m), v::numeric];
END $fn$;
```

### 4.9 `vn_level_for_points` / 4.10 `vn_state_project`

```sql
CREATE OR REPLACE FUNCTION vn_level_for_points(p_points integer) RETURNS integer
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT count(*)::integer FROM jsonb_each_text(vn_frozen_cfg()->'thresholds') AS t(key,value)
   WHERE t.key LIKE 'L%' AND p_points >= t.value::integer;
$fn$;

CREATE OR REPLACE FUNCTION vn_state_project(p_state jsonb) RETURNS jsonb
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT jsonb_build_object(
    'level', coalesce(p_state->'level','{}'::jsonb),
    'affinity', coalesce(p_state->'affinity','{}'::jsonb),
    'tick', coalesce((p_state->>'tick')::integer,0),
    'prng_state', coalesce((p_state->>'prng')::bigint,(p_state->>'prng_state')::bigint,0),
    'flags', coalesce(p_state->'flags','[]'::jsonb),
    'content_version', coalesce(p_state->>'content_version',''),
    'affinity_config_version', coalesce(p_state->>'affinity_config_version',''),
    'scene_event_id', p_state->'scene_event_id',
    'choices', coalesce(p_state->'choices','[]'::jsonb),
    'world', coalesce(p_state->'world','{}'::jsonb),
    'fired', coalesce(p_state->'fired','[]'::jsonb),
    'locks', coalesce(p_state->'locks','{}'::jsonb),
    'step_no', coalesce((p_state->>'step_no')::integer,0));
$fn$;
```

### 4.11 `vn_pick_event` — 选幕（对齐 `_eligible` + `weighted_sample`）

```sql
CREATE OR REPLACE FUNCTION vn_pick_event(p_state jsonb) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE SET search_path=public AS $fn$
DECLARE
  v_order constant text[] := ARRAY['A1','A2','B1','B2','C1','C2'];
  v_cefr text := coalesce(p_state#>>'{world,cefr}','A1');
  v_cefr_idx integer := coalesce(array_position(v_order, v_cefr), 1);
  v_tick integer := coalesce((p_state->>'tick')::integer,0) + 1;
  v_fired jsonb := coalesce(p_state->'fired','[]'::jsonb);
  v_flags jsonb := coalesce(p_state->'flags','[]'::jsonb);
  v_levels jsonb := coalesce(p_state->'level','{}'::jsonb);
  v_pool jsonb[] := ARRAY[]::jsonb[];
  v_ok boolean;
  v_total numeric := 0;
  v_acc numeric := 0;
  v_draw numeric[];
  v_chosen jsonb := NULL;
  r record;
  c record;
  i integer;
BEGIN
  FOR r IN
    SELECT e.id AS id, vn_frozen_event_meta(e.id) AS meta
      FROM unnest(ARRAY['boulangerie_pain','premier_cafe','ou_est_metro','doctor_headache',
                        'bibliotheque','ines_tu_shift','nuit_deadline','marche_aux_puces',
                        'titre_de_sejour','premier_kilometre','mot_sur_papier',
                        'elle_ne_regarde_pas']) AS e(id)
  LOOP
    CONTINUE WHEN r.meta IS NULL OR v_fired ? r.id;
    IF jsonb_typeof(r.meta->'conditions'->'day_range') = 'array'
       AND jsonb_array_length(r.meta->'conditions'->'day_range') = 2 THEN
      CONTINUE WHEN v_tick < (r.meta->'conditions'->'day_range'->>0)::integer
                 OR v_tick > (r.meta->'conditions'->'day_range'->>1)::integer;
    END IF;
    CONTINUE WHEN r.meta->'conditions'->>'cefr_min' IS NOT NULL
               AND coalesce(array_position(v_order, r.meta->'conditions'->>'cefr_min'), 1) > v_cefr_idx;
    v_ok := true;
    FOR c IN SELECT key, value FROM jsonb_each_text(coalesce(r.meta->'conditions'->'level_min','{}'::jsonb)) LOOP
      IF coalesce((v_levels->>c.key)::integer,0) < c.value::integer THEN v_ok := false; EXIT; END IF;
    END LOOP;
    CONTINUE WHEN NOT v_ok;
    CONTINUE WHEN EXISTS (
      SELECT 1 FROM jsonb_array_elements_text(coalesce(r.meta->'conditions'->'flags_none','[]'::jsonb)) AS f(value)
       WHERE v_flags ? f.value);
    CONTINUE WHEN EXISTS (
      SELECT 1 FROM jsonb_array_elements_text(coalesce(r.meta->'conditions'->'requires_events','[]'::jsonb)) AS q(value)
       WHERE NOT (v_fired ? q.value));
    v_pool := array_append(v_pool, r.meta);
  END LOOP;

  IF array_length(v_pool,1) IS NULL THEN
    RETURN jsonb_build_object('id', NULL, 'prng', coalesce((p_state->>'prng')::bigint,0),
                              'choices', '[]'::jsonb);
  END IF;
  FOR i IN 1..array_length(v_pool,1) LOOP
    v_total := v_total + greatest(coalesce((v_pool[i]->>'weight')::numeric,1),0);
  END LOOP;
  IF v_total <= 0 THEN
    v_chosen := v_pool[1];
    v_draw := ARRAY[0, coalesce((p_state->>'prng')::numeric,0)];
  ELSE
    v_draw := vn_draw(coalesce((p_state->>'prng')::numeric,0));
    FOR i IN 1..array_length(v_pool,1) LOOP
      v_acc := v_acc + greatest(coalesce((v_pool[i]->>'weight')::numeric,1),0) / v_total;
      IF v_draw[1] < v_acc THEN v_chosen := v_pool[i]; EXIT; END IF;
    END LOOP;
    IF v_chosen IS NULL THEN v_chosen := v_pool[array_length(v_pool,1)]; END IF;
  END IF;
  RETURN jsonb_build_object('id', v_chosen->>'id', 'prng', v_draw[2]::bigint,
                            'choices', jsonb_build_array((v_chosen->>'id') || ':continue'));
END $fn$;
```

### 4.12 `vn_settlement` — 纯结算（失败码 + 成功全字段，零 I/O）

输入是**已判定**的权威事实，输出 `{"response":<出参>, "state":<新存档全量>}`；不写任何表，供 `vn_step_atomic` 调用与 §9 对拍直接 SELECT。

```sql
CREATE OR REPLACE FUNCTION vn_settlement(
  p_event_id text, p_old_state jsonb, p_results jsonb, p_turn_ids jsonb,
  p_turn_count integer, p_agree_text_id text, p_agree_uttered boolean,
  p_versions jsonb, p_now text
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
```

---

## 5. SQL ③：`vn_speech_act_match(text,jsonb,jsonb) → jsonb`

严格返回 10 键：`passed / on_fail / hit_groups / misses / forbidden_hits / branch_hits /
flags_set / normalized_text / slot_injected / reason`。

```sql
CREATE OR REPLACE FUNCTION vn_speech_act_match(
  p_user_text text, p_pattern jsonb, p_slots jsonb
) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE SET search_path=public AS $fn$
DECLARE
  v_pat jsonb := coalesce(p_pattern, '{}'::jsonb);
  v_slots jsonb := coalesce(p_slots, '{}'::jsonb);
  v_norm text := vn_normalize(p_user_text);
  v_folded text;
  v_on_fail text;
  v_groups jsonb;
  v_group_count integer := 0;
  v_hit_groups jsonb := '[]'::jsonb;
  v_misses jsonb := '[]'::jsonb;
  v_forbidden_hits jsonb := '[]'::jsonb;
  v_flags jsonb := '[]'::jsonb;
  v_branch_hits jsonb;
  v_mode text;
  v_min_hits integer;
  v_groups_ok boolean := false;
  v_hits_ok boolean := false;
  v_passed boolean := false;
  v_reason text := 'misses';
  v_missing boolean := false;
  v_flag text;
  r record;
BEGIN
  IF jsonb_typeof(v_pat) <> 'object' THEN v_pat := '{}'::jsonb; END IF;
  IF jsonb_typeof(v_slots) <> 'object' THEN v_slots := '{}'::jsonb; END IF;
  v_folded := replace(v_norm, ' ', '');

  v_on_fail := v_pat->>'on_fail';
  IF v_on_fail IS NULL OR v_on_fail NOT IN ('remediation','defer_flag_no_penalty') THEN
    v_on_fail := 'remediation';
  END IF;
  v_groups := CASE WHEN jsonb_typeof(v_pat->'groups') = 'array'
                   THEN v_pat->'groups' ELSE '[]'::jsonb END;

  -- ① 槽位 fail-closed（最高优先级，先于 forbidden / branch）
  FOR r IN SELECT DISTINCT btrim(m.val[1]) AS k
           FROM regexp_matches(v_pat::text, '\{\{([^{}]+)\}\}', 'g') AS m(val) LOOP
    IF NOT (v_slots ? r.k)
       OR jsonb_typeof(v_slots->r.k) <> 'string'
       OR (v_slots->>r.k) ~ '^[[:space:]]*$' THEN
      v_missing := true;
    END IF;
  END LOOP;
  IF strpos(v_norm, '{{') > 0 OR strpos(v_norm, '}}') > 0 THEN v_missing := true; END IF;
  IF v_missing THEN
    SELECT coalesce(jsonb_agg(g.value->'id'), '[]'::jsonb) INTO v_misses
      FROM jsonb_array_elements(v_groups) AS g(value)
     WHERE jsonb_typeof(g.value) = 'object';
    RETURN jsonb_build_object(
      'passed', false, 'on_fail', v_on_fail,
      'hit_groups', '[]'::jsonb, 'misses', v_misses,
      'forbidden_hits', '[]'::jsonb, 'branch_hits', '[]'::jsonb,
      'flags_set', '[]'::jsonb, 'normalized_text', v_norm,
      'slot_injected', false, 'reason', 'slot_missing');
  END IF;

  -- ② group any_of：phrases(strict+folded) 或 regex 任一命中即该组通过
  FOR r IN SELECT g.value AS grp
           FROM jsonb_array_elements(v_groups) WITH ORDINALITY AS g(value, ord)
           ORDER BY g.ord LOOP
    IF jsonb_typeof(r.grp) <> 'object' THEN CONTINUE; END IF;
    v_group_count := v_group_count + 1;
    IF jsonb_array_length(vn_any_of_hits(r.grp->'any_of', v_norm, v_folded, v_slots)) > 0 THEN
      v_hit_groups := v_hit_groups || jsonb_build_array(r.grp->'id');
    ELSE
      v_misses := v_misses || jsonb_build_array(r.grp->'id');
    END IF;
  END LOOP;

  -- ③ mode / min_hits（Python int(pat.get('min_hits') or 1)：0 -> 1）
  v_mode := coalesce(v_pat->>'mode', 'all_groups');
  v_min_hits := CASE WHEN v_pat->'min_hits' = '0'::jsonb THEN 1
                     ELSE coalesce((v_pat->>'min_hits')::integer, 1) END;
  IF v_mode = 'all_groups' THEN
    v_groups_ok := v_group_count > 0 AND jsonb_array_length(v_misses) = 0;
  ELSIF v_mode = 'any_groups' THEN
    v_groups_ok := jsonb_array_length(v_hit_groups) > 0;
  ELSE
    v_groups_ok := false;  -- 未知 mode fail-closed
  END IF;
  v_hits_ok := jsonb_array_length(v_hit_groups) >= v_min_hits;
  v_passed := v_groups_ok AND v_hits_ok;

  -- ④ forbidden 一票否决（证据先算，但否决在 branch 之后返回）
  v_forbidden_hits := vn_any_of_hits(v_pat->'forbidden', v_norm, v_folded, v_slots);

  -- ⑤ branch_on_match：仅 forbidden 未命中时置位；flags_set 保配置顺序，branch_hits 排序
  IF jsonb_array_length(v_forbidden_hits) = 0 THEN
    FOR r IN SELECT b.value AS br
             FROM jsonb_array_elements(
                    CASE WHEN jsonb_typeof(v_pat->'branch_on_match') = 'array'
                         THEN v_pat->'branch_on_match' ELSE '[]'::jsonb END)
                  WITH ORDINALITY AS b(value, ord)
             ORDER BY b.ord LOOP
      IF jsonb_typeof(r.br) <> 'object' THEN CONTINUE; END IF;
      IF jsonb_array_length(vn_any_of_hits(r.br->'match', v_norm, v_folded, v_slots)) > 0 THEN
        v_flag := r.br->>'flag';
        IF v_flag IS NOT NULL AND v_flag <> '' AND NOT (v_flags ? v_flag) THEN
          v_flags := v_flags || jsonb_build_array(v_flag);
        END IF;
      END IF;
    END LOOP;
  END IF;
  SELECT coalesce(jsonb_agg(x.value ORDER BY x.value), '[]'::jsonb) INTO v_branch_hits
    FROM jsonb_array_elements_text(v_flags) AS x(value);

  -- ⑥ forbidden 命中 → reason=forbidden，branch 已保持空
  IF jsonb_array_length(v_forbidden_hits) > 0 THEN
    RETURN jsonb_build_object(
      'passed', false, 'on_fail', v_on_fail,
      'hit_groups', v_hit_groups, 'misses', v_misses,
      'forbidden_hits', v_forbidden_hits, 'branch_hits', v_branch_hits,
      'flags_set', v_flags, 'normalized_text', v_norm,
      'slot_injected', true, 'reason', 'forbidden');
  END IF;

  v_reason := CASE WHEN v_passed THEN 'ok'
                   WHEN v_groups_ok THEN 'min_hits'
                   ELSE 'misses' END;
  RETURN jsonb_build_object(
    'passed', v_passed, 'on_fail', v_on_fail,
    'hit_groups', v_hit_groups, 'misses', v_misses,
    'forbidden_hits', v_forbidden_hits, 'branch_hits', v_branch_hits,
    'flags_set', v_flags, 'normalized_text', v_norm,
    'slot_injected', true, 'reason', v_reason);
END $fn$;
```

> **注意**：`hit_groups` / `misses` / `flags_set` 的顺序依赖 `WITH ORDINALITY AS g(value, ord)` 的
> `ORDER BY ord`，与主理人对拍四元组中的组顺序要求一致；不要改成无序集合。

---

## 6. SQL ④：改造版 `vn_step_atomic`（11 参签名不变）

### 改造点（相对 TASK-0115 版本）

1. **owner 信任面（平台约定 + QA 硬红线）**：`auth.uid()` 为空 → 41008；
   `v_owner := auth.uid()::text` 是**唯一** owner 真相，所有读写一律用 `v_owner`。
   `p_owner_id` 标为 **deprecated 占位**：P3 按平台约定不传用户 id（传 `NULL` 或 `''`），
   函数完全不依赖它决定归属；但为满足 QA 4.6「伪造 p_owner_id ≠ auth.uid() 必须 41008」，
   若调用方传入**非空**且不等于 `auth.uid()` 的声称值，仍返回 41008。
   即：空占位＝忽略；非空＝只校验、不采信。
2. **权威文本**：从 `dialogue_turns` 按 `id + owner_id + role='user'` 读 `fr`，客户端提交的
   `evidence.text` 不参与判定（本函数签名中没有该字段，天然不信）。
3. **权威 pattern / slot**：`vn_frozen_pattern` + `vn_frozen_slots`，due_word 取到期词卡。
4. **判定闸门**：逐轮调用 `vn_speech_act_match`，收集全部结果与权威文本。
5. **结算下沉**：`vn_settlement(...)` 以 `v_run.state_json`（存档旧态）+ 冻结配置 + 判定结果
   重算失败码与成功全字段（level / affinity / flags / consent / branch / achievements / xp）。
   **`p_state_json` / `p_response_json` 的结算内容一律不读、不写、不返回**；仅从
   `p_response_json->evidence->agree_text_id` 取同意句**引用**，且必须经池内前缀 + DB 文本校验。
6. **原子落库**：仅 `code=0` 时 `INSERT vn_trace` + `UPDATE vn_runs SET state_json = v_settle->'state'`；
   失败直接返回 `v_settle->'response'`，零 trace、零 run 更新。

```sql
CREATE OR REPLACE FUNCTION vn_step_atomic(
  p_run_id uuid, p_owner_id text /* deprecated 占位：NULL/'' 忽略，非空须等于 auth.uid() */,
  p_idempotency_key text, p_step_no integer,
  p_content_version text, p_affinity_config_version text,
  p_event_id text, p_state_json jsonb /* deprecated 占位，函数体不读 */,
  p_response_json jsonb /* 仅读 evidence.agree_text_id / client_version 作审计引用 */,
  p_dialogue_turn_ids jsonb, p_choice_id text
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
                            v_versions, v_now);
  v_response := v_settle->'response';
  IF coalesce((v_response->>'code')::integer, 0) <> 0 THEN
    RETURN v_response;  -- 41004/41005/41006：零 trace、零 run 更新
  END IF;

  -- ⑪ 原子占位 + 落库（只写 SQL 自己算出的 state / response）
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
```

> 出参 11 项全部由 `vn_settlement` 组装；客户端再怎么改 `p_state_json` /
> `p_response_json` 的数值字段，都既不会进 `vn_runs.state_json`，也不会进响应。
> 唯一被读取的客户端字段是 `evidence.agree_text_id`（同意句**引用**）与
> `evidence.client_version`（审计展示），前者还必须经冻结池 + DB 权威文本双重校验。

---

## 7. DCL：`vn_step_atomic` 从 service_role 改为 authenticated

```sql
-- 必须在 §3–§6 的函数全部存在之后执行
REVOKE ALL ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)
  FROM PUBLIC, anon, service_role;
GRANT EXECUTE ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)
  TO authenticated;

-- 其余 3 个 RPC 保持 TASK-0115 授权不变：
-- vn_start(bigint,text,text,jsonb)       -> authenticated
-- vn_reset(uuid)                         -> authenticated
-- vn_simulate_admin(text,integer)        -> authenticated

-- 可选加固：纯内部函数不给客户端直接调用（SECURITY DEFINER 函数以 owner 身份仍可调用）
REVOKE ALL ON FUNCTION vn_normalize(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_inject_slots(jsonb,jsonb) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_pg_regex(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_any_of_hits(jsonb,text,text,jsonb) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_frozen_pattern(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_frozen_slots(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_frozen_event_meta(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_frozen_cfg() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_draw(numeric) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_level_for_points(integer) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_state_project(jsonb) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_pick_event(jsonb) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION vn_settlement(text,jsonb,jsonb,jsonb,integer,text,boolean,jsonb,text)
  FROM PUBLIC, anon, authenticated;
-- vn_speech_act_match 供对拍 SQL 使用：保留 authenticated 可执行
REVOKE ALL ON FUNCTION vn_speech_act_match(text,jsonb,jsonb) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION vn_speech_act_match(text,jsonb,jsonb) TO authenticated;
```

**签名一致性（TASK-0115 踩坑点）**：`CREATE FUNCTION` 与 `REVOKE/GRANT` 必须逐字对齐
`(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)`；第 2 参 `p_owner_id text`
保留只为兼容历史，已标 deprecated，P3 传 `NULL`/`''`，**不得由客户端手传用户 id**。

**迁移影响**：原 service_role 后端 shim 调用会失去 EXECUTE 权限，须切换为带用户 JWT 的
`authenticated` 调用（或由主理人裁定改为双授过渡）。这是本次授权变更的 Breaking Change。

**owner 红线（QA 4.6）**：放开 EXECUTE 不等于拆掉 owner 门。`auth.uid()` 为空 → 41008；
非空且不匹配 `auth.uid()` 的 `p_owner_id` → 41008；`vn_runs` / `vn_trace` / `dialogue_turns`
的 owner 条件全部使用 `auth.uid()` 计算的 `v_owner`。

---

## 8. PostgreSQL 正则与 Python `re` 的差异（冻结 pattern 全量核对）

全量扫描 `vn_golden.json` + `vn_events.json` + `vn_affinity.json`：共 **34 条唯一冻结 regex**。
主理人对 `vn_events.json` 的精确统计为 23 处 regex、`\b`×45、`\d`×1、`\s`×2、`\w`×1，
无 `(?:...)`；本包全量扫描为 `\b`×67、`\d`×1、`\s`×2、`\w`×1、`(?i)`×0、
`(?=...)`/`(?<=...)`×0，且 **所有 `\b` 都位于 regex 首尾**（已逐条验证）。
统一由 `vn_pg_regex()` 转换后再交给 `~`；`vn_any_of_hits` 调用该函数，
§9 生成的对拍 SQL 无需改写 regex 文本。

| Python 写法 | PG 原生含义 | SQL 等价写法（本包采用） | 出现次数 |
|---|---|---|---|
| `\bfoo\b` | `\b` 在 PG 是**退格字符**，不是词边界 | **`\mfoo\M`**（词首 `\m` / 词尾 `\M`）；等价 `[[:<:]]foo[[:>:]]` | `\b` 67（events 45） |
| `\B` | 非退格 | `\Y`（非词边界） | 0，预防性 |
| `\d` | ARE 原生支持 `[[:digit:]]` | **`[0-9]`**（显式化） | 1 |
| `\s` | ARE 原生支持 `[[:space:]]` | **`[[:space:]]`** | 2 |
| `\w` | ARE 原生支持 `[[:alnum:]_]` | **`[[:alnum:]_]`** | 1 |
| `(?:...)` | ARE 支持非捕获括号 | 原样可用 | 0 |
| `(?i)` | ARE 支持，但只能在表达式开头 | 原样可用；本包判定前已 `lower()` | 0 |
| `re.search` | `~` 同为不锚定搜索 | 用 `~`；**不要**用 `~*` 替代词边界 | 全部 |
| 非法正则 | `except re.error: continue` | `EXCEPTION WHEN invalid_regular_expression THEN CONTINUE` | 0，fail-closed 对齐 |

**PG17.11 云端 read 模式实测（主理人，未写数据）**：
`'\mje voudrais\M'` / `'[[:<:]]je voudrais[[:>:]]'` 对 `'je voudrais une baguette'` 均为 true，
对黏合串 `'je voudraisune baguette'` 为 false；`'[0-9]+'`、`'[[:space:]]'`、`'[[:alnum:]_]'`
分别匹配数字、空白、字母数字下划线。故采用 `\m/\M` 为主方案。

> 例：`\bje voudrais\b` → `\mje voudrais\M`；
> `\b\d{1,3}\s*euros?\b` → `\m[0-9]{1,3}[[:space:]]*euros?\M`。
> 若未来新增 lookahead `(?=...)` / lookbehind `(?<=...)`，PG ARE 语义与 Python 不完全一致，
> 需单独 ADR，不得直接塞进冻结 pattern。

---

## 9. golden 对拍脚本用法

云端函数建好后，先做两条 read-only 冒烟（应分别得到 `c est serieux` 与 `forbidden`）：

```sql
SELECT vn_normalize('C''est sérieux.') AS norm;
SELECT vn_speech_act_match(
  'Je n''en veux pas',
  '{"forbidden":{"phrases":["je n en veux pas"]}}'::jsonb, '{}'::jsonb
)->>'reason' AS reason;
```

脚本：`scripts/vn_sql_rules_check.py`（本地运行，不连数据库）。

```bash
# 默认产出：
#   docs/generated/vn_sql_rules_golden.sql   59 条判定 SELECT + 1 条结算 SELECT
#   docs/generated/vn_sql_rules_expected.json  Python 权威期望（10 键 + 结算六项）
D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe scripts/vn_sql_rules_check.py

# 自定义输出
... scripts/vn_sql_rules_check.py --sql-out /tmp/check.sql --json-out /tmp/expected.json
```

执行流程（主理人）：

1. 先按 §0 顺序创建函数；
2. 云端 **read 模式**批量执行生成的 `.sql`；每条返回 `case_id / py_expected / sql_result`；
3. 逐条比较 `sql_result` 与 `py_expected` 的 10 个 key（**按 key 比，不比 JSON 文本**）；
4. QA 四元组再取 `(passed, on_fail, hit_groups, flags_set)` 与 golden 断言；
5. 末尾结算用例调用纯函数 `vn_settlement`（不写库），对比
   `code / flags_set / affinity_changes / level_changes / xp_granted / achievements` 六项；
   fixture 取 `backend/tests/test_vn_step_atomic.py::World._base_state('boulangerie_pain')`
   + BREAD_TEXT + 冻结槽位首值。`prng` 与下一幕选择由主理人人工核，脚本不伪造；
6. 任一差异 → 停止发布，回传差异用例 id 与两端口径。

脚本内置一致性检查：Python 实算结果与 golden 的 `expected` 四元组不一致时直接退出非零，
不会产出错误基线。脚本正确处理用例级 `pattern` 覆盖（`g05b_boundary_01`），并按 golden 自带
标记排除 **1 条不进门控** 的契约开放项 `g12_gap_01`（`contract_gap:true / dual:false`，vous 形
冻结缺口）：该条仍生成 SQL 供人工观察，严格基线校验其余 **58 条**。当前实算：59 条、0 差异。

---

## 10. 风险 / 知识缺口 / 待审批

1. **`œ/æ` 冲突（需裁定）**：任务要求映射为 `oe/ae`，但 Python NFD 原样保留。默认关闭以保持
   `backend/speech_act.py` 权威；开启必须同步改 Python + JS + golden。
2. **jsonb 键序**：契约要求"键名/顺序一致"，`jsonb` 无键序保证；如需文本级顺序，改为返回 `json`
   类型或在客户端 `to_json()` 后输出，但这会改变 §5 签名。
3. **字符表有限**：只覆盖冻结语料。新重音/标点/兼容字符必须补表并重跑对拍。
4. **授权 Breaking Change**：`vn_step_atomic` 失去 service_role 授权，后端 shim 必须改用用户 JWT。
5. **`vn_start` 仍接受客户端 `state_json`**：若客户端能直接调 `vn_start` 写入伪造
   `scene_event_id`，本函数 §6⑤ 的"存档一致性"校验仍可能被绕过。建议后续把 `vn_start` 的
   state 也改为服务端生成/目录重建，或在 shim 层禁止客户端提交该字段。
6. **完整结算已补完（TASK-0116 收尾）**：`vn_settlement` 从 `v_run.state_json` + 冻结配置 +
   权威判定结果重算 level / affinity / flags / consent / branch_ref / achievements / xp_granted，
   `vn_step_atomic` 只写 `v_settle->'state'` 与 `v_settle->'response'`；
   `p_state_json` / `p_response_json` 的结算字段完全不参与。仅 `evidence.agree_text_id`
   作为同意句引用被读取，且必须经冻结池前缀 + `dialogue_turns` 权威文本校验。
   已知口径差异：PG `round(numeric)` 与 Python `round()` 在恰好 .5 时舍入方向不同；
   冻结 effects（小数乘数 1.1/1.4/1.5 等）实测不产生 .5 边界，新增配置须回归对拍。
7. **`normalize()` / ICU 未使用**：PG17 自带 `normalize(text,'NFKC')`，但依赖 ICU 编译选项；
   本包用手工映射规避该依赖。若主理人确认 ICU 可用，可用其替换 §3 的全角/连字循环并再做对拍。
8. **云端验证范围**：按任务约束，本包未执行任何云端 DDL/DCL；regex 映射已由主理人在
   PG17.11 以 read 模式 SELECT 实测通过（§8），但三个函数体整体仍需主理人先跑 §9 冒烟+对拍，
   再统一执行写操作。
9. **`p_owner_id` 口径**：平台约定"不手传 owner id"，P3 应传 `NULL`/`''`；QA 4.6 又要求
   伪造非空 owner 被拒，故采用"空占位忽略、非空只校验不采信"的折中，owner 始终由
   `auth.uid()` 决定。若主理人裁定严格忽略一切非空值，需同步调整 QA 4.6。
