# TASK-0119 验证用例集（cloud relay 鉴权头注入根治）

> 编写：严守真（quality-lead） · 性质：**只读分析产出的验证用例，不含产品代码改动、不改测试代码、不改任务看板、不发布**
> 适用对象：本次修复（前端把 SDK Bearer 移到自定义头 `x-yaya-cloud-token`；relay 忽略入站 `Authorization`、只用自定义头重建云端 `Authorization`；auth 路径继续不带 `Authorization`；双镜像同步 + 行为级单测）完成后的验收。
> 发布签字由主理人人工审批（**advisory 质量门**）：本文给判定，不放行。
> 判定口径：每条用例给「目的 / 命令·步骤 / 预期 / 失败含义」；**真机项集中在 §4，严禁用 curl 结果冒充真机**。
> 编写时源码状态：工程成员正在并行修改 relay 与前端源码，故 §3 静态门禁以**修复完成态**为判定依据；当前短时不符属正常，不是现存缺陷清单。

---

## 0. 前置与约定

### 0.1 路径与变量

- 测试根目录：`D:/code/tool_box/tools/french-learner/deploy_workbuddy`（两条 `node --test` 命令均在此目录执行）
- Python venv 命令从 `D:/code/tool_box` 执行（venv 解释器路径已固定，见 §3.2）
- 双镜像（JS）：`js/cloud.js` ↔ `frontend/js/cloud.js`，`js/cloud-login.js` ↔ `frontend/js/cloud-login.js`，`js/api.js` ↔ `frontend/js/api.js`
- 双测试目录：`tests/*.test.mjs` 与 `frontend/tests/*.test.mjs`（各需 diff 为空）
- 后端 relay：`backend/cloud_relay.py`（含鉴权头重建逻辑）、`backend/relay_guard.py`（OTP 防爆破闸门，本轮**不应改动**）
- 线上变量（占位，敏感值由执行者本人填入，**不落真实值**）：

```bash
BASE="https://yaya-french.app.workbuddy.host"          # 发布站点（relay 所在域）
CLOUD="https://yaya-french-cloud.app.workbuddy.host"   # 云应用直连域
SC="sharecode=<SHARECODE>"     # 分享码必须带在每个 URL query 上，否则网关 403
CK="<ACCESS_KEY>"              # 取自 js/cloud-config.js 的 publishableKey
IS_INVITED_RELAY="/api/cloudrelay/.cloud/database/rest/rpc/is_invited"
IS_INVITED_CLOUD="/.cloud/database/rest/rpc/is_invited"
AUTH_SEND="/api/cloudrelay/.cloud/auth/v1/verification"
AUTH_VERIFY="/api/cloudrelay/.cloud/auth/v1/verification/verify"
AUTH_SIGNIN="/api/cloudrelay/.cloud/auth/v1/signin"
```

- 收码邮箱：`iayuhg@qq.com`（受邀邮箱，用户本人可控）
- **脱敏约定**：全文不写完整 Bearer token / refresh_token / access-key / OTP / 完整分享码。token 只记 JWT **摘要字段**（alg / iss / aud / 签发与过期相对时间）；分享码一律用 `<SHARECODE>` 占位；取证时请求头只记**头名**、值用 `<REDACTED>`。

### 0.2 执行层级图例

| 层级 | 标记 | 手段 | 能否代替真机 |
|---|---|---|---|
| L1 单测 | `U` | `node --test`（双目录）+ `python -m unittest discover` | 否（仅逻辑与行为断言） |
| S 静态检查 | `S` | `grep` / `diff` 源码契约 | 否（仅文本） |
| H 线上黑盒 | `H` | curl 打线上域名 | **否**（不读邮件、不执行 SDK、不跑页面跳转） |
| M 真机 | `M` | 真浏览器 + 真邮箱收码 | —— 唯一可签收登录闭环 |

**curl 不可冒充真机**：curl 能证明端点可达、头重建生效、线上静态资源已更新，但它**不读邮件、不加载 CDN SDK、不触发 `getSession()` 自动刷新、不跑登录页跳首页**，因此不能证明「页面不再提示『暂时无法确认邀请资格』」「进入主界面」「连续刷新稳定」。§4 必须由用户本人在真浏览器完成。

### 0.3 失效机理（被测对象速览）

```
分享/发布网关在入站请求注入会话 Authorization 头（属于另一个 client 的 token）
   │
   ├─ 旧 relay（非 auth 路径）把入站 Authorization 原样转给云端
   │     → cloud 判定 token 属于另一个 client → 401 invalid_grant
   │     → cloud-login.js 的 is_invited 判定 catch → 显示"暂时无法确认邀请资格"
   │
   └─ 完全不带自定义 token 时，入站被注入的 Authorization 仍被透传
         → 依旧 401 invalid_grant（而直连云不带 Authorization 是 DATABASE_42501）
         → 证明 401 不是"缺 token"，而是"注入头被透传"
```

**判定核心**：无论客户端带不带 SDK token，relay 都必须**忽略入站 `Authorization`**；非 auth 路径只用 `x-yaya-cloud-token` 重建云端 `Authorization`；auth 路径（发码/验码/换票）**绝不带** `Authorization`。

---

## 1. 结论摘要与证据链

### 1.1 结论摘要

1. **token 本身有效、云端端点正常**：主理人用真机贴出的同一 Bearer token **直连**云端 `is_invited` 返回 **HTTP 200 + true**，证明 token 未过期、audience/project 配置正确、云端 RPC 正常。
2. **故障只在「经发布站点 relay」时出现**：同一 token 经发布站点 `/api/cloudrelay/.../is_invited?sharecode=...` 返回 **401 invalid_grant**；直连与经 relay 的差异，把问题锁定在 **relay 的头转发行为**，不在验证码/白名单/token 本身。
3. **无 token 经 relay 仍 401，坐实注入头透传**：**完全不带 Authorization** 经 relay + sharecode 调 `is_invited` **仍返回 401 invalid_grant**；而直连云不带 Authorization 返回 `DATABASE_42501`（权限错误）。二者对照证明：relay 把网关注入的会话头带到了云端，云端按「属于另一个 client」拒绝——这正是 401 的来源。
4. **用户已确认修复方案**：前端把 SDK Bearer 移到自定义头 `x-yaya-cloud-token`；relay 忽略入站 `Authorization`，只用自定义头重建云端 `Authorization`；auth 路径继续不带 `Authorization`。双镜像同步 + 行为级单测固化。

### 1.2 三条独立证据（务必区分，不可混为一谈）

| 编号 | 请求路径 | 入站凭据 | 结果 | 证明什么 |
|---|---|---|---|---|
| **E-A 同一 token 直连** | `https://yaya-french-cloud.app.workbuddy.host/.cloud/database/rest/rpc/is_invited`（直连云，**不经 relay**） | Bearer = 真机 token | **HTTP 200 + true** | token 有效、云端端点与 RPC 正常；排除 token 过期/配置错误 |
| **E-B 同一 token 经 relay** | `https://yaya-french.app.workbuddy.host/api/cloudrelay/.cloud/database/rest/rpc/is_invited?sharecode=<SHARECODE>` | Bearer = 真机 token | **401 invalid_grant** | 同 token 直连 200、经 relay 401 ⇒ 差异在 relay 头处理 |
| **E-C 无 token 经 relay** | 同 E-B relay 路径 | **完全不带 Authorization** | **401 invalid_grant** | 无 token 仍 401 ⇒ 注入头被 relay 透传（非"缺 token"） |
| E-C′ 对照：无 token 直连 | 同 E-A 直连云路径 | 不带 Authorization | `DATABASE_42501`（权限错误） | 与 E-C 对照：无注入头时云端走的是权限错误，而非 invalid_grant |

> 关键读法：
> - 把 **E-A 的 200** 误读为「登录已恢复正常」→ 错。它只证明 token/云端没问题，故障在 relay 环节。
> - 把 **E-B/E-C 的 401** 误读为「token 失效 / 用户不在白名单 / 验证码不对」→ 错。错误体是 `invalid_grant` 且「带不带 token 都一样」，是注入头透传的典型特征。
> - **E-C 是本轮最关键的定位证据**：它排除了「SDK 没送 token」这一类解释，直接指向 relay 把网关注入头转给了云端。

### 1.3 证据清单（主理人独立实测，可直接采信）

| 编号 | 证据 | 结论 |
|---|---|---|
| E-1 | 真机贴出的 Bearer token **JWT 摘要**：`alg=HS256`、`iss=genie-baas`、`aud=wbapp_Axofthq5Vhewj6RD0IncyL`、签发约 2 分钟前、2 小时有效。**本文不写完整 token 字符串** | token 结构正常、 audience 与预期一致、未过期 |
| E-2 | 真机 Network：`verification` **200**、`signin` **200**，随后 `/.cloud/database/rest/rpc/is_invited` **401 invalid_grant**，页面提示「暂时无法确认邀请资格」 | 发码/验码/换票正常；故障点在 `is_invited` 数据 RPC |
| E-3 | 主理人用 E-1 同一 token 直连云 `is_invited` → **200 true**（E-A） | token 有效、云端端点正常 |
| E-4 | 同一 token 经发布站点 relay + sharecode → **401 invalid_grant**（E-B） | 故障被锁定在 relay |
| E-5 | 完全不带 Authorization 经 relay + sharecode → **仍 401 invalid_grant**（E-C）；直连云不带 Authorization → `DATABASE_42501`（E-C′） | 注入头被透传；非"缺 token" |
| E-6 | 源码事实：`cloud_relay.py` 对非 auth 路径 `allowed.add("authorization")`，把入站 `Authorization` 原样转给云端；网关注入的会话头属另一 client | 根因闭环：relay 透传注入头 → 云端 401 |

> E-2~E-5 由主理人在真实线上环境实测；本文只记结论与 JWT 摘要，**不复制任何完整 token / refresh_token / access-key / 分享码明文**。

### 1.4 不同根因的排除（分诊表）

| 现象 | 如果是它会怎样 | 实测/推理结论 |
|---|---|---|
| token 过期 / audience 错 | 直连云也 4xx | 排除：E-A 直连 200 true |
| 验证码错误 / 过期 | `verification` / `signin` 非 200 | 排除：E-2 两步均 200 |
| 用户不在邀请名单 | `is_invited` 返回 **false**（页面显示"不在邀请名单"） | 排除：症状是 401 invalid_grant，不是名单文案 |
| 网关 403 / access-key 错 | 连发码都 403 | 排除：E-2 发码/验码 200 |
| 防爆破锁定 | 429 / `rate_limited` | 排除：错误体是 invalid_grant |
| SDK 没送 token | 不带 token 时才会 401，带 token 时应 200 | 排除：E-B 带 token 也 401，E-C 不带也 401，二者同错 |
| **relay 透传网关注入的 Authorization** | 带/不带自定义 token 都 401 invalid_grant；直连不带头是 42501 | **确诊**：E-B/E-C/E-C′ + E-6 闭环 |

---

## 2. 四级验证表（总览）

| 编号 | 层级 | 验证对象 | 手段 | 可签收登录闭环 |
|---|---|---|---|---|
| §3.1 | L1 `U` | 两目录 Node 单测 + Python 单测全绿 | `node --test` / `unittest` | 否 |
| §3.2 | S `S` | 静态契约（头重建/忽略入站头/auth 无头）+ 双镜像一致 | `grep`/`diff` | 否 |
| §3.3 | H `H` | 线上 relay 七条黑盒断言（已补实测值） | curl | 否 |
| §4 | M `M` | 新码登录 is_invited 200 + 连续两次刷新无 invalid_grant | 真浏览器 + 真邮箱 | **是** |

**门控关系**：L1/S/H 全绿只代表「具备验收条件」；**§4 真机未做 = 未验证，不得判 PASS**（见 §6）。

---

## 3. 可执行命令（L1 / S / H）

### 3.1【U】单测全绿

**(a) 两目录 Node 单测：**

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
node --test tests/*.test.mjs
node --test frontend/tests/*.test.mjs
```

- **预期**：两目录各 `tests 165`、`pass 165`、`fail 0`（编写时实测基线均 **165/165**，含 TASK-0117/0118 既有契约）；工程补齐 TASK-0119 行为级单测后计数应 **≥165**（只增不减）。
- **失败含义**：任一 FAIL → 本轮改动破坏既有契约，**阻断发布**；计数 <165 → 有用例被删/跳过，需说明，不可交付；只有一份目录绿 → 双镜像不同步（回看 §3.2(d)）。

**(b) Python venv 单测（从 `D:/code/tool_box` 执行）：**

```bash
cd D:/code/tool_box
D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -m unittest discover -s tools/french-learner/deploy_workbuddy/backend -p 'test_*.py'
```

- **预期**：`Ran N tests ... OK`（编写时实测基线 **Ran 16 tests / OK**）；工程补齐 relay 头重建行为级单测后 **N ≥ 16**。
- **失败含义**：任一 ERROR/FAIL → 后端 relay 改动破坏既有契约（含 OTP guard 相关），**阻断发布**；测试数下降需说明。

**(c) TASK-0119 应补的行为级断言（QA 给验证要点，工程实施）：**

- relay 头重建纯函数（建议 `_forward_headers`）：给定入站头含网关注入的 `Authorization` + 自定义头 `x-yaya-cloud-token`，断言输出云端头 `Authorization: Bearer <自定义头值>`、且**入站 `Authorization` 不被透传**；
- 非 auth 路径**无** `x-yaya-cloud-token` 时，输出头**不含** `Authorization`（不能回退到入站注入头）；
- auth 路径（`/auth/v1/verification`、`/auth/v1/verification/verify`、`/auth/v1/signin`）即使入站带 `x-yaya-cloud-token` 或 `Authorization`，输出头**仍不含** `Authorization`；
- 前端 fetch 包装：断言业务 RPC 请求携带 `x-yaya-cloud-token` 而**不**带 `Authorization`；两镜像测试文件 diff 为空。

### 3.2【S】静态契约 + 双镜像 diff

> 全部命令在 `deploy_workbuddy` 根执行；因工程成员正并行改文件，以下命令**以修复完成态**为判定依据。

**(a) relay 忽略入站 Authorization、只用自定义头重建：**

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
grep -nE 'x-yaya-cloud-token|authorization|_BASE_FORWARD_HEADERS|allowed|_forward_headers' backend/cloud_relay.py
```

- **预期**：非 auth 路径的云端 `Authorization` **来自 `x-yaya-cloud-token`**，而非 `request.headers` 里的入站 `Authorization`；代码中不存在把入站 `Authorization` 加入转发白名单的分支（旧形态 `allowed.add("authorization")` 应被移除或改为从自定义头赋值）。
- **失败含义**：入站 `Authorization` 仍被透传 → 根因未除，**阻断发布**（回归红线 R-01）。

**(b) 前端把 SDK Bearer 移到自定义头：**

```bash
for f in js/api.js frontend/js/api.js js/cloud.js frontend/js/cloud.js js/cloud-login.js frontend/js/cloud-login.js; do
  echo "=== $f"
  grep -nE 'x-yaya-cloud-token|Authorization|Bearer' "$f"
done
```

- **预期**：业务请求（database RPC / LLM / SSE）携带 `x-yaya-cloud-token`；SDK 默认的 `Authorization: Bearer` 不再直接进入 relay 请求（由 fetch 包装改写/剥离）。
- **失败含义**：业务请求仍带 `Authorization` 且 relay 又不透传 → 登录后全部 401；或未迁到自定义头 → 修复不生效，**阻断发布**。

**(c) auth 路径继续不带 Authorization：**

```bash
grep -nE '"/auth/"|is_otp_send|is_otp_verify|authorization' backend/cloud_relay.py backend/relay_guard.py
```

- **预期**：auth 路径（发码/验码/换票）无论如何都**不带** `Authorization`；`relay_guard.py` 的 OTP 发码/验码闸门（`check_send` / `check_verify` / `observe_upstream`）**未被改动**。
- **失败含义**：auth 路径带 `Authorization` → 网关注入头触发 401，重演发码/验码失败（回归红线 R-04）。

**(d) 双镜像 diff 为空：**

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
diff js/cloud.js       frontend/js/cloud.js       && echo "OK: cloud.js 镜像一致"
diff js/cloud-login.js frontend/js/cloud-login.js && echo "OK: cloud-login.js 镜像一致"
diff js/api.js         frontend/js/api.js         && echo "OK: api.js 镜像一致"
diff tests/cloud.test.mjs       frontend/tests/cloud.test.mjs       && echo "OK: cloud 测试镜像一致"
diff tests/cloud-login.test.mjs frontend/tests/cloud-login.test.mjs && echo "OK: cloud-login 测试镜像一致"
diff tests/api.test.mjs         frontend/tests/api.test.mjs         && echo "OK: api 测试镜像一致"
```

- **预期**：以上 `diff` 均**无任何输出**（只回显 OK 行）。
- **失败含义**：diff 非空 → 线上副本与源副本行为分叉，真机若命中未修的那份症状依旧，**阻断发布**。

**(e) TASK-0117 / TASK-0118 既有契约未被破坏：**

```bash
# TASK-0117 三段文案（cloud-login.js 两镜像各应命中 3 条）
grep -nE '验证码不对或已过期，重新试一次吧～|暂时无法确认邀请资格，请稍后再试～|这个邮箱不在邀请名单里，暂时不能进入呀呀。' js/cloud-login.js frontend/js/cloud-login.js
# TASK-0117 safeNext（auth.js 两镜像）
diff js/auth.js frontend/js/auth.js && grep -n 'function safeNext' js/auth.js
# TASK-0118 验码段复用 session / boot 清理（cloud-login.js 两镜像）
grep -nE 'session = await verifyEmailCode\(|sessionError|await signOut\(\)\.catch' js/cloud-login.js frontend/js/cloud-login.js
# relay_guard.py 本轮不应改动
git -C D:/code/tool_box/tools/french-learner diff -- deploy_workbuddy/backend/relay_guard.py
```

- **预期**：三段文案齐全；`safeNext` 存在且双镜像一致；验码段复用 `verifyEmailCode` 返回的 session、`boot()` 有 `signOut` 清理；`relay_guard.py` diff 为空。
- **失败含义**：任一不符 → 触碰回归红线（§5），**阻断发布**。

### 3.3【H】线上黑盒断言（主理人已在发布后实测）

> 敏感值占位；curl 结果**不得**替代 §4 真机项。
> **注意**：RPC 请求不要把 `sharecode=` 拼在 URL 上——relay 会把它作为 PostgREST filter 透传，得到 `DATABASE_PGRST100`。黑盒请用从浏览器复制的 `__wb_rsc` cookie 穿过发布网关，与真机请求形态一致。

```bash
BASE="https://yaya-french.app.workbuddy.host"
SC="sharecode=<SHARECODE>"
REL="$BASE/api/cloudrelay/.cloud/database/rest/rpc/is_invited"
COOKIE="<从浏览器复制的 __wb_rsc cookie>"
DIR="https://yaya-french-cloud.app.workbuddy.host/.cloud/database/rest/rpc/is_invited"
CK="<ACCESS_KEY>"
TOK="<有效 SDK token>"     # 主理人自己填，不落盘、不写进文档
BAD="<无效自定义 token>"
```

| 编号 | 断言 | curl 骨架 | 实测结果（2026-12-09 12:04 GMT+8，缓存修复后复验） | 判定 |
|---|---|---|---|---|
| **H-01** | 无 SDK token 经 relay 调 `is_invited`，不应再是 invalid_grant | `curl -b "__wb_rsc=$COOKIE" -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" -w '\nHTTP %{http_code}\n' "$REL" --data '{"p_email":"..."}'` | `{"code":"DATABASE_42501","message":"permission denied for function is_invited"}`，HTTP **401** | **PASS**：网关注入头已不再被透传 |
| **H-02** | 带 `x-yaya-cloud-token: <有效 SDK token>` 经 relay → 200 true | `curl -b "__wb_rsc=$COOKIE" -H "x-yaya-cloud-token: $TOK" ... "$REL"` | `true`，HTTP **200** | **PASS**：自定义头成功重建云端鉴权 |
| **H-03** | 带无效自定义 token → 与 H-01/H-02 形态可区分 | `curl -b "__wb_rsc=$COOKIE" -H "x-yaya-cloud-token: $BAD" ... "$REL"` | `{"error":"invalid_grant","error_description":"the session is invalid, expired or issued for another client"}`，HTTP **401** | **PASS**：错误来自真实 SDK token 校验，非注入头 |
| **H-04** | 同时带假的网关注入 `Authorization` 与有效自定义 token → 仍应 200 true | `curl -b "__wb_rsc=$COOKIE" -H 'authorization: Bearer injected-share-session' -H "x-yaya-cloud-token: $TOK" ... "$REL"` | `true`，HTTP **200** | **PASS**：入站 `Authorization` 被忽略，根因已隔离 |
| **H-05** | auth 路径（verification / verify / signin）继续无 `Authorization` 且 OTP 防爆破不变 | 按 TASK-0117 §3 发码/验码/限流脚本；静态核对 `cloud.js` 对 `/auth/` 不改头、`cloud_relay.py` auth 路径不带 Authorization | 静态契约满足；本轮未重复发真实邮件，沿用 TASK-0117 已通过的线上黑盒基线 | **CONCERNS（非阻断）**：真机 M-01 会再次覆盖发码/验码链路 |
| **H-06** | 线上脚本与本地逐字一致 | `curl "$BASE/js/cloud.js?v=8&$SC" -o /tmp/yaya_cloud.js && diff /tmp/yaya_cloud.js tools/french-learner/deploy_workbuddy/js/cloud.js` | `diff` 为空；线上命中 `x-yaya-cloud-token` 与 `fetch: createRelayFetch(cfg)` | **PASS** |
| **H-07** | 首页 / 登录页 / health 可达 | `curl -w ... "$BASE/?$SC"`、`"$BASE/login.html?$SC"`、`"$BASE/api/health?$SC"` | home 200、login 200（含 `src="/js/cloud-login.js?v=8"`）、health 200 | **PASS** |
| **H-08** | Service Worker 缓存版本与版本化脚本引用已上线 | `curl "$BASE/sw.js?$SC" | grep 'CACHE ='`、`curl "$BASE/login.html?$SC" | grep cloud-login.js` | `yaya-cache-v8`、`SHELL_CORE` 含 `/js/main.js?v=8`；登录页含 `cloud-login.js?v=8`；首页含 `main.js?v=8` | **PASS**：旧缓存不会再挡住新版 `cloud.js` |

- **补充基线对照**：`curl -sS -w '\nHTTP %{http_code}\n' "$DIR"`（直连云、不带 Authorization）仍为 `DATABASE_42501`（E-C′），作为 H-01 的对照锚点。
- **失败含义总括**：任一 H 断言不符 → 线上 relay 行为未达修复目标，**不可进入 §4 真机验收**。H-05 由真机 M-01 覆盖。
- **缓存事故复盘**：首次发布后真机返回 `DATABASE_42501` 而非 `invalid_grant`，原因是 `sw.js` 对 JS 用 cache-first 且版本仍为 v7，浏览器继续跑旧 `cloud.js`（只发普通 `Authorization`，不发自定义头）；H-08 为该缺口的补测。

---

## 4. 真机验收步骤（M 类 · 必须用户本人）

> **必须真浏览器 + 真邮箱**。建议开无痕窗口避免旧 localStorage 干扰。全程在 DevTools → **Network 勾选 Preserve log**，观察 `is_invited` 请求的状态与响应体。
> **前置**：请用户**获取新验证码**（避免复用 E-1 摘要对应的旧 token；JWT 摘要显示其 2 小时有效，发布/修复期间可能已过期）。
>
> **签收结果（2026-12-09 14:10 GMT+8）**：用户本人在真浏览器确认「真机通过了」，即 §4 M-01（新验证码登录、`is_invited` 200 true、进入主界面）+ M-02/M-03（连续两次刷新保持、无 `invalid_grant`）全部通过。证据为用户会话确认；未单独留存截图/录屏，按用户签收处理。

### M-01【M】新验证码登录 → `is_invited` 200 → 进入主界面（核心验收）

- **步骤**：
  1. 无痕窗口打开 `$BASE/?$SC`（真值由用户填）。
  2. DevTools → Network → 勾选 **Preserve log**。
  3. 填 `iayuhg@qq.com` → 「获取验证码」→ 到邮箱收**新**验证码 → 填入 → 「登录，继续学」。
  4. 在 Network 中定位 `is_invited` 请求（URL path 形如 `/api/cloudrelay/.cloud/database/rest/rpc/is_invited`），查看其 **status 与响应体**。
- **预期**：
  - `verification` / `signin` 仍 200；
  - **`is_invited` 返回 200 true**；
  - 页面**进入主界面**，不再提示「暂时无法确认邀请资格」；
  - Network 中**无任何**响应体含 `invalid_grant` 的请求。
- **失败含义**：`is_invited` 仍 401 invalid_grant 或进不去 → 执行 **M-04 取证**后再判定，不得直接放行。

### M-02【M】刷新一次保持

- **步骤**：承接 M-01，在主界面按 **F5 刷新**一次，观察 Network 与地址栏。
- **预期**：仍停留主界面；`is_invited` 仍 **200 true**；**无** invalid_grant；无 login.html ↔ 首页反复跳转（TASK-0117 死循环不复发）。
- **失败含义**：被踢回登录页或出现 invalid_grant → 走 M-04 取证。

### M-03【M】再刷新一次保持

- **步骤**：在 M-02 基础上**再按 F5 刷新一次**，观察同上。
- **预期**：仍停留主界面；`is_invited` 仍 **200 true**；连续两次刷新均无 invalid_grant。
- **失败含义**：某次刷新出现 invalid_grant → relay 头重建或前端自定义头未生效，**阻断发布**。

### M-04【M】若仍失败 —— 取证与分诊

> **不要贴完整 token / refresh_token / access_token / 分享码**。只记录定位信息，敏感值用 `<REDACTED>` 代替。

- **取证**：在 DevTools → Network 中找到 `is_invited` 请求记录，记下：
  - HTTP method（GET/POST）；
  - **URL 的 path 部分**（例：`/api/cloudrelay/.cloud/database/rest/rpc/is_invited`）；
  - HTTP status；
  - **请求头名列表**（值一律 `<REDACTED>`；特别注明是否存在 `authorization` 与 `x-yaya-cloud-token` 两个头名）；
  - **响应体**（原文或关键字段，若含 token 串则脱敏）；
  - 触发时机（首次登录 / 第一次刷新 / 第二次刷新）。
- **分诊**：

| 观察到的现象 | 归属 | 判定 |
|---|---|---|
| `is_invited` 仍 **401 invalid_grant**，且请求头名含 `authorization` | relay 仍在透传注入头（R-01 违反） | **FAIL**，本轮修复未生效 |
| `is_invited` 401 invalid_grant，请求头名**无** `authorization` 也无 `x-yaya-cloud-token` | 前端未迁到自定义头 / SDK 未送出 token | **FAIL**，前端修复未生效 |
| `is_invited` 返回权限错误（42501 或等价）而非 invalid_grant | 注入头已不再透传，但自定义 token 未生效或权限不足 | 查 H-02/H-03，可能前端/权限问题 |
| 出现 `no-email` 反复横跳 / 三段文案串位 | TASK-0117/0118 回归 | **FAIL**，回看 §5 R-02/R-03 |

- **失败含义**：无法定位到具体请求（只看到页面报错、Network 无记录）→ 证据不足，**判 BLOCKED，不得判 PASS**；请用户按 Preserve log 重跑并补抓。

---

## 5. 回归红线（本轮不得触碰）

| 编号 | 红线 | 核查手段 | 违反后果 |
|---|---|---|---|
| R-01 | **不得恢复转发入站 `Authorization`**：非 auth 路径只能从 `x-yaya-cloud-token` 重建云端 `Authorization`，入站 `Authorization` 必须忽略 | §3.2(a)(b) + §3.1 行为级单测 + §4 M-01/M-02/M-03 | 根因复发（401 invalid_grant），**阻断发布** |
| R-02 | 不破坏 **TASK-0117 三段文案**：①「验证码不对或已过期，重新试一次吧～」②「暂时无法确认邀请资格，请稍后再试～」③「这个邮箱不在邀请名单里，暂时不能进入呀呀。」 | §3.2(e) grep 双镜像 + §3.1 现有用例 + §4 观察 | 文案串位误导用户，**阻断发布** |
| R-03 | 不破坏 **TASK-0117 safeNext**（`js/auth.js` / 镜像）：next 自指 `/login.html` 防护、跳转移仍由它统一收口 | §3.2(e) `diff js/auth.js frontend/js/auth.js` + §3.1 现有用例全绿 | 死循环/跳转嵌套复发，**阻断发布** |
| R-04 | **auth 路径（verification / verification/verify / signin）不得带 `Authorization`**；OTP 防爆破 guard 与限流不变 | §3.2(c)(e) + §3.3 H-04 + §3.1 Python 单测 | 发码/验码 401、限流失效，**阻断发布** |
| R-05 | 不破坏 **TASK-0118 验码 session 直接复用与 boot 清理**：验码成功直接消费 `verifyEmailCode` 返回的 session、不再二次 `getSession()`；`boot()` 遇残留会话主动 `signOut()` | §3.2(e) grep 双镜像 + §3.1 现有用例 + §4 连续刷新 | invalid_grant（旧会话续期）复发，**阻断发布** |
| R-06 | `relay_guard.py` 本轮**不应改动**；`is_invited` 权威判定与白名单逻辑不变 | §3.2(c)(e) `git diff relay_guard.py` | 越界改动触发全量回归，**阻断发布** |

> 本轮改动范围：**前端 fetch 包装（`api.js` 等双镜像）+ `cloud_relay.py` 头重建 + 对应单测（双目录 + Python）**。若 diff 显示 `relay_guard.py`、`auth.js`、`cloud-login.js` 的行为契约被改，需 engineering-lead 说明理由并追加回归。

---

## 6. 门控结论模板（advisory，放行由主理人决定）

### 6.1 三态勾选（**真机未做不得勾 [x]**）

- [x] **开发完成**：工程成员已改完前端自定义头包装（双镜像）、`cloud_relay.py` 头重建、行为级单测（Node 双目录 + Python），`git diff` 可核；§3.2 静态契约满足。
- [x] **自测通过**：主理人独立复跑 §3.1 两目录 `node --test` 各 **170/170**、Python `unittest` **23/23**；§3.2 双镜像 diff 为空、静态契约满足；§3.3 H-01~H-04/H-06/H-08 实测通过，H-05 静态契约通过。
- [x] **真机验收通过**：§4 M-01 + M-02 + M-03 由用户本人在真浏览器完成并口头确认（2026-12-09 14:10「真机通过了」），`is_invited` 200 true、连续两次刷新无 invalid_grant、进入主界面；证据为用户会话签收，未单独留存截图/录屏。

### 6.2 判定档位

| 判定 | 触发条件 |
|---|---|
| **PASS** | 6.1 三态全部勾选，且 §5 R-01~R-06 无违反 |
| **CONCERNS** | 开发完成 + 自测通过 + 真机 M-01~M-03 通过，但存在非阻塞差异（如个别边界仅在单测覆盖、线上 H 断言通过但真机偶发），无安全项失守，且真机项已完成 |
| **FAIL（阻断）** | 任一：§3.2(a) 入站 `Authorization` 仍被透传；§3.2(c) auth 路径带 `Authorization`；双镜像 diff 非空；两目录单测 FAIL 或计数 <165 / Python 单测 FAIL；§3.3 任一 H 断言不符；M-01 `is_invited` 仍 401 invalid_grant 且 M-04 定位为入站头透传；§5 任一红线被违反 |
| **BLOCKED（未验证）** | §4 M-01 / M-02 / M-03 任一未执行，或 §3.3 H 断言尚未补实测值，或 M-04 取证不足——**真机未做 = 未验证**；此时 L1/S/H 结果**不得**被表述为「401 invalid_grant 已修复 / 登录已恢复正常」 |

> **本轮判定：PASS**（2026-12-09 14:10）：6.1 三态全部勾选，§5 R-01~R-06 无违反，§4 真机由用户签收通过。TASK-0119 可归档。

### 6.3 已知边界（需主理人知悉）

- **H-05 未重复发真实邮件**：auth 路径本轮以静态契约 + TASK-0117 既有线上黑盒基线为依据；真机 M-01 已实际覆盖新验证码发码/验码/换票链路，用户确认通过，故不再单独标 CONCERNS。
- **RPC 黑盒不能用 `sharecode=` 拼在 URL 上**：relay 会把它作为 PostgREST filter 透传得到 `DATABASE_PGRST100`；应使用浏览器复制的 `__wb_rsc` cookie，与真机请求形态一致。
- §3.2 静态门禁是**文本契约**（grep/diff），只能证明语句形态，不能证明控制流语义；最终以 §4 真机结果为准。
- E-1 的 token JWT 摘要显示 2 小时有效，§4 必须重新收码；本文未记录任何完整 token / refresh_token / access-key / 分享码明文。
- 本报告为 advisory 质量门；最终发布签字由主理人人工审批，高影响动作不自动执行。

---

**变更记录**：
- v1.0（TASK-0119，quality-lead 严守真）——基于主理人独立实测证据（E-1~E-6，含「同一 token 直连 200 / 经 relay 401 / 无 token 经 relay 仍 401」三条独立证据）与只读源码分析编写。实测基线：Node 双目录均 **165/165**、Python venv **Ran 16 tests / OK**；H 断言当时为占位，真机未做。
- v1.1（主理人补测）——工程修复发布后，主理人独立复跑 Node 双目录 **170/170**、Python **23/23**、双镜像 diff 为空；线上 H-01 42501、H-02 200 true、H-03 401 invalid_grant（无效自定义 token）、H-04 200 true（忽略注入头）、H-06 线上脚本与本地逐字一致、H-07 首页/登录页/health 全 200；H-05 静态契约通过、真机覆盖待用户执行。任务门控维持「待真机验收」，未提前判 PASS。
- v1.2（缓存事故根因补测）——真机出现 `DATABASE_42501`，定位为 SW cache-first 仍用 v7 旧 `cloud.js`；双镜像 `sw.js` 升 `yaya-cache-v8`、`SHELL_CORE` 与页面/模块 import 统一加 `?v=8`，两份契约测试同步放宽版本参数。复跑 Node 170/170×2、Python 23/23、diff 为空；重新发布后 H-08 命中 v8 与全部版本化引用，H-02 复验仍 200 true。真机 M-01~M-03 仍待用户执行。
- v1.3（真机签收 / 归档）——2026-12-09 14:10 用户会话确认「真机通过了」，M-01~M-03 完成；6.1 三态全勾、§5 六条红线无违反，门控由「待真机验收」转 **PASS**，TASK-0119 归档。
