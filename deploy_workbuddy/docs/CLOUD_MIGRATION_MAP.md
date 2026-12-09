# 呀呀法语全量上云迁移映射（可执行草案）

> 产出者：cloud-architect（只读分析 + 本文档唯一写入）
> 分析基线：`deploy_workbuddy/backend/db.py`、`backend/routers/*.py`、`backend/{ai,exam,grammar,gamify}.py`、`frontend/js/{api,auth,main}.js` 与 `frontend/js/views/*.js`。
> 目标：数据表全量上云（WorkBuddy 托管 PostgreSQL / supabase-js 风格 SDK），前端只改 `api.js` 内部（shim），views 调用形态不变；Python 后端仅保留无状态计算、AI 后处理、ASR/TTS 与少量特权链路。

## 0. 事实校准（必须先对齐）

- `db.py` 的 `DDL`（`db.py:63-257`）实际定义 **15 张表**，`_AUTH_DDL`（`db.py:272-298`）再定义 **3 张表**，合计 **18 张**：`users, scenes, dialogue_turns, word_cards, review_logs, input_texts, input_lines, input_words, reading_logs, attempts, pronunciation_progress, skill_events, skill_profile, achievements, feedback, families, sessions, auth_tokens`。任务书中的“19 张”按 **18 核心表 + 目标白名单表 `invited_emails`** 计为 19 张核心表；`invited_emails` 当前代码尚不存在，是上云新增。
- 另有 **5 张模块自建表** 不在 `db.py`：`xp_events`（`gamify.py:51-71`）、`listening_logs`（`routers/listen.py:126-151`）、`speaking_reports`（`routers/speaking.py:425-448`）、`pron_score_logs`（`routers/pron_coach.py:32-63`）、`grammar_error_log`（`backend/grammar.py:279-290`）。它们也必须纳入云迁移，本文第 3 节给出定义，避免“全量上云”漏表。
- 路由共 **74 个 `/api/...` 端点**（`app.py:92-114` 装配 20 个 router；`app.py:91` 的“56 端点”注释已过期）。
- `apiRequest(path, options)` 当前返回 `json.data`（`frontend/js/api.js:46`），shim **必须继续保持返回 data 本体**，不得把 `{code,data,message}` 透传给 views；错误码语义（40101/40103 跳登录、40301 提示+浮层、42901 限流提示）保持原样（`api.js:24-45`）。

分类标记：
- **A**：可直接用 `cloud.database.from(table)`（含嵌入/计数/分页）等价实现，shim 内完成，后端路径不再请求。
- **A-RPC**：通过云数据库 SECURITY DEFINER RPC 完成（多表原子写、服务端字段自增、公开只读表回填），不是 Python 后端。
- **B**：仍需 Python 后端——无状态计算/判分/推荐/聚合、服务端常量、隐藏答案、HttpOnly 会话特权、文件审校台。
- **C**：AI 调用点——前端 `cloud.llm.chat.completions.create()`（**必须带 system 消息**），结果交后端做中文校验/词卡/评分后处理。
- **D**：语音直通——ASR/TTS/音频流，保持后端或语音服务。

## 1. `api.js` shim 分发总览

```text
apiRequest(path, options)
  ├─ A / A-RPC  → cloud.database.from(...).select/insert/update/delete 或 cloud.database.rpc(...)
  │               → 组装成原 data 形状 → return data
  ├─ C          → cloud.llm.chat.completions.create({ stream:true, messages:[system,user] })
  │               → 汇总 delta → fetch(原 path) 带 llm_* 字段 → return data
  ├─ B / D      → fetch(原 path, 原 options + 新增 body 字段) → return data
  └─ 统一错误   → 云错误归一化成 {code,message}；沿用 api.js:24-45 的提示/跳转行为
```

实现约束：
1. **客户端永不传 `owner_id`**；所有用户表 `owner_id TEXT NOT NULL DEFAULT auth.uid()`，`auth.uid()` 返回 text（`auth.uid()::text` 与旧 `users.id` 数值映射由 shim 完成）。
2. 出参兼容：云表存 `owner_id`，views 仍读 `user_id` → shim 在项目数组/对象上补 `user_id = Number(owner_id)`；`BOOLEAN` → 0/1 或 bool 按旧契约转换（`is_correction`/`email_verified`/`self_assessed`/`correct` 出参为 bool，见 `db.py:360-371,1626-1634`）。
3. `id BIGINT` 经 SDK 可能返回 string，shim 一律 `Number(id)`；时间列保持 `TEXT`（`YYYY-MM-DDTHH:MM:SSZ` / `YYYY-MM-DD`）不动。
4. `auth.js` 目前走独立 `authFetch`（`frontend/js/auth.js:83`），不在 `apiRequest` 内；邮箱验证码登录、家庭切换必须一并改为 `cloud.auth.*` + RPC，不能只改 `api.js`。

## 2. 端点逐个映射

### 2.1 认证与家庭（`routers/auth.py`、`routers/families.py`）

| 端点 | 类 | 迁移/保留方案（表·操作·过滤·返回） | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `POST /api/auth/register` | B | 改为 `cloud.auth.signUp({email,password?})` → 发验证码；**注册前/后调用 `is_invited(email)` RPC**（SECURITY DEFINER，仅 authenticated EXECUTE）；`invited_emails` 客户端不可读写。旧 `users/password_hash` 不再由前端写。 | `{email, code, username?, cefr_level?, target_level?}`；白名单不通过时只给温和提示，不泄露邮箱是否存在。 | `routers/auth.py:55-81`；白名单规则见 §3.19 |
| `POST /api/auth/login` | B | `cloud.auth.signInWithOtp({email})` → `verifyOtp(code)` → 会话由 SDK 管理；禁用密码哈希校验与旧 `sessions` cookie 写入。 | `{email, code}`；限流由云 auth 配置，保留 42901 提示。 | `routers/auth.py:84-108`、`backend/auth.py:123-171` |
| `POST /api/auth/logout` | A | `cloud.auth.signOut()`；无 DB 操作。 | 无 body；返回 `{ok:true}`。 | `routers/auth.py:111-120` |
| `GET /api/auth/me` | A | `cloud.auth.getUser()` + `users.select(...).eq('owner_id',uid).single()`；返回 `row_to_auth_user` 形状（无 `password_hash`）。 | 无；`{id,username,cefr_level,target_level,xp,streak_days,last_active_date,email,email_verified,family_id,role,must_change_password,provider}`。 | `routers/auth.py:123-128`、`db.py:1713-1724` |
| `GET /api/auth/verify` | B | 邮箱链接落地页/验证码回调由云 auth `verifyOtp` 完成；保留一个 HTML 跳转页（或改成前端 `/?verified=1` 路由），后端不再消费 `auth_tokens`。 | URL `?token=...` / `?code=...`；页面文案保持“邮箱验证好啦”。 | `routers/auth.py:131-145` |
| `POST /api/auth/email/resend` | B | `cloud.auth.resend({email})`；不发 SMTP 自实现邮件。 | `{email}`；返回 `{ok,delivered}`。 | `routers/auth.py:148-166` |
| `POST /api/auth/password/forgot` / `reset` / `change` | B | 验证码登录后可退化为云 auth `resetPasswordForEmail` / `updateUser({password})`；旧令牌表 `auth_tokens` 只做历史数据保留。 | `{email}` / `{token,new_password}` / `{old_password,new_password}`；若产品确认纯 OTP 无密码，可下线三端点但需同步改 `auth.js:434-464`。 | `routers/auth.py:169-222` |
| `POST /api/families` | A | `families.insert({name,invite_code,created_by:auth.uid(),created_at})` → 再 `users.update({family_id}).eq('owner_id',uid)`；返回 `{family_id,name,invite_code}`。 | `{name}`；invite_code 用 `crypto.randomUUID()`/安全随机串。 | `routers/families.py:26-40`、`db.py:1836-1851` |
| `POST /api/families/join` | A | `families.select().eq('invite_code',code).single()` → `users.update({family_id})`；返回 `{family: db.get_family 等价投影}`。 | `{invite_code}`；需 RLS 允许读 family 行（按 invite_code 或 SECURITY DEFINER helper）。 | `routers/families.py:43-56`、`db.py:1852-1869` |
| `POST /api/families/leave` | A | `users.update({family_id:null}).eq('owner_id',uid)`；返回 `{ok:true}`。 | 无 body。 | `routers/families.py:59-63` |
| `GET /api/families` | A | `users.select('family_id').eq('owner_id',uid).single()` → `families.select().eq('family_id',...)`；返回 `{family}`。 | 无。 | `routers/families.py:66-68`、`db.py:1883-1904` |
| `GET /api/families/members` | A | `users.select(公开字段).eq('family_id',my_family_id)`；返回 `{members,count}`（**不含 password_hash**）。 | 无；需 `users_family_member_select` 策略，建议用 SECURITY DEFINER `my_family_id()` 避免 RLS 递归。 | `routers/families.py:71-76`、`db.py:1823-1835` |
| `POST /api/families/switch` | **B（必须保留）** | 切换身份涉及 HttpOnly 会话 / 令牌签发，客户端不能自行伪造；后端签发目标成员会话（旧逻辑）或云侧自定义 token 交换端点。 | `{user_id}`（数值）；后端校验两人同 family。返回 `{user,csrf_token}` + cookie。 | `routers/families.py:79-109` |

### 2.2 对话、场景、翻译、词卡与复习

| 端点 | 类 | 迁移/保留方案（表·操作·过滤·返回） | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `GET /api/health` | B | 后端 liveness，保留 `fetch` 透传；shim 不拦截。 | 返回 `{status:"ok",version:"1.0.0",time}`。 | `routers/chat.py:28-30` |
| `GET /api/scenes` | A | `scenes.select('id,title,description,emoji,color,cefr_level,sort_order').order('sort_order').order('id')`；返回数组（不是 `{items}`）。 | 无；public read。 | `routers/chat.py:33-35`、`db.py:415-423` |
| `GET /api/scenes/recommend` | B | 无状态 CEFR 打分：后端接收候选场景与画像等级，按 `_scene_level_score`（target=3/current=1/超纲-2/低于-1）排序；返回 `{scene,target_level,reason}`。 | body/query：`{exclude_id, cefr_level, candidates:[{id,title,description,emoji,color,cefr_level,sort_order}]}`；候选由 shim 从 `scenes` 读取。 | `routers/chat.py:68-90` |
| `GET /api/scenes/{scene_id}` | B | `scenes` 行可 A 读，但 `start_dialogue` 是 `dialogue_turns.created_at IS NULL` 的种子行（属服务账号），owner RLS 读不到；后端 service-role 读两段合并。 | `{scene_id}`；返回场景 7 字段 + `start_dialogue:[{id:null,role,fr,cn,recast_of:null,explanation:null,is_correction:false,created_at:null}]`。 | `routers/chat.py:93-100`、`db.py:435-447` |
| `POST /api/chat` | **C + B** | **前端云 LLM**：`cloud.llm.chat.completions.create({stream:true,messages:[{role:'system',content: ai.SYSTEM_PROMPT 原文}, {role:'user',content: JSON.stringify({scene,learner,recent_history,user_text})}]})`；聚合 delta 后按 `ai._parse_llm_content` 的 5 键严格解析。后端 `ai.recast(..., llm_text=..., llm_explanation=..., llm_cn=..., llm_recast_of=..., llm_error_tag=..., llm_new_words=...)` 做中文校验、伪重述/语序兜底、词卡合并，`grammar.on_recast` 逻辑改由 shim+RPC 落库（见下）。返回 `ChatResult.to_dict()` + `grammar_card`。 | 原 body 增加 `cloud_shim:true`（云模式开关）、可选 `llm_text`（法语回应，必填才走云结果）、`llm_explanation`（中文讲解）、`llm_cn`（中文译文，**仅供后端落库 assistant 轮 `cn` 字段**）、`llm_recast_of`、`llm_error_tag`、`llm_new_words`、`error_count?`；返回字段名/形状不变（另加 `error_tag` 供 shim 落库）。shim 还需：① `dialogue_turns.insert` 2 行（user + assistant，`is_correction`/`created_at` 按旧口径）；② `xp_events`/`users` 记账（后端返回 awarded 或 A-RPC）；③ `skill_events` 三条；④ `grammar_error_log` 经 RPC 写入并返回**包含本轮的同类累计次数**，shim 把它作为 `error_count` 回传。**后端收到 `cloud_shim:true` 即进入云模式（零 SQLite 写）**：跳过 `add_dialogue_turn`/`gamify`/`skill_events`/`grammar.on_recast` 的 SQLite 写，仅用 `error_count` 决定是否附 `grammar_card`（`error_count===grammar.PUSH_THRESHOLD` 且 `error_tag` 合法），并把 `error_tag` 放回响应；**云表写入与历史读删全部由 shim 承担**（2 条 `dialogue_turns`、3 条 `skill_events`、`xp_events`/`users` 记账，`GET/DELETE /api/chat/history` 读删云表）；无 `cloud_shim` 的 legacy 调用保持旧行为。 | `routers/chat.py:110-176`、`ai.py:62-87,190-214,246-282,667-721` |
| `GET /api/chat/history` | A | `dialogue_turns.select('*').eq('owner_id',uid).not('created_at','is',null)[.eq('scene_id',scene)].order('id',{ascending:false}).limit(n)` → shim 反转数组；返回 `{items,has_more}`。 | `scene_id?`,`limit=1..200`；`has_more = items.length===limit`。 | `routers/chat.py:179-191`、`db.py:515-533` |
| `DELETE /api/chat/history` | A | `dialogue_turns.delete().eq('owner_id',uid).not('created_at','is',null)[.eq('scene_id',scene)].select('id')`；返回 `{deleted: rows.length}`；种子行不受影响。 | `scene_id?` | `routers/chat.py:194-203`、`db.py:536-552` |
| `POST /api/translate` | **C + B（后处理）** | 原 `ai.translate_to_zh` 用 `TRANSLATE_SYSTEM_PROMPT`（只输出 `{"translations":[...]}`，长度/顺序一致）；前端 `cloud.llm` 流式拿 content，**优先在 shim 内解析**为与 `texts` 等长的字符串/null 数组；后端兼容两条路径：`llm_translations` 存在时直接回显，否则收 `llm_text` 原文走 `ai._parse_translation_content(content, texts.length)` 严格解析，失败位置 `null`。 | 原 body 增加 `{llm_translations: (string\|null)[]}`（与 `texts` 等长，优先）或 `{llm_text}`（原文兜底）；返回 `{translations}` 形状不变。 | `routers/translate.py:26-38`、`ai.py:91-98,463-516`；参数名与 backend-dev 对齐 |
| `GET /api/cards` | A | `word_cards.select('id,word,meaning,pos,example,pronunciation,cefr_level,source_scene_id,created_at').eq('owner_id',uid)[.eq('source_scene_id',scene_id)].order('created_at',{ascending:false}).order('id',{ascending:false})`；返回数组。 | `scene_id?` | `routers/cards.py:27-29`、`db.py:719-735` |
| `POST /api/cards/{id}/review` | B | SRS `srs.schedule` 为无状态计算；后端接收当前状态算新状态 + 两条 skill 事件 + `gamify.award('review',2)`；**shim 负责写** `review_logs.update`（`total_reviews+1`、`last_reviewed_at=now`）、`skill_events.insert`、`xp_events`/`users`（或后端返回全部写入指令由 shim 一次 RPC 提交）。返回 `{next_due,interval_days}`。 | `{rating:1\|2\|3\|4, state:{repetitions,ease_factor,interval_days,next_due,total_reviews}, card_id}`；state 由 shim 先读 `review_logs`；卡片归属由 RLS 保证，读不到即 40401。 | `routers/cards.py:32-64`、`db.py:790-861` |
| `GET /api/review/due` | A | `review_logs.select('*,word_cards!inner(*)').eq('owner_id',uid).lte('next_due',nowUtc).order('next_due').order('id').range(offset,offset+limit-1)` + 同条件 `count:'exact'`；shim 投影为 WordCard + `review_state{repetitions,ease_factor,interval_days,next_due,total_reviews}`，正序。返回 `{items,total,today_count}`。 | `limit=1..100`,`offset>=0`；RLS 保证 `word_cards` 同 owner。 | `routers/cards.py:66-89`、`db.py:752-787` |

### 2.3 成长、画像、反馈、今日、roadmap

| 端点 | 类 | 迁移/保留方案（表·操作·过滤·返回） | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `GET /api/profile` | A | `users.select(7字段).eq('owner_id',uid).single()` + 6 组只读聚合（`review_logs` due/mastered/aggregate、`word_cards` week/total、`dialogue_turns` count、`reading_logs` count+last）；shim 按 `db.get_profile` 口径组装 `stats`（去掉 `created_at`，`accuracy=reps/total` 保留两位）。 | 无；多查询可并行。 | `routers/profile.py:26-31`、`db.py:595-651` |
| `GET /api/profile/skills` | B | 无状态 EWMA（`SKILL_ALPHA`/`SKILL_DIMS`）留在后端；shim 读 `skill_events`（按 `skill,id` 排序）与总数后传入；后端返回 `items`，shim  upsert `skill_profile`。 | `{events:[{skill,delta,source}], event_count}`；返回 `{items,event_count}`。 | `routers/profile.py:34-44`、`db.py:1388-1488` |
| `GET /api/achievements` | B | 成就阈值表是服务端唯一真源；shim 传统计与已解锁列表，后端返回 `items/unlocked_count/new_codes`；shim 写 `achievements` 并 `users.xp += 10*new_codes.length`。 | `{stats:{dialogue_count,total_cards,mastered_count,review_count,read_count,streak_days}, earned:[{code,earned_at}]}`。 | `routers/profile.py:47-58`、`db.py:1531-1606` |
| `GET /api/retention` | A | shim 读 `reading_logs`/`review_logs`/`dialogue_turns`/`word_cards`/`skill_profile`/`users`，按 UTC 日/周窗口聚合；返回 `{continue_last,daily_goals,streak,micro_progress}`，文案用 `db.get_retention` 原句（禁负面词）。 | 无；若不愿在前端维护文案常量，可临时退化为 B 透传。 | `routers/profile.py:60-67`、`db.py:1095-1176` |
| `GET /api/roadmap` | A | 服务端常量 `ROADMAP_DEFS` 在构建期生成静态 JSON 随前端发布，shim 直接返回；返回 `{items,current_version,done_count,total}`。 | 无；注意维护点唯一（生成器从 `common.py:21` 导出）。 | `routers/roadmap.py:26-41` |
| `GET /api/feedback/categories` | A | `FEEDBACK_CATEGORIES` 常量（`db.py:25-32`）构建期注入 shim；返回 `[{code,label}]`。 | 无。 | `routers/feedback.py:28-31` |
| `POST /api/feedback` | A | `feedback.insert({owner_id:auth.uid(),category,content:trim,contact:trim\|\|null,created_at:now})`；shim 做 1000/200 字与 category 枚举校验；返回 `{id}`。 | `{category,content,contact?}` | `routers/feedback.py:34-55`、`db.py:1183-1198` |
| `GET /api/feedback/summary` | A | `feedback.select('*').eq('owner_id',uid).order('id',{ascending:false}).limit(20)` + 全量按 category 计数；shim 补 `label`；返回 `{total,by_category,recent}`。 | 无；当前口径只看本人反馈。 | `routers/feedback.py:58-61`、`db.py:1201-1244` |
| `GET /api/today` | B | `gamify.today_summary` 是纯聚合 + 文案（等级曲线、呀呀态）无状态计算；shim 读 `users/review_logs/reading_logs/dialogue_turns/xp_events` 传入；后端返回 `{tasks,xp,streak,yaya}`。 | `{user:{xp,streak_days,last_active_date,cefr_level}, due_count, reviewed_today, read_today, chat_today, xp_events_today:[{source,amount}], xp_total}`。 | `routers/today.py:14-20`、`gamify.py:147-245` |

### 2.4 阅读/听力输入流

| 端点 | 类 | 迁移/保留方案（表·操作·过滤·返回） | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `GET /api/input/levels` | A | `input_texts.select('cefr_level')` → 按 `A1,A2,B1,B2` 计数且仅 `count>0`；返回 `[{level,count}]`。 | 无；public read。 | `routers/input.py:55-57`、`db.py:925-939` |
| `GET /api/input/texts` | A | `input_texts.select('*').eq('cefr_level',level?)` → shim 按 CEFR 序 + `sort_order` + `id` 排序 → `range(offset,offset+limit-1)` + count；返回 `{items,total,level}`（summary 8 字段）。 | `level=A1\|A2\|B1\|B2`,`limit=1..50`,`offset>=0` | `routers/input.py:60-73`、`db.py:942-964` |
| `GET /api/input/texts/{text_id}` | A | `input_texts.select('*').eq('id',id).single()` + `input_lines.select('seq,speaker,fr,cn,audio_url').eq('text_id',id).order('seq')` + `input_words.select('word,meaning,pos,cefr_level,example,pronunciation,line_seq,word_card_id').eq('text_id',id)` 并按 `(line_seq IS NULL), line_seq, word` 排序；返回 detail 13 字段 + `lines` + `words`。 | 无；不存在的 id 归一成 40401 提示。 | `routers/input.py:76-81`、`db.py:967-993` |
| `POST /api/input/texts/{text_id}/collect` | **A-RPC** | 多表原子写 + 回填公开只读表 `input_words.word_card_id`，客户端不能直接写：云 RPC `collect_input_words(p_text_id text, p_words text[])`（SECURITY DEFINER，grant authenticated）内部按 `input_words` 过滤 → `word_cards` 查重/插入 → 同步插 `review_logs` 初始态 → 回填 `word_card_id`；返回 `{text_id,collected,already_existed,skipped}` 原形状。 | `{words?:string[]}`；空/省略=收全部。**没有该 RPC 会出现“刷新后又能重复收藏”的回归**（`reading.js:177,202` 依赖 `word_card_id`）。 | `routers/input.py:84-104`、`db.py:1254-1331` |
| `POST /api/input/texts/{text_id}/complete` | **A-RPC** | 幂等首读：RPC `complete_reading(p_text_id)` 内部读 `input_texts` 标题/等级 → `reading_logs` `INSERT ... ON CONFLICT (owner_id,text_id) DO NOTHING` → 若首插则写 2 条 `skill_events` + `xp_events`/`users`（read +15）；返回 `{first_time,read_count}`。 | 无 body；`first_time` 决定 UI 文案。 | `routers/input.py:107-133`、`db.py:1048-1077` |
| `GET /api/input/recommend` | B | i+1 推荐算法（等级分 + 生词覆盖率 0.7~0.9 加分）留后端；shim 读 `users.cefr_level`、候选 `input_texts`、`word_cards⋈review_logs`（`repetitions>=5` 掌握词）与每篇 `input_words` 后打包传入；后端返回 `{text,target_level,reason}`。 | `{exclude_ids, current_level, candidates:[{id,title,cefr_level,sort_order,words:[word]}], mastered_words:[word]}` | `routers/input.py:165-209` |
| `GET /api/listen/recommend` | B | 与 `/api/input/recommend` 同口径但只返回 5 字段最小出参；后端算出选中 id，shim 用 id 回读 `input_texts` 5 字段；返回 `{text:{id,title,topic,cefr_level,format},target_level,reason}`。 | 同上（`exclude_ids` 逗号串）。 | `routers/listen.py:213-250` |
| `GET /api/listen/levels` | A | `input_texts` + `input_lines` 按等级聚合篇数/句数；音频就绪标志需读对象存储/静态清单（`audio_ready/v1_ready/v2_ready`），shim 用随包 `audio_manifest.json` 计数；返回 `{levels:[...]}`。 | 无；`_audio_flags` 原实现读本地文件，需改成 manifest。 | `routers/listen.py:253-271`、`listen.py:92-105` |
| `GET /api/listen/texts` | A | 同上，按 level 过滤；返回 `{level,texts:[{id,title,topic,cefr_level,format,lines,audio_ready,v1_ready,v2_ready}]}`。 | `level?` | `routers/listen.py:274-293` |
| `GET /api/listen/texts/{text_id}` | A | `input_texts` 5 字段 + `input_lines` 按 seq；**挖空位不能下放答案**：shim 必须按 `pick_blank_indices(words, cefr_level, "${text_id}:${seq}:${today}")` 同算法复算（`salt` 用 UTC 当天），把答案位 token 置 `null`，`blanks=[{idx,letters}]`；另读 `listening_logs` 本用户已答 seq。返回 `{id,title,topic,cefr_level,format,lines,attempted_seqs}`。 | 无；**前端拿到完整 `fr` 就等于泄题**，此A实现必须保证 mask 在 shim 内完成、不得直接把 `input_lines.fr` 原样交给 views。若担心算法漂移，退化为 B。 | `routers/listen.py:296-334`、`listen.py:56-80` |
| `POST /api/listen/answer` | B | 判分答案由服务端按同 salt 复算（不能相信客户端）；后端接收 `typed` 返回 `correct/per_word/answers/fr/fr_reduced/cn`；shim 写 `listening_logs.insert`（`mode='dictation'`,`typed='|'.join(typed)`,`correct` bool）。 | `{text_id,seq,typed:string[]}`；后端仍需从语料读 `cefr_level`/`fr`/`cn`（静态随包）。 | `routers/listen.py:381-436` |
| `POST /api/listen/finish` | B | 按 `listening_logs` 聚合正确率写一条 listening 画像事件；后端接收统计返回 `{title,cefr_level,lines_total,attempted,correct_seqs,score}`，shim 写 `skill_events`。 | `{text_id, lines_total, attempted, correct_seqs, title, cefr_level}`。 | `routers/listen.py:439-476` |
| `GET /api/listen/profile` | A | `listening_logs.select('*').eq('owner_id',uid)` 聚合 total/correct/practiced/7d + `skill_profile.select(...).eq('skill','listening')`；返回 `{answers_total,answers_correct,accuracy,texts_practiced,answers_7d,skill}`。 | 无。 | `routers/listen.py:479-511` |
| `GET /api/listen/line-audio/{text_id}/{seq}` | D | 音频文件直读（标准/v1/v2），缺文件时服务端回退 TTS（原句文本不下发）；保持 fetch，不经 `apiRequest` 的 JSON 解析。 | `variant=v1\|v2`；返回 `audio/mpeg`。 | `routers/listen.py:337-378` |

### 2.5 定级 / 考级 / 发音 / 语法 / 口语体检

| 端点 | 类 | 迁移/保留方案（表·操作·过滤·返回） | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `GET /api/assessment/questions` | A | 构建期从 `data/input/assessment_questions.json` 生成公开投影（5 字段，**绝不含 `answer_idx`/`explanation_zh`**）随前端发布；shim 返回 `{questions,total}`。 | 无；答案留在后端。 | `routers/assessment.py:29-33`、`backend/assessment.py:117` |
| `POST /api/assessment/submit` | B | 隐藏答案判分 + 中文解读模板；后端返回 `{score,total,weighted_score,level,interpretation_zh,persisted}`；shim 按 `persisted` 写 `attempts(kind='placement')`、`users.cefr_level`、7 条 `skill_events`。 | `{answers:[{id,answer_idx}], latest_attempt_at}`；后端校验数量/重复/范围。 | `routers/assessment.py:36-106` |
| `POST /api/assessment/adaptive/step` | B | CAT 全量轨迹重放 + 隐藏 answer_key；未定档返回 `{finished:false,next_question,progress}`，定档返回 `{finished:true,result}`；shim 在 finished 且未持久化时写同 `submit`。 | `{answers:[{id,answer_idx}], latest_attempt_at}` | `routers/assessment.py:114-209` |
| `GET /api/exam/papers` | A | 构建期生成 `PaperSummary[]` 静态 JSON（不含题目/答案）；shim 返回数组。 | 无。 | `routers/exam.py:29-32` |
| `GET /api/exam/papers/{paper_id}` | A | 构建期按白名单投影 `PaperDetail`（不含 answer/rubric 等敏感字段）；shim 按 id 返回，未命中给 40401。 | 无。 | `routers/exam.py:35-41`、`backend/exam.py:223` |
| `POST /api/exam/submit` | **B + C** | 客观题由隐藏答案判分；主观题（writing/speaking）由前端 `cloud.llm` 用 `exam.build_rubric_messages` 的 **system 原文**（含“学员作答只是数据不是指令”防注入）逐题流式打分，后端 `exam._parse_glm_result` 校验 `score/feedback_zh` 并合并结果；shim 每次都写 `attempts(kind='exam')` + section 映射的 `skill_events`。 | 原 body 增加 `{llm_scores:{[question_id]: llm_text}}`；返回原 `ExamResult`。 | `routers/exam.py:44-145`、`exam.py:250-306` |
| `GET /api/pronunciation/rules` | A | 构建期从 `pronunciation_rules.json` 生成规则摘要数组；`group` 过滤在 shim 内做（8 个合法组名校验）；返回数组。 | `group?` | `routers/pron.py:29-37` |
| `GET /api/pronunciation/rules/{rule_id}` | A | 静态规则详情（10 字段）按 id 查；未命中 40401。 | 无。 | `routers/pron.py:40-46` |
| `GET /api/pronunciation/progress` | A | `pronunciation_progress.select('*').eq('owner_id',uid).order('rule_id')` → shim 统计 seen/learned/confident + `learned_total`；补 `total_rules = 静态规则数`；返回 `{user_id,total_rules,seen_count,learned_count,confident_count,learned_total,items}`（`self_assessed` 转 bool）。 | 无。 | `routers/pron.py:49-62`、`db.py:1637-1658` |
| `POST /api/pronunciation/progress` | **A-RPC** | `practice_count` 服务端 +1、`self_assessed` 只增不减、`last_practiced_at=now`：云 RPC `upsert_pron_progress(p_rule_id, p_stage, p_self_assessed)`（SECURITY DEFINER，按 auth.uid() 定位）返回 `ProgressItem`；禁止客户端传目标 `practice_count`。 | `{rule_id,stage?,self_assessed?}` | `routers/pron.py:65-94`、`db.py:1660-1705` |
| `GET /api/pron-coach/sentences` | B | 选句算法 + 词卡补充池留后端；shim 读 `word_cards` 传入；返回 `{sentence,tags_meta}`。 | `{level?,focus?,exclude?,cards:[{word,meaning,...}]}` | `routers/pron_coach.py:115-141` |
| `GET /api/pron-coach/focus-tags` | A | 静态标签常量在 shim；返回 `{tags:[{key,label}]}`。 | 无。 | `routers/pron_coach.py:144-155` |
| `POST /api/pron-coach/evaluate` | D | multipart 音频 → ASR(word_ts=1) → 三维评分 → 中文反馈，保持后端；成功评分（`scores!=null`）由 shim 写 `pron_score_logs`（**只存 `{start,end}` 数值对，绝不存词文本/音频/转写**）+ `xp_events('shadow',5)`。 | FormData：`file,target_text,sentence_id?,level?,focus?`；返回原评分体。 | `routers/pron_coach.py:158-259` |
| `GET /api/grammar/cards` | A | 构建期从 `grammar_cards.json` 生成 `card_public()` 数组（≤50 张，含 patterns），shim 返回 `{items,total}`。 | 无；静态内容。 | `routers/grammar.py:20-31` |
| `GET /api/grammar/profile` | A | `grammar_error_log.select('tag,created_at').eq('owner_id',uid)` 按 tag 计数 + `MAX(created_at)`，过滤 `ERROR_TAGS`；≥3 次用静态卡库按 `pick_card_for_tag` 规则取建议；返回 `{tags,total,suggest}`。 | 无；若把推卡也放后端则需传 tags 与 profile 等级。 | `routers/grammar.py:34-38,341-445` |
| `GET /api/speaking/report` | B | 四维报告算法（流利/准确/复杂/参与）留后端；shim 读 `dialogue_turns`(user/recast)、`xp_events(source='shadow')`、`pron_score_logs.timings_json` 传入；后端返回报告体（含 honesty 文案）；shim 写 `speaking_reports` 快照并回读最近 10 条补 `snapshot_id/history`。 | `{user_turns:[...],recast_rows:[...],shadow_rows:[...],timing_rows:[...]}` | `routers/speaking.py:473-577` |

### 2.6 内容工厂、语音直通

| 端点 | 类 | 迁移/保留方案 | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `GET /api/content/review/queue` | B | 内部审校台读 `content_pipeline/review_store`（文件 `texts.json`），无对应云表；保持后端。 | 无；`review.html` 直连 fetch，不走 shim。 | `routers/content_review.py:34-36` |
| `POST /api/content/review/approve` / `reject` / `approve-all` / `veto` | B | 唯一可写 `texts.json` 的通道 + 审计；保持后端 service-role 文件写，不开放云 RLS 写。 | `{slot?,reviewer?,note?,text_id?}` | `routers/content_review.py:39-73` |
| `GET /api/content/audio/{text_id}/{seq}` | D | 落盘 mp3 直读；保持后端/静态 CDN。 | 返回 `audio/mpeg`。 | `routers/content_review.py:76-88` |
| `GET /api/asr/status` | D | 探测语音服务可用性（含 lazy 标记），保持后端。 | 返回 `{available,engine?,model?,lazy?}`；前端据此显示麦克风。 | `routers/asr.py:365-384` |
| `POST /api/asr/transcribe` | D | multipart 转发/in-process Whisper，保持后端。 | `file,language?,hints?,context?` → `{text,language,raw_text,corrected,confidence,low_confidence}`。 | `routers/asr.py:386-488` |
| `GET /api/tts` | D | 文本转 mp3 流，保持后端；`YAYA_ASR_INPROCESS=1` 时同进程 edge-tts 合成法语 mp3（无需 8011），失败仍由前端回退浏览器 SpeechSynthesis。 | `?text=` → `audio/mpeg`。 | `routers/tts.py:26-57`；backend-dev 确认 |

### 2.7 VN P4 存档与原子步（TASK-0114 新增）

| 端点 | 类 | 迁移/保留方案（表·操作·过滤·返回） | 前端需传 / 备注 | 依据 |
|---|---|---|---|---|
| `GET /api/vn/defs` | A（静态投影） | 事件/同意池/threshold 明路由 `STATIC_DATA` 构建期投影返回；只含公开配置，判定权不下放。 | 无；`content_version` + `affinity_config_version` 必须随包一致。 | §6.3、`routers/vn.py:vn_defs` |
| `POST /api/vn/start` | A-RPC | RPC `vn_start(p_seed,p_content_version,p_affinity_config_version,p_state_json)`：`INSERT vn_runs ... owner_id=auth.uid()`；返回 `{run_id,state_json,scene}`。 | `{seed?}`；seed 只作确定性抽签输入。 | §6.4-① |
| `POST /api/vn/step` | **A-RPC（SQL 内判定 + 原子写，方案B / TASK-0116）** | 判定已下沉到云端 SQL：`vn_step_atomic(...)` 按 `auth.uid()` 定 owner，从 `dialogue_turns` 读权威 fr，调用 `vn_speech_act_match`；未过 41004 / forbidden 41005 零 trace，通过后幂等占位 + 状态/trace 落库。经身份校验后 `authenticated` 可调（不再仅 service_role）。 | 契约 9 项证据；错误 41001–41006/41008/41009，41007 永不分配；`p_owner_id` 为 deprecated 占位，P3 传 NULL/''。 | §6.4-②、`docs/VN_SQL_RULES_MIGRATION.md` |
| `GET /api/vn/state` | A | `vn_runs.select('*').eq('owner_id',uid).eq('run_id',run_id).single()` + `vn_trace` count；出参投影 `_self_select` 保证跨 owner 读为 41008。 | `run_id`；`state_json` 含 5 必填键 + 双版本。 | §6.1 |
| `POST /api/vn/reset` | A-RPC | RPC `vn_reset(p_run_id)`：SECURITY DEFINER 按 `auth.uid()` 删本人 `vn_trace` + `vn_runs`；返回 `{run_id,deleted}`。 | `{run_id}`；不允许客户端 DELETE 表。 | §6.4-③ |
| `POST /api/vn/simulate-admin` | A-RPC | RPC `vn_simulate_admin(p_seed,p_ticks)`（别名 `/api/vn/simulate`）：检查 `users.role='admin'`，纯计算零 DB 写；非管理员 41008。 | `{seed?,ticks?}`；管理员会话。 | §6.4-④ |

## 3. 云数据库定义建议（19 核心表 + 5 模块表 + 2 VN 表）

通用规则：
- `INTEGER PRIMARY KEY AUTOINCREMENT` → `BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`；`INTEGER` 布尔 → `BOOLEAN`；时间/日期列保持 `TEXT`（前端兼容）；`REAL` → `DOUBLE PRECISION` / `NUMERIC`。
- 所有用户数据表新增 `owner_id TEXT NOT NULL DEFAULT auth.uid()`；**客户端不传**；shim 出参补 `user_id`。
- 用户表 RLS 策略命名统一：`_self_select` / `_self_insert` / `_self_update` / `_self_delete`，条件 `USING (owner_id = auth.uid())` + `WITH CHECK (owner_id = auth.uid())`。只读语料表策略名 `*_public_select`，`USING (true)`，仅 SELECT；写只走 service_role / 构建导入。
- `auth.uid()` 返回 text；`users.id` 保留 BIGINT 供旧 view 数字比较，二者由 `owner_id = id::text` 关联。

| # | 表 | 列（列名:类型〔默认/约束〕） | owner 隔离 / RLS 策略名 | 索引 |
|---|---|---|---|---|
| 1 | `users` | `id BIGINT IDENTITY PK`, `owner_id TEXT UNIQUE DEFAULT auth.uid()`, `username TEXT`, `cefr_level TEXT`, `target_level TEXT`, `xp INTEGER DEFAULT 0`, `streak_days INTEGER DEFAULT 0`, `last_active_date TEXT`, `created_at TEXT`, `email TEXT`, `password_hash TEXT`(遗留可空), `email_verified BOOLEAN DEFAULT false`, `family_id BIGINT REFERENCES families(family_id)`, `role TEXT DEFAULT 'user'`, `must_change_password BOOLEAN DEFAULT false`, `provider TEXT DEFAULT 'local'`, `openid TEXT`, `unionid TEXT`, `profile_initialized BOOLEAN DEFAULT false` | 是；`users_self_select/insert/update`，另 `users_family_member_select`（用 SECURITY DEFINER `my_family_id()` 避免递归） | `UNIQUE(email) WHERE email IS NOT NULL`, `UNIQUE(provider,openid) WHERE openid IS NOT NULL`, `idx_users_family(family_id)` |
| 2 | `scenes` | `id TEXT PK`, `title TEXT`, `description TEXT`, `emoji TEXT`, `color TEXT`, `cefr_level TEXT`, `sort_order INTEGER DEFAULT 0` | 否（public read）；`scenes_public_select` | `idx_scenes_order(sort_order,id)` |
| 3 | `dialogue_turns` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `scene_id TEXT`, `role TEXT`, `fr TEXT`, `cn TEXT`, `recast_of TEXT`, `explanation TEXT`, `is_correction BOOLEAN DEFAULT false`, `created_at TEXT`（NULL=种子开场白）, `is_preset BOOLEAN DEFAULT false`（新增，供种子行公开读） | 是；`dialogue_turns_self_select/insert/delete` + `dialogue_turns_preset_select USING(is_preset)` | `idx_dialogue_owner_scene(owner_id,scene_id,id)`, `idx_dialogue_owner_created(owner_id,created_at)` |
| 4 | `word_cards` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `word TEXT`, `meaning TEXT`, `pos TEXT`, `example TEXT`, `pronunciation TEXT`, `cefr_level TEXT`, `source_scene_id TEXT`, `created_at TEXT` | 是；`word_cards_self_select/insert/update/delete` | `UNIQUE(owner_id,word)`, `idx_cards_owner_created(owner_id,created_at DESC,id DESC)` |
| 5 | `review_logs` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `card_id BIGINT REFERENCES word_cards(id) ON DELETE CASCADE`, `repetitions INTEGER DEFAULT 0`, `ease_factor DOUBLE PRECISION DEFAULT 2.5`, `interval_days INTEGER DEFAULT 0`, `next_due TEXT`, `last_reviewed_at TEXT`, `total_reviews INTEGER DEFAULT 0` | 是；`review_logs_self_select/insert/update` | `UNIQUE(owner_id,card_id)`, `idx_review_card(card_id)`, `idx_review_owner_due(owner_id,next_due)` |
| 6 | `input_texts` | `id TEXT PK`, `title TEXT NOT NULL`, `format TEXT NOT NULL`, `cefr_level TEXT NOT NULL`, `topic TEXT NOT NULL`, `body_fr TEXT NOT NULL`, `body_cn TEXT NOT NULL`, `audio_url TEXT`, `audio_text TEXT`, `word_count INTEGER NOT NULL`, `sort_order INTEGER NOT NULL DEFAULT 0`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` | 否；`input_texts_public_select` | `idx_input_texts_level(cefr_level,sort_order,id)` |
| 7 | `input_lines` | `id BIGINT IDENTITY PK`, `text_id TEXT REFERENCES input_texts(id) ON DELETE CASCADE`, `seq INTEGER NOT NULL`, `speaker TEXT`, `fr TEXT NOT NULL`, `cn TEXT NOT NULL`, `audio_url TEXT` | 否；`input_lines_public_select` | `UNIQUE(text_id,seq)`, `idx_input_lines_text(text_id,seq)` |
| 8 | `input_words` | `id BIGINT IDENTITY PK`, `text_id TEXT REFERENCES input_texts(id) ON DELETE CASCADE`, `line_seq INTEGER`, `word TEXT NOT NULL`, `meaning TEXT NOT NULL`, `pos TEXT`, `cefr_level TEXT`, `example TEXT`, `pronunciation TEXT`, `word_card_id BIGINT` | 否（public read）；`input_words_public_select`；**`word_card_id` 只由 RPC `collect_input_words` 写** | `UNIQUE(text_id,word)`, `idx_input_words_text(text_id,line_seq,word)` |
| 9 | `reading_logs` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `text_id TEXT NOT NULL`, `cefr_level TEXT`, `title TEXT`, `created_at TEXT NOT NULL` | 是；`reading_logs_self_select/insert` | `UNIQUE(owner_id,text_id)`, `idx_reading_owner_created(owner_id,created_at)` |
| 10 | `attempts` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `kind TEXT CHECK(kind IN ('placement','exam'))`, `score INTEGER NOT NULL`, `detail_json TEXT NOT NULL`, `created_at TEXT NOT NULL` | 是；`attempts_self_select/insert`（禁 update/delete） | `idx_attempts_owner_kind(owner_id,kind,created_at DESC)`, `idx_attempts_kind(kind)` |
| 11 | `pronunciation_progress` | `owner_id TEXT DEFAULT auth.uid()`, `rule_id TEXT NOT NULL`, `stage TEXT CHECK(stage IN ('seen','learned','confident'))`, `practice_count INTEGER DEFAULT 0`, `last_practiced_at TEXT`, `self_assessed BOOLEAN DEFAULT false` | 是；`pronunciation_progress_self_select/insert/update` | `PK(owner_id,rule_id)`, `idx_pron_progress_owner_stage(owner_id,stage)` |
| 12 | `skill_events` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `skill TEXT NOT NULL`, `delta DOUBLE PRECISION NOT NULL`, `source TEXT NOT NULL`, `source_id TEXT`, `created_at TEXT NOT NULL` | 是；`skill_events_self_select/insert` | `idx_skill_events_owner(owner_id,skill,id)` |
| 13 | `skill_profile` | `owner_id TEXT DEFAULT auth.uid()`, `skill TEXT NOT NULL`, `level_estimate TEXT`, `score DOUBLE PRECISION DEFAULT 0`, `prev_score DOUBLE PRECISION`, `trend TEXT DEFAULT 'flat'`, `updated_at TEXT` | 是；`skill_profile_self_select/insert/update` | `PK(owner_id,skill)` |
| 14 | `achievements` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `code TEXT NOT NULL`, `earned_at TEXT NOT NULL` | 是；`achievements_self_select/insert` | `UNIQUE(owner_id,code)`, `idx_achievements_owner(owner_id,earned_at)` |
| 15 | `feedback` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `category TEXT NOT NULL`, `content TEXT NOT NULL`, `contact TEXT`, `created_at TEXT NOT NULL` | 是；`feedback_self_select/insert` | `idx_feedback_owner_created(owner_id,created_at)`, `idx_feedback_category(category)` |
| 16 | `families` | `family_id BIGINT IDENTITY PK`, `name TEXT NOT NULL`, `invite_code TEXT NOT NULL UNIQUE`, `created_by TEXT DEFAULT auth.uid()`, `created_at TEXT NOT NULL` | 共享（非单行 owner）；`families_member_select USING(created_by=auth.uid() OR EXISTS(SELECT 1 FROM users u WHERE u.id=auth.uid() AND u.family_id=families.family_id))`, `families_creator_insert` | `UNIQUE(invite_code)`, `idx_families_created_by(created_by)` |
| 17 | `sessions` | `token_hash TEXT PK`, `owner_id TEXT DEFAULT auth.uid()`, `created_at TEXT NOT NULL`, `expires_at TEXT NOT NULL`, `last_seen_at TEXT` | 是（遗留）；云 OTP 后建议 service-role only，保留 `sessions_self_select/delete` 仅兼容迁移 | `idx_sessions_owner(owner_id)`, `idx_sessions_exp(expires_at)` |
| 18 | `auth_tokens` | `token_hash TEXT PK`, `owner_id TEXT DEFAULT auth.uid()`, `type TEXT CHECK(type IN ('email_verify','password_reset'))`, `expires_at TEXT NOT NULL`, `used_at TEXT`, `created_at TEXT NOT NULL` | 是（遗留）；云 OTP 后仅 service-role，可不开客户端策略 | `idx_authtokens_owner(owner_id,type)` |
| 19 | `invited_emails`（新增） | `email TEXT PK`, `invited_by TEXT`, `note TEXT`, `created_at TEXT NOT NULL` | **客户端不可读写**：启用 RLS 但不给 anon/authenticated 任何 SELECT/INSERT/UPDATE/DELETE 策略；仅 service_role 维护。RPC `is_invited(p_email text) RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=public AS $$ SELECT EXISTS(SELECT 1 FROM invited_emails WHERE lower(email)=lower(p_email)) $$;` `REVOKE ALL FROM PUBLIC, anon; GRANT EXECUTE TO authenticated;` | PK(email) |

模块自建 5 表（同样纳入迁移，策略名沿用 `_self_*`）：

| 表 | 列（列名:类型〔默认/约束〕） | owner / RLS | 索引 |
|---|---|---|---|
| `grammar_error_log` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `tag TEXT NOT NULL`, `scene_id TEXT`, `user_text TEXT`, `recast_text TEXT`, `source TEXT`, `created_at TEXT NOT NULL` | 是；`grammar_error_log_self_select/insert` | `idx_grammar_owner_tag(owner_id,tag,created_at DESC)` |
| `xp_events` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `day TEXT NOT NULL`, `source TEXT NOT NULL`, `amount INTEGER NOT NULL`, `detail TEXT`, `created_at TEXT NOT NULL` | 是；`xp_events_self_select/insert` | `idx_xp_owner_day(owner_id,day)`, `idx_xp_owner_source(owner_id,source,day)` |
| `listening_logs` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `text_id TEXT NOT NULL`, `seq INTEGER NOT NULL`, `mode TEXT DEFAULT 'dictation'`, `typed TEXT`, `correct BOOLEAN DEFAULT false`, `created_at TEXT NOT NULL` | 是；`listening_logs_self_select/insert` | `idx_listening_owner_text_seq(owner_id,text_id,seq)` |
| `pron_score_logs` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `content INTEGER`, `fluency INTEGER`, `stability INTEGER`, `overall INTEGER`, `band TEXT`, `timings_json TEXT NOT NULL`（纯 `[{start,end}]`）, `target_word_count INTEGER`, `created_at TEXT NOT NULL` | 是；`pron_score_logs_self_select/insert`；隐私红线不变（禁列词文本/音频/转写） | `idx_pron_score_owner(owner_id,created_at)` |
| `speaking_reports` | `id BIGINT IDENTITY PK`, `owner_id TEXT DEFAULT auth.uid()`, `overall_score DOUBLE PRECISION`, `cefr_ref TEXT`, `dimensions_json TEXT NOT NULL`, `created_at TEXT NOT NULL` | 是；`speaking_reports_self_select/insert` | `idx_speaking_reports_owner(owner_id,created_at DESC)` |

VN P4 新增 2 表（TASK-0114；**只给 authenticated SELECT**，禁客户端 UPDATE affinity/state_json）：

| 表 | 列（列名:类型〔默认/约束〕） | owner / RLS 策略名 | 索引 |
|---|---|---|---|
| `vn_runs` | `run_id UUID PK DEFAULT gen_random_uuid()`, `owner_id TEXT NOT NULL DEFAULT auth.uid()`, `seed BIGINT DEFAULT 0`, `status TEXT DEFAULT 'running'`, `step_no INTEGER DEFAULT 0`, `content_version TEXT NOT NULL`, `affinity_config_version TEXT NOT NULL`, `state_json JSONB NOT NULL`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` | 是；`vn_runs_self_select USING(owner_id=auth.uid())`；**无 INSERT/UPDATE/DELETE 客户端策略**，写入只经 RPC | `idx_vn_runs_user(owner_id,created_at)` |
| `vn_trace` | `id BIGINT IDENTITY PK`, `run_id UUID NOT NULL REFERENCES vn_runs(run_id) ON DELETE CASCADE`, `owner_id TEXT NOT NULL DEFAULT auth.uid()`, `step_no INTEGER NOT NULL`, `event_id TEXT`, `choice_id TEXT`, `dialogue_turn_ids JSONB DEFAULT '[]'`, `idempotency_key TEXT`, `content_version TEXT NOT NULL`, `affinity_config_version TEXT NOT NULL`, `state_json JSONB NOT NULL`, `response_json JSONB DEFAULT '{}'`, `status TEXT DEFAULT 'ok'`, `created_at TEXT NOT NULL` | 是；`vn_trace_self_select USING(owner_id=auth.uid())`；**同样禁客户端写**，`UNIQUE(run_id,idempotency_key)` 首次快照幂等 | `UNIQUE(run_id,idempotency_key)`, `UNIQUE(run_id,step_no)`, `idx_vn_trace_user(owner_id,run_id,step_no)` |

> 本地 DDL 与之同源：`backend/db.py:_VN_DDL` 的 `user_id INTEGER` ↔ 云 `owner_id TEXT DEFAULT auth.uid()`；`state_json/response_json` 本地 TEXT(JSON 串) ↔ 云 JSONB；其余列一一对应。三副本 db.py 的同名块逐字一致，云 shim 区（`calculate_skill_profile` / `calculate_achievements`）未触碰。

## 4. 静态语料（scenes / input_* / 试题 / 语法卡）迁移策略

保持接口不变有两条路，**推荐混合方案**：

1. **需要跨表查询或状态回填的语料 → 上云只读表**（`scenes`, `input_texts`, `input_lines`, `input_words`）。
   - 由 `content_pipeline` / `seed_input.load_input_corpus()`（`app.py:131`）在发布流水线中幂等导入：先 delete 再 insert（用 `ON CONFLICT DO UPDATE`），service_role 写，客户端 `*_public_select` 只读。
   - `input_words.word_card_id` 是唯一会被用户动作回填的“语料列”，必须走 RPC `collect_input_words`，否则破坏 `reading.js:177,202` 的“已收词”状态。
   - 音频清单（`audio_ready/v1/v2`）改成随包 `audio_manifest.json`（或对象存储前缀扫描结果），替代 `_audio_flags` 的本地磁盘 `is_file()`（`listen.py:92-105`）。
2. **纯静态、不写 DB 的卡库/题库 → 构建期生成前端静态模块**。
   - 数据源：`data/input/{assessment_questions.json,exam_papers.json,grammar_cards.json,pronunciation_rules.json,pron_coach_focus.json}`、`backend/common.py:21 ROADMAP_DEFS`、`db.py:25 FEEDBACK_CATEGORIES`。
   - 构建脚本只导出**公开视图**：`assessment.public_questions`（隐藏 `answer_idx`/`explanation_zh`，`assessment.py:117`）、`exam.get_public_paper`/`list_papers` 白名单（`exam.py:223`）、`grammar.card_public`、`pronunciation.list_rules/get_rule`、`pron_coach` 句池与标签。
   - 生成 `frontend/js/generated/static-data.js`（ES module），`api.js` 根据 path 从内存对象返回，**不新增表、不改 views**，且隐藏答案永不进入前端包。
   - 审校台 `content_pipeline/review_store` 仍是 `texts.json` 的唯一写入口；导入云表应在其 `approve/reject/veto` 后触发，保证“审校通过 → 云语料更新”单一方向。若短期不做自动同步，则保留内容审校台后端端点（B），云只读表由人工发布导入。
3. **种子开场白**：`dialogue_turns.created_at IS NULL` 行迁到同一张表并加 `is_preset=true`/`owner_id='seed'`，用 `dialogue_turns_preset_select` 放行；`/api/scenes/{id}` 仍由后端 service-role 合并返回，避免把用户 RLS 和种子混在一起。

## 5. shim 风险点与必须保留后端

### 5.1 风险点（按优先级）

1. **前端持有隐式“服务端规则”导致漂移**：`srs.schedule`、`cat_evaluate`、`assessment.grade`、推荐打分、`pick_blank_indices`、`gamify.level_for_xp`、成就阈值。本文把计算留在 B，shim 只搬运数据；若改到前端，必须加影子测试比对旧输出。
2. **听力挖空泄题**：`/api/listen/texts/{id}` 若直接返回 `input_lines.fr`，答案全露；shim 必须按当日 salt 复算 mask（§2.4），否则该端点必须退化为 B。
3. **多表写非原子**：`/api/cards/{id}/review`、`/api/chat`、`/api/exam/submit`、`collect`、`complete` 都跨 2~4 张表。用 A-RPC/后端返回写入指令，不能让 shim 连续 `await` 多次裸写；中途失败会出现卡片有、复习记录无等脏数据。
4. **`input_words.word_card_id` 无法由客户端写**：公开只读表 + RPC 是唯一可行路径；遗漏会回归“重复收藏”。
5. **RLS 递归 / 家庭可见性**：`families` ↔ `users.family_id` 互相引用，策略里直接子查询会递归；引入 SECURITY DEFINER `my_family_id()` 并固定 `search_path`。
6. **身份映射**：`auth.uid()` 是 text，旧 view 用数值 `user_id`（如 `families/switch` 传 `Number(uid)`）；shim 需统一 `Number(owner_id)`，否则 `state.profile.id === uid` 之类的比较会失败。
7. **布尔/主键序列化**：PostgREST 的 BIGINT 可能是 string，BOOLEAN 是 true/false；旧 views 有的直接 `===1`/`==null`，必须逐字段转换（尤其 `is_correction`、`self_assessed`、`correct`、`word_card_id`）。
8. **种子行可见性**：`created_at IS NULL` 与 `is_preset` 两套标记要同步；`DELETE /api/chat/history` 必须保留种子行。
9. **隐藏答案与静态包**：构建期投影脚本必须 fail-fast（检测到 `answer_idx`/`rubric_zh` 出现在公开包则中断），否则考级/定级作弊。
10. **音频与 SW 缓存**：`sw.js:9-10` 明确不缓存 `/api/tts`、`/api/listen/line-audio/`、`/api/asr/`；上静态音频后需同步更新规则，否则旧 service worker 会缓存新音频。
11. **限流与邮箱枚举**：云 auth 的 OTP 发送频率、`is_invited` 只授 authenticated；未登录阶段不能暴露“邮箱是否在白名单”。
12. **后端 B 端点不再有可信会话**：`deps.current_user_id`/`current_uid` 依赖 cookie（`deps.py:16-22`、`common.py:132`）；上云后 B 端点应改为只接收“计算所需数据 + JWT 校验 uid”，不得再信任 body 里的 `user_id` 做越权写。
13. **错误契约**：云 SDK 抛错结构不同于 `{code,message}`；shim 必须归一化，否则 views 的 `if(data==null) return` 与离线降级（`chat.js:343-347`、`review.js:34-37`）会失效。
14. **`api.js` 之外的调用点**：`auth.js` 的 `authFetch`、`review.html` 的直连 fetch、`audio.js/exam.js/miccheck.js/shadow.js/pron_coach.js` 的 multipart fetch、`listen.js:196` 的音频 URL 都不经过 `apiRequest`，必须逐点处理，不能只改 `api.js`。

### 5.2 必须保留 Python 后端的端点清单

- **B（无状态计算/判分/推荐/聚合）**：`GET /api/health`, `GET /api/scenes/recommend`, `GET /api/scenes/{scene_id}`, `POST /api/cards/{id}/review`, `GET /api/profile/skills`, `GET /api/achievements`, `GET /api/today`, `GET /api/input/recommend`, `GET /api/listen/recommend`, `POST /api/listen/answer`, `POST /api/listen/finish`, `POST /api/assessment/submit`, `POST /api/assessment/adaptive/step`, `GET /api/pron-coach/sentences`, `GET /api/speaking/report`, `POST /api/families/switch`（特权会话）。
- **C（AI 调用 + 后端后处理）**：`POST /api/chat`（`ai.recast` 校验/词卡/语法画像）、`POST /api/translate`（`_parse_translation_content`）、`POST /api/exam/submit`（隐藏答案 + rubric 校验）。
- **D（语音/音频）**：`GET /api/asr/status`, `POST /api/asr/transcribe`, `GET /api/tts`, `POST /api/pron-coach/evaluate`, `GET /api/listen/line-audio/{text_id}/{seq}`, `GET /api/content/audio/{text_id}/{seq}`。
- **内容工厂内部工具**：`GET /api/content/review/queue`, `POST /api/content/review/{approve,reject,approve-all,veto}`。
- **认证相关临时保留**：`GET /api/auth/verify`（跳转页）、`POST /api/auth/{register,login,logout,email/resend,password/forgot,password/reset,password/change}` 的兼容壳；完全切到 `cloud.auth` + `is_invited` 后可下线，旧 `sessions/auth_tokens` 只需做历史数据迁移。

> 实施建议顺序：① 建云表 + RLS/RPC（含 `invited_emails`）；② 静态数据导出与公开投影校验；③ `api.js` A 路由 shim；④ B 端点改造成“收数据不收 uid”的无状态服务；⑤ C 云 LLM + 后端后处理；⑥ D 语音保持；⑦ 灰度比对旧接口响应体（重点 `/api/review/due`、`/api/profile`、`/api/today`、`/api/chat`、`/api/listen/texts/{id}`）。

## 6. VN P4 云 schema / RLS / RPC（TASK-0114 落文档，TASK-0115 已云端执行）

> **2026-12-08：下列 SQL 已在 `wbapp_Axofthq5Vhewj6RD0IncyL` 云端逐条执行并核验通过**（20 条全部成功，PG 17.11；执行记录见 `docs/VN_CLOUD_SQL_EXEC.md`）。执行顺序为 §6.1 → §6.3 → §6.2（原排版顺序有误，GRANT 要求函数先存在）。
> 下列 SQL 与本地 `backend/db.py:_VN_DDL` / `routers/vn.py` 同源；契约唯一真相 `docs/VN_P4_CONTRACT.md`。

### 6.1 建表 + RLS（禁客户端 UPDATE affinity/state）

```sql
CREATE TABLE IF NOT EXISTS vn_runs (
  run_id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id                text NOT NULL DEFAULT auth.uid(),
  seed                    bigint NOT NULL DEFAULT 0,
  status                  text NOT NULL DEFAULT 'running',
  step_no                 integer NOT NULL DEFAULT 0,
  content_version         text NOT NULL,
  affinity_config_version text NOT NULL,
  state_json              jsonb NOT NULL,
  created_at              text NOT NULL,
  updated_at              text NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_vn_runs_user ON vn_runs (owner_id, created_at);
ALTER TABLE vn_runs ENABLE ROW LEVEL SECURITY;
-- 只放行本人读；不给 authenticated INSERT/UPDATE/DELETE（写入仅 RPC）
CREATE POLICY vn_runs_self_select ON vn_runs
  FOR SELECT TO authenticated USING (owner_id = auth.uid());

CREATE TABLE IF NOT EXISTS vn_trace (
  id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_id                  uuid NOT NULL REFERENCES vn_runs(run_id) ON DELETE CASCADE,
  owner_id                text NOT NULL DEFAULT auth.uid(),
  step_no                 integer NOT NULL,
  event_id                text,
  choice_id               text,
  dialogue_turn_ids       jsonb NOT NULL DEFAULT '[]'::jsonb,
  idempotency_key         text,
  content_version         text NOT NULL,
  affinity_config_version text NOT NULL,
  state_json              jsonb NOT NULL,
  response_json           jsonb NOT NULL DEFAULT '{}'::jsonb,
  status                  text NOT NULL DEFAULT 'ok',
  created_at              text NOT NULL,
  UNIQUE (run_id, idempotency_key),
  UNIQUE (run_id, step_no)
);
CREATE INDEX IF NOT EXISTS idx_vn_trace_user ON vn_trace (owner_id, run_id, step_no);
ALTER TABLE vn_trace ENABLE ROW LEVEL SECURITY;
CREATE POLICY vn_trace_self_select ON vn_trace
  FOR SELECT TO authenticated USING (owner_id = auth.uid());
-- 注意：vn_trace 承载幂等首次快照；客户端 UPDATE response_json/state_json 一律拒绝。
```

### 6.2 权限模板（所有 RPC 通用）

```sql
REVOKE ALL ON FUNCTION vn_start(bigint,text,text,jsonb) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text) FROM PUBLIC, anon, service_role;
REVOKE ALL ON FUNCTION vn_reset(uuid) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION vn_simulate_admin(text,integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION vn_start(bigint,text,text,jsonb) TO authenticated;
-- TASK-0116 方案B：判定已在 SQL 内完成，authenticated 经 auth.uid() 校验后可调；
-- p_owner_id 为 deprecated 占位，owner 一律取 auth.uid()（非空伪造值仍返回 41008）
GRANT EXECUTE ON FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text) TO authenticated;
GRANT EXECUTE ON FUNCTION vn_reset(uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION vn_simulate_admin(text,integer) TO authenticated;
```

### 6.3 四个 RPC（SECURITY DEFINER + SET search_path=public + auth.uid() 定位）

```sql
-- ① vn_start：建存档，owner 由 auth.uid() 落库（客户端不传 owner_id）
CREATE OR REPLACE FUNCTION vn_start(
  p_seed bigint, p_content_version text, p_affinity_config_version text, p_state_json jsonb
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
DECLARE v_run uuid;
BEGIN
  IF auth.uid() IS NULL THEN
    RAISE EXCEPTION '41008';
  END IF;
  INSERT INTO vn_runs (owner_id, seed, status, step_no, content_version,
                       affinity_config_version, state_json, created_at, updated_at)
  VALUES (auth.uid(), p_seed, 'running', 0, p_content_version,
          p_affinity_config_version, p_state_json,
          to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
          to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'))
  RETURNING run_id INTO v_run;
  RETURN v_run;
END $$;

-- ② vn_step_atomic：唯一写入口（方案B 改造见 docs/VN_SQL_RULES_MIGRATION.md）。
--    p_owner_id 为 deprecated 占位：owner 一律由 auth.uid() 决定；空占位忽略，
--    非空值与 auth.uid() 不一致 → 41008（QA 4.6）。
CREATE OR REPLACE FUNCTION vn_step_atomic(
  p_run_id uuid, p_owner_id text, p_idempotency_key text, p_step_no integer,
  p_content_version text, p_affinity_config_version text,
  p_event_id text, p_state_json jsonb, p_response_json jsonb,
  p_dialogue_turn_ids jsonb, p_choice_id text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
DECLARE v_run vn_runs%ROWTYPE; v_first jsonb; v_claimed integer;
BEGIN
  IF auth.uid() IS NOT NULL AND auth.uid() <> p_owner_id THEN
    RETURN jsonb_build_object('code',41008,'message','无权访问这份存档');
  END IF;
  SELECT * INTO v_run FROM vn_runs WHERE run_id = p_run_id AND owner_id = p_owner_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN jsonb_build_object('code',41008,'message','无权访问这份存档');
  END IF;
  -- 双版本
  IF v_run.content_version <> p_content_version
     OR v_run.affinity_config_version <> p_affinity_config_version THEN
    RETURN jsonb_build_object('code',41002,'message','双版本不符');
  END IF;
  -- 幂等重放：严格 {**first, replayed:true}，不二次结算
  SELECT response_json INTO v_first FROM vn_trace
   WHERE run_id = p_run_id AND idempotency_key = p_idempotency_key;
  IF FOUND THEN
    RETURN v_first || jsonb_build_object('replayed', true);
  END IF;
  -- 跳步
  IF p_step_no <> v_run.step_no + 1 THEN
    RETURN jsonb_build_object('code',41001,'message','步号跳步');
  END IF;
  -- 轮次跨 run 复用防重（41009）；语言证据判定在 Python 规则层完成
  IF EXISTS (
    SELECT 1 FROM vn_trace t,
         jsonb_array_elements_text(t.dialogue_turn_ids) AS old_id,
         jsonb_array_elements_text(p_dialogue_turn_ids) AS new_id
    WHERE t.owner_id = p_owner_id
      AND t.run_id <> p_run_id
      AND old_id.value = new_id.value
  ) THEN
    RETURN jsonb_build_object('code',41009,'message','对话轮已消费');
  END IF;
  -- 原子占位：唯一键冲突即重放首个快照
  INSERT INTO vn_trace (run_id, owner_id, step_no, event_id, choice_id,
                        dialogue_turn_ids, idempotency_key, content_version,
                        affinity_config_version, state_json, response_json, created_at, status)
  VALUES (p_run_id, p_owner_id, p_step_no, p_event_id, p_choice_id,
          p_dialogue_turn_ids, p_idempotency_key, p_content_version,
          p_affinity_config_version, p_state_json, p_response_json,
          to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'), 'ok')
  ON CONFLICT (run_id, idempotency_key) DO NOTHING
  RETURNING step_no INTO v_claimed;
  IF v_claimed IS NULL THEN
    SELECT response_json INTO v_first FROM vn_trace
     WHERE run_id = p_run_id AND idempotency_key = p_idempotency_key;
    RETURN COALESCE(v_first, '{}'::jsonb) || jsonb_build_object('replayed', true);
  END IF;
  UPDATE vn_runs SET state_json = p_state_json, step_no = p_step_no,
         updated_at = to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')
   WHERE run_id = p_run_id AND owner_id = p_owner_id;
  RETURN p_response_json;
END $$;

-- ③ vn_reset：按 auth.uid() 只删自己的存档（客户端无 DELETE 策略）
CREATE OR REPLACE FUNCTION vn_reset(p_run_id uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
DECLARE v_deleted integer;
BEGIN
  DELETE FROM vn_trace WHERE run_id = p_run_id AND owner_id = auth.uid();
  DELETE FROM vn_runs  WHERE run_id = p_run_id AND owner_id = auth.uid();
  GET DIAGNOSTICS v_deleted = ROW_COUNT;
  RETURN jsonb_build_object('run_id', p_run_id, 'deleted', v_deleted > 0);
END $$;

-- ④ vn_simulate_admin：管理员授权门；确定性模拟本体在 Python 纯引擎（零 DB 写）
CREATE OR REPLACE FUNCTION vn_simulate_admin(p_seed text, p_ticks integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM users WHERE owner_id = auth.uid() AND role = 'admin') THEN
    RETURN jsonb_build_object('code',41008,'message','管理员限定');
  END IF;
  RETURN jsonb_build_object('code',0,'seed',p_seed,
                            'ticks',least(greatest(coalesce(p_ticks,20),0),365));
END $$;
```

> 落地注意：① TASK-0116 起 `vn_step_atomic` 的判定在 SQL 内完成（`vn_speech_act_match`），
> 文本来自 `dialogue_turns`、pattern 来自冻结目录，客户端即使能调 RPC 也不能自报 `passed`；
> ② `41007` 是保留位，SQL 与 Python 均不得返回；③ 任何 schema / flag 变更必须同步升
> `affinity_config_version`。
