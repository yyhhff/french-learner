# TASK-0118 验证用例集（invalid_grant 旧会话续期根治）

> 编写：严守真（quality-lead） · 性质：**只读分析产出的验证用例，不含产品代码改动、不改测试代码、不改任务看板**
> 适用对象：engineering-lead 本轮修复（验码成功改用 verifyOtp 返回的 session / boot 清残留会话 / 双镜像同步 / 行为级单测）完成后的验收。
> 发布签字由主理人人工审批（**advisory 质量门**）：本文给判定，不放行。
> 判定口径：每条用例给「目的 / 命令·步骤 / 预期 / 失败含义」；**真机项集中在 §4，严禁用 curl 结果冒充真机**。
> 编写时源码状态：工程成员正**并行修改** `cloud-login.js`（`boot()` 的 getSession 抛错清理分支已落地，验码段二次 `getSession()` 尚在改），故 §3 静态门禁以**修复完成态**为准，当前短时不符属正常，不是现存缺陷清单。

---

## 0. 前置与约定

### 0.1 路径与变量

- 测试根目录：`D:/code/tool_box/tools/french-learner/deploy_workbuddy`（两条 `node --test` 命令均在此目录执行）
- 双镜像：`js/cloud-login.js` ↔ `frontend/js/cloud-login.js`，`js/cloud.js` ↔ `frontend/js/cloud.js`
- 双测试目录：`tests/*.test.mjs` 与 `frontend/tests/*.test.mjs`（各需 diff 为空）
- 线上变量（占位，敏感值由执行者本人填入，**不落真实值**）：

```bash
BASE="https://yaya-french.app.workbuddy.host"
SC="sharecode=<SHARECODE>"     # 分享码必须带在每个 URL query 上，否则网关 403
CK="<ACCESS_KEY>"              # 取自 js/cloud-config.js 的 publishableKey
SIGNIN_PATH="/api/cloudrelay/.cloud/auth/v1/signin"   # 验码/换票端点
TOKEN_PATH="/api/cloudrelay/.cloud/auth/v1/token"     # 刷新端点（invalid_grant 出处）
```

- 收码邮箱：`iayuhg@qq.com`（受邀邮箱，用户本人可控）

### 0.2 执行层级图例

| 层级 | 标记 | 手段 | 能否代替真机 |
|---|---|---|---|
| L1 单测 | `U` | `node --test` | 否（仅逻辑与行为断言） |
| L2 静态 diff | `S` | `grep` / `diff` 源码契约 | 否（仅文本） |
| L3 线上黑盒 | `H` | curl 打线上域名 | **否**（不读邮件、不执行 SDK、不跑页面跳转） |
| L5 真机 | `M` | 真浏览器 + 真邮箱收码 | —— 唯一可签收登录闭环 |

**curl 不可冒充真机**：curl 能证明端点可达、token/payload 有效、线上静态资源已更新，但它不读邮件、不加载 SDK、不触发 `getSession()` 的自动刷新分支，因此**不能证明 invalid_grant 已消失**。§4 必须由用户本人在真浏览器完成。

### 0.3 失效机理（被测对象速览）

```
旧会话 refresh_token 失效（或属于另一个 client）
   │
   ├─ 验码成功：verifyOtp → postForSession 已提交完整 session，作为 data 返回
   │            但 cloud-login.js 验码成功段又调一次 getSession()
   │            → getSession() 发现本地 session 剩余寿命 <90s → 自动 refresh
   │            → 用失效 refresh_token 续期 → SDK 抛 invalid_grant
   │            → 验证码明明正确，登录却失败（本轮核心症状）
   │
   └─ 刷新页面：boot() 调 getSession() → 同样触发旧 session 刷新
                → invalid_grant 被旧代码吞掉（catch(()=>null)）后仍残留脏 session
                → 下一次 getSession 再抛错（本轮第二处修复点）
```

**判定核心**：验码成功后**只用 verifyOtp 返回的 session**，不再二次 `getSession()`；`boot()` 遇到 `getSession()` 抛错或无有效缓存邮箱时**主动 `signOut()` 清残留会话**再渲染登录表单。

---

## 1. 结论摘要与证据链

### 1.1 结论摘要

1. **验证码与白名单均正常**：主理人用真机贴出的 `verification_token` 直接打换票端点拿到 HTTP 200 + access_token/refresh_token，证明 token 有效、`project` 配置正确、发码/验码/换票链路无问题。
2. **invalid_grant 来自旧会话续期，不是验码环节**：同一 `token` 端点，用失效的 `refresh_token` 返回逐字 `invalid_grant`，用有效 `refresh_token` 返回 200 并轮换。错误发生在 **token 刷新**，与验证码、邀请名单、防爆破无关。
3. **前端二次 `getSession()` 是触发点**：SDK 的 `verifyOtp` 成功时 `postForSession` 已提交完整 session 并作为 `data` 返回；`cloud-login.js` 验码成功段再次 `getSession()`，对剩余寿命 <90s 的本地 session 自动刷新，撞上失效 `refresh_token` 即抛 `invalid_grant`。`boot()` 里同样调用 `getSession()`，旧代码吞错后留下脏 session，使错误反复出现。
4. **修复方向已确认**：验码成功直接消费 `verifyOtp` 返回的 session；`boot()` 对 `getSession` 抛错/无有效邮箱缓存主动 `signOut()`；双镜像同步 + 行为级单测固化。

### 1.2 两个不同接口（务必区分，不可混为一谈）

| 维度 | ① 验证码验码成功响应 | ② token 刷新失败响应 |
|---|---|---|
| 端点 | `POST .../auth/v1/signin?sharecode=<SHARECODE>` | `POST .../auth/v1/token` |
| 入站凭据 | `verification_token`（JWT，带在 body/头部，由 SDK 组装） | `refresh_token`（旧会话轮换凭据） |
| 公共头 | `content-type: application/json`、`x-wb-webapp-access-key: <ACCESS_KEY>` | 同左 |
| 成功结果 | HTTP **200** + `access_token` / `refresh_token` | HTTP **200** + 新 `refresh_token`（轮换） |
| 失败结果 | 验证码错/过期 → 非 200（SDK 侧校验） | 失效 refresh_token → **HTTP 4xx**，`{"error":"invalid_grant","error_description":"the session is invalid, expired or issued for another client"}` |
| 在主理人实测中的结论 | **成功**：token 有效、project 正确 | **失败**：证明 invalid_grant 出自旧会话续期 |
| 是否被本轮修复触及 | 否（链路正常，不改） | 否（端点行为正常，不改）；改的是**前端触发刷新**的时机 |

> 关键：把 ① 的成功误读为"登录已成功"，或把 ② 的失败误读为"验证码不对/不在白名单"，都会导致误诊。二者是不同的 HTTP 请求、不同的凭据、不同的判定对象。

### 1.3 证据清单（主理人独立实测，可直接采信）

| 编号 | 证据 | 结论 |
|---|---|---|
| E-1 | 真机贴出的 `verification_token` 的 **JWT payload 摘要**：`email=iayuhg@qq.com`、`project=wb-261207142617-1949-d9a9db9e650`、`type=verification`、`exp=1796787197`（签发后约 10 分钟有效）。**本文不写完整 token 字符串** | payload 字段齐备，邮箱与 project 均与预期一致 |
| E-2 | 用 E-1 的 token 直接 `POST .../auth/v1/signin?sharecode=<SHARECODE>`，带 `content-type: application/json` 与 `x-wb-webapp-access-key: <ACCESS_KEY>` → **HTTP 200** + `access_token`/`refresh_token` | token 有效、project 正确；发码/换票链路无故障 |
| E-3 | E-2 测试**可能已消耗该 token** | 真机验收（§4）必须让用户**重新获取验证码**，不得复用旧 token |
| E-4 | 用**无效** `refresh_token` `POST .../auth/v1/token` → 逐字返回 `{"error":"invalid_grant","error_description":"the session is invalid, expired or issued for another client"}` | invalid_grant 的出处=token 刷新端点 |
| E-5 | 用**有效** `refresh_token` 打同一接口 → **HTTP 200** 并轮换 refresh_token | 同一端点在凭据有效时正常，进一步排除端点/网关故障 |
| E-6 | SDK 源码事实：`verifyOtp` 成功时 `postForSession` 已提交完整 session 并作为 `data` 返回；`getSession()` 对剩余寿命 <90s 的本地 session 会自动刷新；无效 refresh_token 触发 invalid_grant | 前端二次 `getSession()` 是本次症状的触发机制 |

> E-2/E-4/E-5 由主理人在真实线上环境 curl 实测；本文只记结论与 payload 摘要，不复制任何完整 token/refresh_token/access-key 明文。

### 1.4 不同根因的排除（分诊表）

| 现象 | 如果是它会怎样 | 实测/推理结论 |
|---|---|---|
| 验证码错误或过期 | 验码端点非 200，SDK 直接抛校验错 | 排除：E-2 换票 200 |
| 邀请名单/白名单未命中 | 走到 `is_invited` 返回 false，显示"不在邀请名单" | 排除：症状是 invalid_grant，不是名单文案 |
| 网关 403 / access-key 错误 | 所有请求 403，连发码都失败 | 排除：E-2 带正确 key 返回 200 |
| 防爆破锁定 | 返回 429/业务码 42901 | 排除：错误体是 invalid_grant |
| **旧会话 refresh_token 失效被二次 getSession 触发** | 验码成功后二次 `getSession()` 自动刷新 → invalid_grant | **确诊**：E-4/E-5 + E-6 闭环 |

---

## 2. 四级验证表（总览）

| 编号 | 层级 | 验证对象 | 手段 | 可签收登录闭环 |
|---|---|---|---|---|
| §3.1 | L1 `U` | 两目录行为级单测全绿 | `node --test` | 否 |
| §3.2 | L2 `S` | 静态契约 + 双镜像一致 | `grep`/`diff` | 否 |
| §3.3 | L3 `H` | 线上首页/health/静态资源已更新 | curl | 否 |
| §4 | L5 `M` | 新码登录不再 invalid_grant + 连续刷新保持 | 真浏览器 + 真邮箱 | **是** |

**门控关系**：L1/L2/L3 全绿只代表"具备验收条件"；**§4 真机未做 = 未验证，不得判 PASS**（见 §6）。

---

## 3. 可执行命令（L1 / L2 / L3）

### 3.1【U】两目录单测全绿

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
node --test tests/*.test.mjs
node --test frontend/tests/*.test.mjs
```

- **预期**：两目录各 `tests 159`、`pass 159`、`fail 0`（编写时实测基线均 **159/159**，含 TASK-0117 的 `cloud-login.test.mjs` / `auth-safe-next.test.mjs`）；工程补齐 TASK-0118 行为级单测后计数应 **≥159**（只增不减）。
- **失败含义**：任一 FAIL → 本轮改动破坏既有契约，**阻断发布**；计数 <159 → 有用例被删/跳过，需说明，不可交付；只有一份目录绿 → 双镜像不同步（回看 §3.2）。
- **TASK-0118 应补的行为级断言（QA 给验证要点，工程实施）**：
  - `verifyOtp` 成功返回 session 后，**验码成功路径不再调用 `getSession()`**：用 fake SDK 让 `getSession` 抛 `invalid_grant`，而 `verifyEmailCode` 正常返回 session，断言仍完成 `rememberCloudEmail` + 跳 next、`signOut` 不被调用；
  - `boot()` 中 `getSession()` 抛 `invalid_grant` → 断言 `signOut` 被调用 1 次、渲染登录表单、`location.replace` 未调用；
  - `boot()` 中 session 无有效缓存邮箱 → 断言 `signOut` 被调用且不跳转（此为 TASK-0117 已有契约，需保持）；
  - 两目录测试文件 diff 为空。
- **参考基线**：现有 `tests/cloud-login.test.mjs` 用「源码 import 重定向到 fake cloud.mjs + 最小 DOM mock」驱动 `boot()`，工程可沿用其 mock 骨架追加上述用例；`cloud.test.mjs` 已覆盖 `cloud.js` 的 `sessionEmail`/`requireInvitedUser`/`rememberCloudEmail`/`signOut`。

### 3.2【S】静态契约 + 双镜像 diff

> 全部命令在 `deploy_workbuddy` 根执行；因工程成员正并行改文件，以下命令**以修复完成态**为判定依据。

**(a) 验码成功段不再二次 `getSession()`：**

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
for f in js/cloud-login.js frontend/js/cloud-login.js; do
  echo "=== $f"
  grep -nE 'verifyEmailCode\(|getSession\(\)|rememberCloudEmail\(|location\.replace\(' "$f"
done
```

- **预期**：`rememberCloudEmail(...)` 消费的是 `verifyEmailCode(...)` 返回的 `session`（典型形态 `const session = await verifyEmailCode(pending, token);`）；**验码成功分支内不再出现 `const session = await getSession();`**。`getSession()` 的调用只允许出现在 `boot()` 区间。
- **失败含义**：验码成功段仍有二次 `getSession()` → 旧会话续期触发点未除，**阻断发布**（回归红线 R-01）。

**(b) `boot()` 对 getSession 抛错主动 `signOut()`：**

```bash
for f in js/cloud-login.js frontend/js/cloud-login.js; do
  echo "=== $f"
  grep -nE 'async function boot|try \{|catch \(e\)|sessionError|signOut\(\)\.catch|sessionEmail\(existing\)|location\.replace\(' "$f"
done
```

- **预期**：`boot()` 内 `getSession()` 被 `try/catch` 包裹，抛错分支设错误标记并落到清理逻辑；跳转条件同时要求「session 存在 + `sessionEmail(existing)` 有效 + 取 session 没报错」；残缺态（含抛错态）执行 `await signOut().catch(...)` 后再渲染表单；`signOut` 前有 `await`（`cloud.js:132` 的 `signOut` 是 async，内部 `forgetCloudEmail()` 清 `yaya_cloud_email`）。
- **失败含义**：`getSession` 抛错被吞且不清 session → 脏 session 残留，刷新再次 invalid_grant，**阻断发布**。

**(c) 双镜像 diff 为空：**

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
diff js/cloud-login.js       frontend/js/cloud-login.js       && echo "OK: cloud-login.js 双镜像一致"
diff js/cloud.js             frontend/js/cloud.js             && echo "OK: cloud.js 双镜像一致"
diff tests/cloud-login.test.mjs frontend/tests/cloud-login.test.mjs && echo "OK: cloud-login 测试双镜像一致"
```

- **预期**：三条 `diff` 均**无任何输出**（只回显 OK 行）。
- **失败含义**：diff 非空 → 线上副本与源副本行为分叉，真机若命中未修的那份症状依旧，**阻断发布**。

### 3.3【H】线上黑盒（curl，仅证明资源已更新，不证明登录闭环）

> 敏感值占位；**curl 结果不得作为 §4 真机项的替代证据**。

```bash
BASE="https://yaya-french.app.workbuddy.host"
SC="sharecode=<SHARECODE>"

# H-01 首页与登录页可达（cloud-login.js 由 login.html 引用，不在首页）
curl -sS -o /tmp/yaya_home.html -w '首页 HTTP %{http_code}\n' "$BASE/?$SC"
curl -sS -o /tmp/yaya_login.html -w '登录页 HTTP %{http_code}\n' "$BASE/login.html?$SC"
grep -n '<script type="module" src="/js/cloud-login.js"></script>' /tmp/yaya_login.html

# H-02 health（扩展阅读：TASK-0117_VERIFY.md P-01 要求 status:"ok" 且非 relay 降级模式）
curl -sS -w '\n/api/health HTTP %{http_code}\n' "$BASE/api/health?$SC"

# H-03 线上 cloud-login.js 已含新行为特征
curl -sS "$BASE/js/cloud-login.js?$SC" > /tmp/yaya_cloud_login.js
# 肯定式：验码成功段直接复用 verifyOtp 返回的 session；boot 捕获 invalid_grant 并清理残留会话
grep -nE 'session = await verifyEmailCode\(|session = await getSession\(\)\.catch|sessionError|await signOut\(\)\.catch' /tmp/yaya_cloud_login.js
# 否定式：验码段（verifyBtn 监听到 isInvited 判定之前）不得再出现「裸」getSession()；
# 注释与 .catch() 兜底不算（后者只在 SDK 没带回 session 时触发）
awk '/verifyBtn\.addEventListener/{f=1} f && $0 !~ /^[[:space:]]*\/\// {print} /let invited = false/{f=0}' /tmp/yaya_cloud_login.js \
  | grep -nE 'session = await getSession\(\)[[:space:]]*;' \
  && echo "FAIL: 验码段仍有裸 getSession()" || echo "OK: 验码段无裸 getSession()"
```

- **H-01 预期**：首页与登录页均 HTTP **200**；`login.html` 含 `<script type="module" src="/js/cloud-login.js"></script>`。
- **H-02 预期**：HTTP **200**，body 含 `status:"ok"`，且**不含** `"mode":"relay"`（降级模式下 guard 可能未生效，见 `TASK-0117_VERIFY.md` P-01）。
- **H-03 预期（已补齐，2026-12-09 主理人）**：
  1. **肯定式**：grep 至少命中 `session = await verifyEmailCode(`、`session = await getSession().catch`、`sessionError`、`await signOut().catch` 四类特征，证明验码段复用 verifyOtp session、boot 捕获 invalid_grant 并清理；
  2. **否定式**：输出 `OK: 验码段无裸 getSession()`（boot 与 `.catch()` 兜底分支仍合法调用 getSession，故必须按区间定位且排除注释/兜底，不能做全文 grep）。
- **失败含义**：首页/health 非 200 或 health 处于 relay 降级 → 线上环境本身不可信，升级排查；H-03 grep 不符 → 线上静态资源仍是旧版（未重新发布/缓存未刷新），**不可进入真机验收**。

---

## 4. 真机验收步骤（M 类 · 必须用户本人）

> **必须真浏览器 + 真邮箱**。建议开无痕窗口避免旧 localStorage 干扰。全程在 DevTools → **Network 勾选 Preserve log**，观察是否存在响应体含 `invalid_grant` 的请求。
> **前置**：E-2 的测试可能已消耗旧验证码，**必须重新获取验证码**（§1.3 E-3）。

### M-01【M】新验证码登录 → 不再出现 invalid_grant（核心验收）

- **步骤**：
  1. 无痕窗口打开 `$BASE/?$SC`（真值由用户填）→ 应落到 `/login.html?next=/...`。
  2. DevTools → Network → 勾选 Preserve log。
  3. 填 `iayuhg@qq.com` → "获取验证码" → 到 QQ 邮箱收**新**验证码 → 填入 → "登录，继续学"。
  4. 观察是否进入主界面；在 Network 中检索 `invalid_grant`。
- **预期**：
  - 进入主界面，页面文案正常；
  - Network 中**无任何**响应体含 `invalid_grant` 的请求；
  - `localStorage` 中 `yaya_cloud_email` 为 `{uid:"...", email:"iayuhg@qq.com"}`。
- **失败含义**：仍报 invalid_grant 或进不去 → 执行 **M-04 取证**后再判定，不得直接放行。

### M-02【M】刷新保持

- **步骤**：承接 M-01，在主界面按 **F5 刷新**一次，观察 Network 与地址栏。
- **预期**：仍停留主界面，**无** invalid_grant，无 login.html ↔ 首页反复跳转（TASK-0117 死循环不复发）。
- **失败含义**：被踢回登录页或出现 invalid_grant → 走 M-04 取证；若为 `no-email` 反复横跳，回看 TASK-0117 契约。

### M-03【M】再刷新一次保持

- **步骤**：在 M-02 基础上**再按 F5 刷新一次**，观察同上。
- **预期**：仍停留主界面，**无** invalid_grant；连续两次刷新验证残留会话已被正确清理/维持。
- **失败含义**：第二次刷新才出现 invalid_grant → 高度疑似 `boot()` 残留 session 清理分支未生效（§3.2(b)），**阻断发布**。

### M-04【M】若仍出现 invalid_grant —— 取证与分诊

> **不要贴完整 token/refresh_token/access_token**。只记录定位信息，敏感串用长度或前缀代替。

- **取证**：在 DevTools → Network 中找到**响应体含 `invalid_grant` 的那个请求记录**，记下：
  - HTTP method（GET/POST）；
  - **URL 的 path 部分**（例：`/api/cloudrelay/.cloud/auth/v1/token`）；
  - HTTP status；
  - **请求体字段名**（只记键名，如 `refresh_token`，值用 `<REDACTED>` 代替，**不要复制明文**）；
  - 触发时机（首次登录 / 第一次刷新 / 第二次刷新）。
- **分诊**：

| 出现 invalid_grant 的请求 path | 归属 | 判定 |
|---|---|---|
| `/api/cloudrelay/.cloud/auth/v1/token`（token 轮换端点） | SDK 自动刷新旧会话（`getSession`/`sessions.ensure`） | 说明验码段二次 `getSession()` 或 `boot()` 清理分支未生效 → 属本轮修复范围，**FAIL** |
| `/api/cloudrelay/.cloud/auth/v1/signin`（换票端点） | 验码/换票环节 | 与 E-2 结论矛盾，需核对验证码是否过期/被复用 → 另开 Bug，非本轮前端修复 |
| `database/v1/rpc/*`、`llm/*`、`auth/v1/user/me` 等业务端点 | 业务调用 Bearer 失效 | 可能是 relay 剥头/token 过期，**非本轮 invalid_grant 修复范围** → 另开 Bug 并附 path，转主理人分诊 |

- **失败含义**：无法定位到具体请求（只看到页面报错、Network 无记录）→ 证据不足，**判 BLOCKED，不得判 PASS**；请用户按 Preserve log 重跑并补抓。

---

## 5. 回归红线（本轮不得触碰）

| 编号 | 红线 | 核查手段 | 违反后果 |
|---|---|---|---|
| R-01 | **不得恢复验码成功段的 `getSession()` 二次调用**（旧会话续期 → invalid_grant 根因） | §3.2(a) + §3.1 行为级单测 + §4 M-01 | 症状复发，**阻断发布** |
| R-02 | 不破坏 TASK-0117 的**三段文案**：①"验证码不对或已过期，重新试一次吧～"（验码失败）②"暂时无法确认邀请资格，请稍后再试～"（名单 RPC 失败）③"这个邮箱不在邀请名单里，暂时不能进入呀呀。"（未受邀） | §3.1 现有 159 用例（含 `cloud-login.test.mjs` 文案断言）+ §4 观察 | 文案串位误导用户，**阻断发布** |
| R-03 | 不破坏 **safeNext**（`js/auth.js` / `frontend/js/auth.js`）：next 自指 `/login.html` 防护、跳转移仍由它统一收口 | §3.1 现有 `auth-safe-next.test.mjs` 全绿 + 双镜像 diff | 死循环/跳转嵌套复发，**阻断发布** |
| R-04 | 不破坏**白名单判定**：`is_invited` RPC 权威判定、`rememberCloudEmail` 仍在 `isInvited` 之前、未受邀分支 `signOut` | §3.1 `cloud.test.mjs`/`cloud-login.test.mjs` + §4 M-02 登录闭环 | 未受邀用户残留 session 或"有 session 无缓存"，**阻断发布** |
| R-05 | 不破坏**防爆破**：服务端 auth 路径 guard 与限流（TASK-0117 B 系列） | §3.3 H-02 health 非降级 + 不动后端文件（本轮只改前端） | 限流失效；如发现相关改动立即回报升级全量回归 |

> 本轮**只动** `cloud-login.js`（及镜像）与对应单测，**不碰** `cloud.js` 行为契约、`cloud_relay.py`、后端路由、鉴权中间件。若 diff 显示上述文件被改，需 engineering-lead 说明理由并追加回归。

---

## 6. 门控结论模板（advisory，放行由主理人决定）

### 6.1 三态勾选（**真机未做不得勾 [x]**）

- [x] **开发完成**：工程成员已改完 `cloud-login.js` 双镜像 + 行为级单测双目录，`git diff` 可核；§3.2 静态契约满足。
- [x] **自测通过**：§3.1 两目录 `node --test` 全绿且各 ≥159（本轮实测 165/165，后续基线 170/170）；§3.2 三条 diff 为空；§3.3 H-01/H-02/H-03 通过。
- [x] **真机验收通过**：§4 M-01 + M-02 + M-03 由用户本人在真浏览器完成并 2026-12-09 14:10 会话确认「真机通过了」，Network 无 invalid_grant，连续两次刷新保持；证据为用户会话签收，未单独留存截图/录屏。

### 6.2 判定档位

| 判定 | 触发条件 |
|---|---|
| **PASS** | 6.1 三态全部勾选，且 §5 R-01~R-05 无违反 |
| **CONCERNS** | 开发完成 + 自测通过 + 真机 M-01~M-03 通过，但存在非阻塞差异（如个别边界仅在单测覆盖、线上 H-03 文本契约通过但真机偶发），无安全项失守，且真机项已完成 |
| **FAIL（阻断）** | 任一：§3.2(a) 验码段仍有二次 `getSession()`；§3.2(b) boot 抛错不清 session；三条 diff 非空；两目录测试 FAIL 或计数 <159；M-01 仍报 invalid_grant 且 M-04 定位为 token 刷新端点；§5 任一红线被违反 |
| **BLOCKED（未验证）** | §4 M-01 / M-02 / M-03 任一未执行，或 M-04 取证不足——**真机未做 = 未验证**；此时 L1/L2/L3 结果**不得**被表述为"invalid_grant 已修复 / 登录已恢复正常" |

> **本轮判定：PASS**（2026-12-09 14:10）：6.1 三态全部勾选，§5 R-01~R-05 无违反，M-01~M-03 由用户真机签收。TASK-0118 可归档。

### 6.3 已知边界（需主理人知悉）

- §3.2 静态门禁是**文本契约**（grep/diff），只能证明语句形态，不能证明控制流语义；最终以 §4 真机结果为准。工程成员并行修改期间源码短暂不符属正常。
- §3.3 H-03 的 grep 串已于 2026-12-09 由主理人按工程修复后的实际源码补齐（肯定式四类特征 + 否定式区间断言）；发布后以线上文件实测为准。
- E-2 测试可能已消耗旧验证码，§4 必须重新收码；本文未记录任何完整 token/refresh_token/access-key 明文。
- 本报告为 advisory 质量门；最终发布签字由主理人人工审批，高影响动作不自动执行。

---

**变更记录**：
- v1.1（2026-12-09，主理人）：补齐 §3.3 H-03 线上 grep 肯定式/否定式断言，同步移除 §6 占位口径。
- v1.2（真机签收 / 归档）——2026-12-09 14:10 用户会话确认「真机通过了」，§4 M-01~M-03 完成；6.1 三态全勾、§5 红线无违反，门控转 **PASS**，TASK-0118 归档。
- v1.0（TASK-0118，quality-lead 严守真）——基于主理人独立实测证据（E-1~E-6）与只读源码分析（`js/cloud-login.js`、`frontend/js/cloud-login.js`、`js/cloud.js`、`tests/cloud-login.test.mjs`、`TASK-0117_VERIFY.md`、`TASK-0117_LOOP_VERIFY.md`）编写；两目录单测实测基线 159/159。覆盖结论与证据链（区分验码成功/token 刷新失败两个接口）、四级验证表、L1/L2/L3 可执行命令、真机四步验收（含 M-04 取证分诊）、五条回归红线与四档门控模板。**未修改任何产品代码、未改测试代码、未改任务看板**；线上敏感值全部占位，未记录完整 token。
