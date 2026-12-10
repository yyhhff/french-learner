# VN S9 真机验收 Runbook（TASK-0115 / TASK-0116）

> 用途：给用户在真浏览器按项执行；curl 不能替代真机。  
> 链接：https://yaya-french.app.workbuddy.host/?sharecode=DDDL37CYWW  
> 纪律：失败时只记录 **URL path + 状态码 + 错误 code**，不要贴完整 token / cookie。  
> 标记：`[ ]` 待执行 / `[x]` 用户签收 / `[!]` 失败需取证 / `[~]` 受条件限制。

## 0. 线上预检（主理人 2026-12-09 14:35 GMT+8 已做）

| 项 | 结果 |
|---|---|
| `index.html` / `login.html` / `sw.js` | HTTP 200 |
| `js/main.js?v=8` / `js/cloud.js?v=8` / `js/cloud-login.js?v=8` | HTTP 200 |
| `js/api.js` / `js/vn_engine.js` / `js/views/vn.js` | HTTP 200 |
| Service Worker | `yaya-cache-v8`，`SHELL_CORE` 与白名单含 `/js/vn_engine.js`、`/js/views/vn.js` |
| 页面入口 | 顶部「🎬 剧情模式」tab；移动端抽屉同名入口 |

> 若页面行为与本文不符，先关掉页面重新打开；仍不符按一次 `Ctrl+Shift+R`，确认不是旧 SW 缓存。

## 1. 通用观察方法

1. 用**无痕窗口**打开链接，避免旧 localStorage / SW 干扰。
2. F12 → Network → 勾选 **Preserve log**，按步骤观察请求。
3. 关键请求形态：
   - 登录：`.../.cloud/auth/v1/...`、`.../database/rest/rpc/is_invited`
   - 开局：`.../database/rest/rpc/vn_start`
   - 推进：`.../database/rest/rpc/vn_step_atomic`（**不应**出现后端 `/api/vn/step` 请求）
   - 读档：`.../database/rest/rpc/vn_state` 或对应 REST 读（由 shim 转换）
4. 结果卡片显示 `第 N 步 / 好感变化 / 等级变化 / flags / XP（只读）`。

---

## 2. 八项真机清单

### 4.1 [ ] 邮箱收码登录

- 步骤：打开链接 → 输入 `iayuhg@qq.com` → 收新验证码 → 填入 → 登录。
- 预期：进入应用；`is_invited` 请求 **200 true**；不再出现 `invalid_grant`。
- 证据：Network 截图（path + 200）+ 已进入主界面。
- 停止条件：任一 401 / 循环跳转 → 记录 path 与错误 code，停止后续。

### 4.2 [ ] start → step → state 闭环

- 步骤：
  1. 点「🎬 剧情模式」。
  2. 在「可选的种子」填 `vn-selfcheck-1`（或留空）→ 点「开始新的一局」。
  3. 页面显示 `本局 <uuid> · 第 0 步` 与当前幕。
  4. 按下方速查表输入一句法语 → 点「记录这句」→ 再点「推进剧情（N/N 轮）」。
  5. 点「刷新存档」。
- 预期：
  - Network 出现 `vn_start` 200、`vn_step_atomic` 200；**无** `/api/vn/step` 后端请求。
  - 结果卡片显示 `第 1 步`、`replayed=false`（首步不显示幂等标记也正常）。
  - 「刷新存档」后 step_no 仍为 1，trace/状态一致；无 41007。
- 证据：结果卡片截图 + Network 两条 RPC 的 path/状态码。
- 停止条件：出现 41007 / 版本不一致告警 → 停止，按提示「重置并新开」。

### 4.3 [~] 跨 owner 41008

- 步骤：需要**第二个已受邀邮箱**登录，用 B 的会话尝试读/写 A 的 `run_id`。
- 预期：两者都返回 `41008` 或权限拒绝；A 的数据不变。
- 证据：B 账号的错误 code 截图。
- 若没有第二个可用邮箱：本项标 `[~]`，我改用云端只读 SQL 做等价 owner 门核验，并明确标注“非真机”。

### 4.4 [ ] 幂等重放

- 步骤：在成功 step 后，等 1 秒，再点一次「推进剧情」（同一 run / 同一 idempotency_key）。
- 预期：第二次结果卡片显示「幂等重放 · 未重复结算」；`vn_trace` 只 +1。
- 证据：两次结果卡片对比截图。
- 停止条件：第二次又产生新的好感/等级变化 → FAIL，立即记录。

### 4.5 [~] 41006 同意双闸

- 步骤：在自然剧情中若出现「同意句」选择区，分别测试：
  - 池内同意句 + 正确 `agree_text_id` → 应通过；
  - 不选 / 自由文本同意 → 应 `41006`，原因写明 `phase_gate_unmet / privacy_scope_blocked / level_insufficient`。
- 预期：`41007` 永不出现。
- 说明：自然剧情未必稳定走到 L2→L3 临界；若 UI 未出现同意区，本项标 `[~]`，由我在你确认后用受控 SQL 构造临界存档，不冒充真机。

### 4.6 [ ] authenticated 直调被授权 / 伪造 owner 被拒

- 步骤：成功登录后走 4.2 的 step，即为有效 authenticated 直调；再尝试把 `run_id` 换成 4.3 中他人 run（如具备 B 账号）。
- 预期：自己的 run 正常推进；他人 run 被 `41008` 拒绝。
- 证据：同 4.2 / 4.3。

### 4.7 [ ] 匿名 / 伪造身份闸门

- 步骤：无登录状态（或未登录窗口）直接访问剧情页并尝试推进；有登录态后伪造 owner（同 4.6）。
- 预期：匿名不可写；有效 token 只能写自己的 run。
- 证据：匿名失败截图；登录态成功截图。
- 注：本项与 4.3/4.6 共用证据，不重复造数据。

### 4.8 [ ] 零 xp_events 写入

- 步骤：你完成 4.2 的成功 step 后告诉我；我用云端只读 SQL 查 step 前后 `xp_events` 行数。
- 预期：行数不变；结果卡片 `XP（只读）` ≤ 12，且仅展示。
- 证据：我的只读 SQL 结果 + 你的结果卡片截图。

---

## 3. 法语证据速查表（按页面显示的当前幕选一句）

> 归一化会去重音和标点，打字可以不带重音；避免禁语。

| 当前幕（event_id） | 可直接输入的一句 |
|---|---|
| `boulangerie_pain` | `Je voudrais une baguette, s'il vous plaît.` |
| `premier_cafe` | `Je voudrais un café, s'il vous plaît.` |
| `ou_est_metro` | `Excusez-moi, où est la station de métro ?` |
| `doctor_headache` | `J'ai mal à la tête depuis hier.` |
| `bibliotheque` | 带上复习页的到期词：`J'aime bien le calme, <到期词>.` |
| `ines_tu_shift` | `On se tutoie ?` |
| `nuit_deadline` | `Bien sûr, je peux t'aider. Je crois en toi.` |
| `marche_aux_puces` | `Trop cher, je te donne dix euros.` |
| `titre_de_sejour` | `Je voudrais renouveler mon titre de séjour. Voici mon passeport.` |
| `premier_kilometre` | `D'accord, on y va. Je vais courir un kilomètre.` |
| `mot_sur_papier` | `Silence, c'est doux et calme.` |
| `elle_ne_regarde_pas` | `Je ne plaisante pas, je parle sérieusement.` |

> 若某句被判失败，先看页面显示的`表达方式`与`需要发言 N 轮`，换一句包含该组短语的法语；不要用中文或纯点击跳过——这是「法语唯一钥匙」红线。

## 4. 已知边界（不判 FAIL）

- 当前 `run_id` 只存在页面内存态；**整页刷新不会自动恢复上一局**，需要用页面内「刷新存档」按钮读回。若希望跨刷新自动恢复，属后续需求，另立任务。
- 4.3 / 4.5 依赖第二邮箱或临界存档；条件不满足时标 `[~]`，不得写成真机通过。

## 5. AI 浏览器真机记录（2026-12-09 15:31-15:5x，TASK-0121）

> 用户授权 AI 起浏览器会话，仅提供验证码；以下为真实 Chromium 会话取证，标注 `[~]` 表示待用户签收。

| 项 | 状态 | 证据 / 结论 |
|---|---|---|
| 4.1 邮箱收码登录 | `[~]` | 新码 142665 登录成功，进入主界面；`is_invited` 200 true；无 `invalid_grant`。连续 reload 两次 URL 稳定。 |
| 4.2 start → step → state | `[~]` | `POST .../rpc/vn_start` 200；修正前端参数后 `POST .../rpc/vn_step_atomic` 200 `code=0 / step_no=1`；**无** `/api/vn/step` 后端请求。结果卡片：第 1 步、好感 anais 0→2、等级 0→1、flags `bought_bread`、XP（只读）3、成就 `pain_chaud`。 |
| 4.3 跨 owner 41008 | `[x]` | TASK-0131 真机：B 账号（2273508857@qq.com）验码登录后，读 A_run（dab83e8…）被隔离（blocked=true），写 A_run 返回 `41008 无权访问这份存档`；A 数据不变。证据脚本 `tests/e2e/vn_gates_b.sh`。 |
| 4.4 幂等重放 | `[~]` | 同 `run_id` / 同 `idempotency_key` / 同 turn 重放，返回 `replayed=true`、`code=0`、`flags` 与 XP 不变；`vn_trace` 仍 1 行。 |
| 4.5 41006 同意双闸 | `[~]` | 自然剧情未走到临界，未构造受控存档；不冒充通过。 |
| 4.6 authenticated 直调 / 伪造 owner | `[~]` | 有效会话直调 RPC 成功；伪造 owner 需 B 账号，条件不足。 |
| 4.7 匿名 / 伪造身份闸门 | `[x]` | TASK-0131 真机：未登录状态直调 `vn_step_atomic` 被拒（`DATABASE_42501 permission denied for function`，SQL 层强拒绝）；伪造 owner（B 写 A_run）返回 41008。证据脚本 `tests/e2e/vn_gates_anon.sh` / `vn_gates_b.sh`。B 自身 run 推进（code=0）与 TASK-0125 enforce 闭环等价，已真机通过。 |
| 4.8 零 xp_events | `[~]` | 推进后 `xp_events` 查询 0 行；结果卡片 XP 3 仅展示。 |

### 5.1 真机暴露的五个前端缺陷（已修源码，本地回归通过）

1. `store.js` 的 `state` 是模块作用域，`vn.js` 读 `window.state` 却从未挂载 → 剧情页空白。`main.js` 已补 `window.state = state`。
2. BOOL 列（如 `is_correction`、`profile_initialized`）实际是 INTEGER，SDK 送 boolean 触发 `DATABASE_22P02 invalid input syntax for integer: "false"` → `api.js` 写入前统一转 0/1。
3. `vnStep` 送的是「已完成步号」，RPC 要求 `step_no = 当前 + 1` → 41001 步号跳步；已改为 `+1`。
4. `p_event_id` 送空串，被 RPC 判非法 choice → 41001；已改取 `user_text_evidence.pattern_id`。
5. `selectRows` 调用 SDK 不存在的 `.count('exact')` → 「刷新存档」TypeError；已改独立 id 查询统计。`users` 行缺失亦已由 `ensureUserRow()` 首登自举。

> 源码已升 SW v10、所有 `?v=10`，Node 180/180、Python unittest 28/28。**因发布需当轮明确同意，以上改动尚未同步到线上链接**；用户确认后再发布并按本 Runbook 复验。

