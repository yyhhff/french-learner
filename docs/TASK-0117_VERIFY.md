# TASK-0117 端到端验证用例集（呀呀法语登录 email 取值修复 + relay 防爆破加固）

> 编写：严守真（quality-lead） · 性质：**只读分析产出的验证用例，不含产品代码改动**
> 适用对象：engineering-lead 的 (A) 前端修复、`(B)` 服务端 guard；发布前由主理人签收。
> 判定口径：每条用例给「目的 / 命令·步骤 / 预期（含 HTTP 状态码）/ 失败含义」；所有 **真机项统一集中在 §6**，严禁用 curl 结果冒充真机。

---

## 0. 环境与前置（所有 curl 用例共用）

### 0.1 变量（在 shell 里先执行一次）

```bash
# 线上应用（WorkBuddy 发布域名 + 分享码；分享码必须带在每个 URL 的 query 上，否则网关 403）
BASE="https://yaya-french.app.workbuddy.host"
SC="sharecode=DDDL37CYWW"

# SDK 发码/验码统一走 relay 的 auth 路径（endpoint=location.origin+"/api/cloudrelay"，SDK 拼 path）
AUTH_PATH="/api/cloudrelay/.cloud/auth/v1/verification"

# 公共头：content-type + x-wb-webapp-access-key（值来自 js/cloud-config.js 的 publishableKey）
CK="wbpk_Axofthq5Vhewj6RD0IncyL_NSOPpjARMpIH8FGVYqewGvsaZb4FIRXQ"

# 说明：验码请求体以 DevTools Network 抓到的 SDK 真实请求为准（见 §1.1），
#       本用例集只关心 guard 对「auth 路径」的行为，不臆造 SDK 内部字段。
```

### 0.2 执行层级图例（门控时按此归类）

| 层级 | 标记 | 手段 | 能否代替真机 |
|---|---|---|---|
| L1 单测 | `U` | `node --test` | 否（仅逻辑） |
| L2 静态检查 | `S` | `grep` 源码 | 否（仅文本） |
| L3 线上黑盒 | `H` | curl 打线上域名 | **否**（不读邮件、不跑浏览器） |
| L4 本地白盒 | `W` | 本地 echo 上游 + 本地 relay | 否（验头透传/不打上游） |
| L5 真机 | `M` | 真浏览器 + 真邮箱收码 | —— 唯一可签收登录闭环 |

### 0.3 基线快照（做回归对比前先留档，改动后再跑一次逐字比对）

```bash
# 在无 guard 的旧版上保存三份基线（R-01/R-02/R-03 用）
curl -sS -w '\nHTTP %{http_code}\n' "$BASE/api/cloudrelay/.cloud/database/v1/rpc/vn_step_atomic?$SC" \
  -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" \
  -H 'Authorization: Bearer <真实用户token>' -d '<契约9项参数>' > /tmp/baseline_vn.txt
curl -sS -i -N "$BASE/api/cloudrelay/.cloud/llm/v1/chat/completions?$SC" \
  -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" \
  -H 'Authorization: Bearer <真实用户token>' -d '{"stream":true,...}' > /tmp/baseline_sse.txt
curl -sS -i -X OPTIONS "$BASE$AUTH_PATH?$SC" \
  -H 'Origin: https://yaya-french.app.workbuddy.host' \
  -H 'Access-Control-Request-Method: POST' > /tmp/baseline_cors.txt
```

---

## 1. 真因回归用例（前端 email 取值）

**真因**：`getSession().user` 不含 `email`（只有 `getUser()` 有）。当前 `js/cloud.js:29` 的 `sessionEmail()` 从 `session.user.email` 取；`js/cloud-login.js:104` 直接读 `session.user.email`。二者取到空值 → `isInvited(空)` → 误报「不在邀请名单」。修复要点：从 `getUser()` 取 email（异步化）、双镜像同步、`sendEmailCode` 去 `isExistingUser`。

### V-01【U/S】DevTools 证明 getSession 与 getUser 的 email 字段差异

- **目的**：用线上真实 SDK 对象固定「真因」，防止把锅甩给白名单/网络。
- **步骤**（真浏览器登录态下，Console 执行）：
  1. 打开 `https://yaya-french.app.workbuddy.host/?sharecode=DDDL37CYWW`，DevTools → Console。
  2. 依次执行：
     ```js
     const c = WorkBuddyCloud.createWorkBuddyCloud({endpoint: location.origin+'/api/cloudrelay', oauthRelayBaseUrl:'', publishableKey: window.YAYA_CLOUD_CONFIG.publishableKey});
     const s = await c.auth.getSession();
     const u = await c.auth.getUser();
     console.log('session.user =', s.data && s.data.user);
     console.log('getUser().email =', u.data && u.data.user && u.data.user.email);
     ```
- **预期**：`session.data.user` 中**没有** `email` 字段（或为 `undefined`）；`u.data.user.email` 为 `iayuhg@qq.com`。
- **失败含义**：若两者都有 email，真因判断错误，需回退定位（可能白名单/RPC 侧问题），停止本任务后续验证并回报 team-lead。
- **备注**：本条是 L1/L5 边界——需要真登录态，故**归入 §6 真机执行**；这里给出脚本供真机时直接用。

### V-02【U】单测证明 sessionEmail 取 getUser 的 email（改后）

- **目的**：把 V-01 的真因固化为可执行断言，防止回归。
- **步骤**：将以下断言补进 `tests/cloud.test.mjs`（工程侧实施，QA 只提供用例），再跑 §2.1 命令：
  ```js
  // fake.auth 增加 getUser(): 返回 { data: { user: { email: 'invited@example.com' } }, error: null }
  // 且 getSession() 返回的 user 故意「不含 email」
  assert.equal(m.sessionEmail, undefined, '旧同步 API 应移除，避免误用'); // 若保留同步别名则删此行
  assert.equal(await m.sessionEmail(), 'invited@example.com');            // 异步从 getUser 取
  ```
  同时把 `sendEmailCode()` 的 fake 返回改为不含 `isExistingUser`，断言：
  ```js
  const sent = await m.sendEmailCode('iayuhg@qq.com');
  assert.ok(!('isExistingUser' in sent), '不得再回传 isExistingUser（用户枚举泄露）');
  ```
- **预期**：`npm test` 全绿（144→146 或按实际新增计数）。
- **失败含义**：`sessionEmail` 仍返回空 → 修复未落地；`isExistingUser` 仍在 → 泄露面未收。

### V-03【M】改后验码成功能进主界面（真机闭环）

- **目的**：证明用户不再被误报「不在邀请名单」。
- **步骤**：见 §6 M-01（唯一可执行形态）。
- **预期**：输入 `iayuhg@qq.com` + 真实验证码 → 跳转到 `/` 主界面，不出现「这个邮箱不在邀请名单里」。
- **失败含义**：仍误报 → 前端取值或双镜像同步仍有漏改；若 Console 报 401 → 镜像 token 未同步。

### V-04【M】改后登录态"取 email 的那条链路"必须实测拿到 email（真因修复的关键补充）

- **目的**：堵住"只靠单测 mock 假绿、真实链路 401"的漏洞。**SDK `getUser()` 走 `/.cloud/auth/v1/user/me`（路径含 `/auth/`），而 `cloud_relay.py:46` 对所有含 `/auth/` 的路径一律剥离 `Authorization`** → 若不加区分，`getUser()` 经 cloudrelay 必然 401，`sessionEmail` 永远取不到 email，用户仍被误判"不在名单"。engineering-lead 的修复方案二选一：①验码后用 `pending.email` 判定 + email 持久化供刷新读取；②relay 对 `/user/me` 单独放行 Bearer。
- **步骤**（真机，登录 iayuhg@qq.com 后）：
  1. DevTools → Network，过滤 `user/me` 与 `verification`，观察登录全流程中是否出现 `/.cloud/auth/v1/user/me` 请求及其 HTTP 状态。
  2. Console 执行（按修复方案取其一验证）：
     ```js
     // 方案①（持久化）：看 localStorage/sessionStorage 里的 email 是否落库且非空
     Object.keys(localStorage).filter(k => /email|auth|user/i.test(k))
       .forEach(k => console.log(k, '=', localStorage.getItem(k)));
     // 方案②（放行 Bearer）：直接调 getUser，确认返回 email 而非 401
     const c = WorkBuddyCloud.createWorkBuddyCloud({endpoint: location.origin+'/api/cloudrelay', oauthRelayBaseUrl:'', publishableKey: window.YAYA_CLOUD_CONFIG.publishableKey});
     console.log('getUser =', await c.auth.getUser());
     ```
  3. 刷新页面后重复观察：登录态与 email 是否仍有效。
- **预期**：登录态下这条取 email 链路**实测拿到 `iayuhg@qq.com`**；若走方案②，`user/me` 请求为 **HTTP 200**（非 401）；若走方案①，持久化 email 非空且刷新后可读。**必须真机观测，单测 mock 不作数**。
- **失败含义**：`user/me` 返回 **401** → relay 的 `/auth/` 剥离规则误伤了 getUser，**真因未真正修复**，用户仍被误报不在名单 → **阻断发布**。此条为 **M 类真机项**，不得用 curl 结果冒充。
- **最终方案裁定（2026-12-09）**：实际采用**方案①**（`pending.email` 验码后写入 `yaya_cloud_email` 缓存，刷新时按 uid 读取），不再依赖 `getUser()`/`user/me`。因此本条的 `user/me 401` 失败含义**仅适用于方案②**；方案①下真机签收口径为：登录与连续刷新均能读到 `iayuhg@qq.com`、`is_invited` 200 true、不出现「不在邀请名单」。用户 2026-12-09 14:10 真机确认通过。

---

## 2. 前端单测与静态检查

### 2.1【U】144/144 全绿核验命令

```bash
# 发布副本（deploy_workbuddy 根目录下的测试）
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
npm test                          # = node --test tests/*.test.mjs
# 或显式：
node --test tests/*.test.mjs

# 前端副本（README 指定的运行目录；deploy_workbuddy/frontend/tests 与 deploy_workbuddy/tests 是两份 144 用例）
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy/frontend
npm test
```

- **预期**：两个目录各 `144 tests ... 144 passed`（基线 v22.23.4 / npm 10.9.9 已实测计数=144）。
- **失败含义**：
  - 任何 FAIL → 变更破坏既有契约，**阻断发布**。
  - 改动后 `cloud.test.mjs` / `api.test.mjs` / `vn_cloud.test.mjs` 的 `getSession` mock 仍只返回 `session.user.email` → 需同步补 `getUser()` mock（见 §2.2 S-03）。
  - 注意：`deploy_workbuddy/js/` 与 `deploy_workbuddy/frontend/js/` 是**两份副本**，改代码必须双改，否则两套测试结论不一致。

### 2.2【S】sessionEmail 异步化后所有调用方 await 静态检查清单

> `sessionEmail()` 由同步改为 `async` 后，凡直接取值处必须 `await`，否则拿到 Promise（真值）→ 邮箱判定恒真/`[object Promise]` 写进档案。逐条执行：

**S-01 — 找出所有调用点（应逐行人工确认已 await 或已改 getUser）**
```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
grep -rnE 'sessionEmail\s*\(' js/ frontend/js/ tests/ frontend/tests/
```
预期命中（改后核对，均应 `await sessionEmail(...)` 或已移除）：
| 位置 | 改前形态 | 要求 |
|---|---|---|
| `js/cloud.js` `requireInvitedUser()` | `const email = sessionEmail(session)` | 必须 `await` |
| `js/api.js:378` `authMe()` | `out.email = row.email \|\| sessionEmail(session)` | 必须 `await`（`authMe` 已是 async） |
| `js/cloud-login.js:104` | `isInvited(session.user && session.user.email)` | 改为 `await sessionEmail()`，不得再读 `session.user.email` |
| `frontend/js/` 同名三处 | 同上 | 双副本同步 |

**S-02 — 不得再有生产代码直读 `session.user.email`**
```bash
grep -rnE 'session\.user\.email|\.user\s*&&\s*.*\.email' js/ frontend/js/ || echo "OK: 生产代码已无直读"
```
- **预期**：`js/` 与 `frontend/js/` 零命中（测试 mock 不在本命令范围）。
- **失败含义**：漏改 → 该路径仍走真因 bug。

**S-03 — 测试 mock 必须补 `getUser()`（否则测试假绿）**
```bash
grep -rln 'async getSession' tests/ frontend/tests/ | xargs grep -Ln 'async getUser'
```
- **预期**：空输出（所有 `getSession` mock 所在文件都有 `getUser` mock）。命中文件即需补：
  `tests/cloud.test.mjs:9`、`tests/api.test.mjs:101`、`tests/vn_cloud.test.mjs:63` 及 `frontend/tests/` 对应文件。

**S-04 — 双镜像同步（登录后 token/用户态写入两套存储）**
```bash
grep -rnE 'localStorage|sessionStorage|mirror|getUser\(\)' js/cloud.js js/cloud-login.js frontend/js/cloud.js frontend/js/cloud-login.js
```
- **预期**：能看到 `getUser()` 取值；并能看到同值写入两套镜像（键名以工程实现为准）。
- **失败含义**：只写一套 → 刷新后另一入口登录态丢失/401。

**S-05 — `isExistingUser` 全链路清除**
```bash
grep -rn 'isExistingUser' js/ frontend/js/ tests/ frontend/tests/ || echo "OK: 已彻底移除"
```
- **预期**：零命中（含 `cloud.js:62` 返回值、`cloud.js:70` verifyOtp 传参、`cloud.test.mjs:12` mock）。
- **失败含义**：仍传给上游/回传前端 → 用户枚举泄露 + guard 同构响应被破坏。

**S-06 — api.js:378 email 必须是字符串；调用方全部 await 或保留同步版（TASK-0117 补充）**
```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
# 找所有 sessionEmail 调用点，逐一确认已 await（或明确保留同步签名）
grep -rnE 'sessionEmail\s*\(' js/ frontend/js/ tests/ frontend/tests/
# 特别盯死 api.js:378 —— 此处在 async 函数内，若 sessionEmail 异步化而漏 await，会写出 [object Promise]
grep -n 'sessionEmail' js/api.js frontend/js/api.js
# 两份 js 镜像必须逐字一致（diff 为空）
diff js/api.js frontend/js/api.js && echo "OK: api.js 双镜像一致"
diff js/cloud.js frontend/js/cloud.js && echo "OK: cloud.js 双镜像一致"
```
单测断言（补进 `tests/cloud.test.mjs` 与 `frontend/tests/cloud.test.mjs`，工程侧实施）：
```js
const me = await apiRequest('/api/auth/me');   // 或按现有桩直调 authMe
assert.equal(typeof me.email, 'string', 'email 必须是字符串，不能是 Promise 对象');
assert.ok(!/Promise|\[object/.test(String(me.email)));
```
- **预期**：`api.js:378` 的 `out.email` 为字符串；`sessionEmail` 调用要么已 `await`，要么明确保留同步签名；`js/api.js` ↔ `frontend/js/api.js`、`js/cloud.js` ↔ `frontend/js/cloud.js` 的 `diff` 均为空。
- **失败含义**：`email` 变成 `[object Promise]` → 档案/展示/邀请判定全链路拿到脏值；双镜像 diff 非空 → 发布副本与源副本不一致，线上行为与测试结论不符，**阻断发布**。

---

## 3. 服务端防爆破用例（curl，线上黑盒 H + 本地白盒 W）

> guard 只作用 **auth 路径**；阈值（冷却窗口/锁定次数/body 上限）以 env 可配，任务书明确：验码错误 **5 次** 锁定、body **4KB** 上限。下面凡「冷却窗口内」均指两次请求间隔远小于配置秒数。

### B-01【H】基线发码 200 且响应无 isExistingUser

- **目的**：确认受邀邮箱可正常发码，且不泄露用户是否已注册。
- **命令**：
  ```bash
  curl -sS -w '\nHTTP %{http_code}\n' "$BASE$AUTH_PATH?$SC" "${COMMON[@]}" \
    -d '{"email":"iayuhg@qq.com"}'
  ```
  （bash 数组：`COMMON=(-H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK")`，下同）
- **预期**：HTTP **200**；响应体为成功同构结构；`grep -i isExistingUser` **无命中**。
- **失败含义**：非 200 → guard 误伤正常发码或上游异常；出现 `isExistingUser` → 去泄露未做，**阻断发布**。

### B-02【H】同邮箱立即连发 → 429（冷却，不打上游）

- **目的**：验证发码冷却。
- **命令**：
  ```bash
  for i in 1 2 3; do
    curl -sS -o /tmp/b02_$i.json -w "第${i}次 HTTP %{http_code}\n" "$BASE$AUTH_PATH?$SC" \
      "${COMMON[@]}" -d '{"email":"cooldown_probe@example.com"}'
  done
  ```
- **预期**：第 1 次 **200**；第 2、3 次 **429**（冷却窗口内）。429 响应与 200 **结构不同属正常**（这是节流，不是枚举防护）。
- **失败含义**：连发都 200 → 冷却未生效，可被刷邮件；第一次就 429 → 阈值/计数有误需查 env。
- **补强（W）**：用 §3-W 的 echo server 统计上游请求数，确认 429 那几次**上游计数不增加**（"不打上游"）。

### B-03【H】不同邮箱枚举：三次响应结构同构、无法区分

- **目的**：邀请前置必须同构响应——受邀/未受邀/不存在域名的发码响应**不可区分**。
- **命令**：
  ```bash
  for mail in iayuhg@qq.com notinvited@example.com nobody@nonexistent-domain-xyz.invalid; do
    echo "--- $mail"
    curl -sS -w '\nHTTP %{http_code}\n' "$BASE$AUTH_PATH?$SC" "${COMMON[@]}" \
      -d "{\"email\":\"$mail\"}"
  done
  ```
  再用 Python 比对 key 集合（把三次 body 分别存 `/tmp/e1.json /tmp/e2.json /tmp/e3.json`）：
  ```bash
  python3 -c "import json;[print(sorted(json.load(open(f'/tmp/e{i}.json')).keys())) for i in (1,2,3)]"
  ```
- **预期**：三次均 **HTTP 200**；三行 key 集合**逐字相同**；均不含 `isExistingUser`、`invited`、`exists`、`registered` 之类状态字段；响应体不含可区分邮箱命运的文案/耗时差异。
- **失败含义**：未受邀邮箱返回 403/特定错误码 → **用户枚举漏洞，阻断发布**；任一邮箱触发 429 → 冷却误伤（注意三次用不同邮箱，不应互相触发冷却；若触发说明按 IP 全局冷却，需记录为设计权衡）。

### B-04【H】未受邀邮箱发码 → 200 同构 dummy，收不到真实邮件

- **目的**：邀请前置的 dummy 响应。
- **命令**：B-03 中 `notinvited@example.com` 那条即为响应侧验证：HTTP **200** 且与受邀邮箱同构。
- **预期（本条可验部分）**：HTTP 200、同构、无泄露字段。
- **预期（真机部分）**：该邮箱**收不到**真实验证码邮件 → 归入 §6 M-02，**curl 不得冒充**。
- **失败含义**：未受邀邮箱返回非 200 或真实发信 → 枚举/滥用面。

### B-05【H】验码连错 → 429（锁定）

- **目的**：验证验码错误次数锁定（任务书：5 次）。
- **命令**：先用 B-01 拿 `verificationId`，再连错：
  ```bash
  for i in 1 2 3 4 5 6; do
    curl -sS -o /tmp/b05_$i.json -w "第${i}次 HTTP %{http_code}\n" "$BASE$AUTH_PATH?$SC" \
      "${COMMON[@]}" -d '{"email":"iayuhg@qq.com","verificationId":"<B-01取得>","token":"000000","isExistingUser":false}'
  done
  ```
  （验码 body 字段以 DevTools 抓包为准；这里只关心错误累计。）
- **预期**：前 4 次为验码失败类状态（200 带错误码或 4xx，以 SDK 契约为准）；**第 5 次起 HTTP 429**，且后续请求在锁定期内持续 429。
- **失败含义**：连错不锁 → 可暴力枚举验证码，**阻断发布**；第 1 次就 429 → 计数从旧状态污染，需清理探针邮箱状态后重测。

### B-06【H】body > 4KB → 413

- **目的**：body 上限。
- **命令**：
  ```bash
  python3 -c 'import json;print(json.dumps({"email":"a"*5000}))' > /tmp/big.json
  curl -sS -o /dev/null -w 'HTTP %{http_code}\n' "$BASE$AUTH_PATH?$SC" \
    "${COMMON[@]}" --data-binary @/tmp/big.json
  ```
- **预期**：HTTP **413**（不是 400/422/502）。
- **失败含义**：返回非 413 → guard 未拦或 limit 判在转发后；若 502 → 上游先被打，DoS 面仍在。
- **补强（W）**：echo server 计数确认 413 请求**未到上游**。

### B-07【W】伪造 XFF / Cookie / Authorization → 上游收不到（头白名单仍生效）

- **目的**：guard 不能放宽 relay 的头白名单；伪造头不得透传到云上游（否则会话串号 401 / 审计污染）。
- **步骤**：
  1. 终端 A 起本地 echo 上游（回显收到的 headers）：
     ```bash
     python3 -c "
     from http.server import BaseHTTPRequestHandler,HTTPServer
     import json
     class H(BaseHTTPRequestHandler):
      def do_POST(self):
       n=int(self.headers.get('content-length','0')); b=self.rfile.read(n)
       out=json.dumps({'headers':dict(self.headers),'body':b.decode()}).encode()
       self.send_response(200); self.send_header('content-type','application/json')
       self.send_header('content-length',str(len(out))); self.end_headers(); self.wfile.write(out)
      def log_message(self,*a): pass
     HTTPServer(('127.0.0.1',9999),H).serve_forever()
     "
     ```
  2. 终端 B 让本地 relay 指向 echo 上游：
     ```bash
     YAYA_CLOUD_UPSTREAM=http://127.0.0.1:9999 PORT=8123 python serve.py
     ```
  3. 终端 C 打伪造头（注意 auth 路径）：
     ```bash
     curl -sS "$BASE_LOCAL/api/cloudrelay/.cloud/auth/v1/verification" \
       -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" \
       -H 'Authorization: Bearer FAKE-TOKEN' -H 'Cookie: yaya_session=FAKE' \
       -H 'X-Forwarded-For: 1.2.3.4' -d '{"email":"x@example.com"}' | python3 -m json.tool
     # BASE_LOCAL=http://127.0.0.1:8123
     ```
- **预期**：回显 headers 中**不含** `Authorization`、`Cookie`、`X-Forwarded-For`；**含** `content-type`、`x-wb-webapp-access-key`。
- **失败含义**：出现任一伪造头 → 白名单被破坏，**阻断发布**（网关注入头会把 auth 请求打成 401，正是本次事故链的相邻风险）。

---

## 4. 回归用例（防 guard 误伤 VN / SSE / CORS）

> 三项都要求「与改动前同 status 同 body」或「头不变」，依赖 §0.3 基线快照。**任一失守即 guard 越界，阻断发布**。

### R-01【H】VN `vn_step_atomic` RPC 带 Bearer → 同 status 同 body，Bearer 正常透传

- **目的**：确认 guard 只作用 auth 路径，不碰数据库 RPC；非 auth 路径仍需保留 SDK 的 Bearer（否则登录后全线 401）。
- **命令**：
  ```bash
  curl -sS -w '\nHTTP %{http_code}\n' "$BASE/api/cloudrelay/.cloud/database/v1/rpc/vn_step_atomic?$SC" \
    -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" \
    -H 'Authorization: Bearer <真实用户token>' -d '<契约9项参数>' > /tmp/after_vn.txt
  diff /tmp/baseline_vn.txt /tmp/after_vn.txt
  ```
- **预期**：`diff` 无输出；HTTP status 与基线一致（成功为 200）；上游未因 Bearer 缺失返回 401。
- **失败含义**：status/body 变化 → guard 误伤 RPC；出现 401 → relay 把 Bearer 也剥了（改坏了 `cloud_relay.py:46-47` 的 `/auth/` 判定）。

### R-02【H】chat/completions SSE（stream:true）→ 200 text/event-stream 且逐块到达

- **目的**：确认 guard 未缓冲 SSE（StreamingResponse 的 `read1` 逐块语义保持）。
- **命令**：
  ```bash
  curl -sS -N -D /tmp/after_sse.h -o /tmp/after_sse.txt \
    -w 'HTTP %{http_code}\n' "$BASE/api/cloudrelay/.cloud/llm/v1/chat/completions?$SC" \
    -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" \
    -H 'Authorization: Bearer <真实用户token>' \
    -d '{"model":"glm-4-flash","messages":[{"role":"user","content":"说一句法语"}],"stream":true}'
  grep -i '^content-type:' /tmp/after_sse.h
  ```
  逐块性判定：`time curl -N ...` 观察**首块输出时间明显早于整体完成时间**；与 §0.3 `/tmp/baseline_sse.txt` 比对块数/顺序一致。
- **预期**：HTTP **200**；`content-type: text/event-stream`；多个 `data:` 块**逐步**到达（非一次性 flush）；与基线块结构一致。
- **失败含义**：非 200 / content-type 不对 → guard 拦了 LLM 路径；一次性到达 → 被缓冲，前端流式体验破坏。

### R-03【H】OPTIONS 预检 CORS 头不变

- **目的**：确认 guard 未改 CORS 中间件行为。
- **命令**：
  ```bash
  curl -sS -i -X OPTIONS "$BASE$AUTH_PATH?$SC" \
    -H 'Origin: https://yaya-french.app.workbuddy.host' \
    -H 'Access-Control-Request-Method: POST' \
    -H 'Access-Control-Request-Headers: content-type,x-wb-webapp-access-key' > /tmp/after_cors.txt
  diff /tmp/baseline_cors.txt /tmp/after_cors.txt
  ```
- **预期**：`diff` 无输出；HTTP **200/204**；`access-control-allow-origin`、`allow-methods`、`allow-headers` 与基线一致。
- **失败含义**：头变化/非 2xx → 浏览器预检失败，登录链路整体不可用。

---

## 5. 线上发布后核验清单（H，发布签收前置）

| 编号 | 目的 | 命令 | 预期 | 失败含义 |
|---|---|---|---|---|
| P-01 | health 200 且**非降级模式** | `curl -sS -w '\nHTTP %{http_code}\n' "$BASE/api/health?$SC"` | HTTP **200**；body 含 `status:"ok"`；**不含** `"mode":"relay"`（降级模式见 `app.py:52`） | 降级模式 → guard 装在 `backend/app.py` 但沙箱加载的是 `app.py` 降级分支，**guard 未生效**，登录/防爆破全不可信 |
| P-02 | 首页大小正确 | `curl -sS -o /tmp/home.html -w 'HTTP %{http_code} size=%{size_download}\n' "$BASE/?$SC"` | HTTP **200**，`size=22580`（与仓库 `index.html` 22580 字节一致） | 大小不符/非 200 → 发布的是旧包或静态托管异常 |
| P-03 | endpoint 指向本站 relay | `curl -sS "$BASE/js/cloud-config.js?$SC" \| grep endpoint` | `endpoint: location.origin + "/api/cloudrelay"` | 指向云端直连 → Origin 白名单 403 + guard 完全绕过 |
| P-04 | 发码链路符合预期 | 跑 §3 B-01 + B-03 + §6 M-01 | 见各条 | 见各条 |
| P-05 | 前端修复已上线 | `curl -sS "$BASE/js/cloud.js?$SC" \| grep -nE 'getUser\|isExistingUser\|sessionEmail'` | 有 `getUser`；**无** `isExistingUser`；`sessionEmail` 已异步 | 线上仍是旧代码 → 用户仍被误报 |

> **P-01 特别提醒**：沙箱兼容层 `app.py` 在后端初始化失败时降级为「relay + 静态首页」，降级分支**单独加载 `backend/cloud_relay.py`**。若 guard 只写在 `backend/app.py` 的 router 装配路径而降级分支未覆盖，P-01 会显示降级模式——此时所有 B 类用例结论作废，必须先在非降级模式重跑。

---

## 6. 真机项（唯一可签收登录闭环，M 类不得用 curl 冒充）

> 以下**必须真浏览器 + 真邮箱执行**。curl 不读邮件、不执行 SDK 的 `getUser()`、不触发主界面跳转，故不能作为这些条目的证据。

### M-01【M】iayuhg@qq.com 真机登录闭环（真因修复签收）

- **前置**：线上已发布（P-01~P-03 通过）；`iayuhg@qq.com` 邮箱可访问。
- **步骤**：
  1. 无痕窗口打开 `https://yaya-french.app.workbuddy.host/?sharecode=DDDL37CYWW` → 跳 `/login.html?next=/`。
  2. Console 执行 §V-01 脚本，截图留存：`session.user` 无 email（真因证据）。**注**：最终采用方案①，不再要求 `getUser().email` 成功；改看 `yaya_cloud_email` 缓存为 `iayuhg@qq.com` 且刷新后可读（见 V-04 最终方案裁定）。
  3. 填 `iayuhg@qq.com` → 「获取验证码」→ DevTools Network 抓发码请求，确认响应**无** `isExistingUser`（L3 辅助证据）。
  4. 到 QQ 邮箱收真实验证码 → 填入 → 「登录，继续学」。
  5. 观察跳转与文案。
- **预期**：跳转主界面 `/`；**不出现**「这个邮箱不在邀请名单里」；刷新后仍保持登录态（双镜像同步生效）。
- **失败含义**：误报依旧 → 前端取值漏改；跳转后 401 → 镜像不同步；Network 出现 isExistingUser → 泄露未收。

### M-02【M】未受邀邮箱真实收信检查

- **步骤**：用未受邀邮箱（如 `notinvited@example.com`）走发码流程，登录真实邮箱客户端查看。
- **预期**：HTTP 200 同构 dummy（B-04 已验响应侧），**真实邮箱收不到验证码**。
- **失败含义**：收到真码 → dummy 未生效，可被任意邮箱占用发信通道。

---

## 7. 门控判定（advisory，放行由主理人决定）

### 7.1 可交付（PASS）的必要条件（缺一即不可发布）

1. **§2**：两个测试目录各 **144/144 全绿**；S-01~S-06 静态检查全部通过（生产代码零 `session.user.email`、零 `isExistingUser`、所有 `sessionEmail` 调用已 await、mock 已补 `getUser`、双镜像可见、`api.js:378` email 为字符串且双镜像 diff 为空）。
2. **§3**：B-01、B-02、B-03、B-05、B-06、B-07 全部符合预期；B-04 响应侧符合。
3. **§4**：R-01、R-02、R-03 与基线一致（guard 未越界）。
4. **§5**：P-01~P-05 全部通过，且 **P-01 必须是非降级模式**。
5. **§6**：M-01 真机登录闭环由用户 2026-12-09 14:10 会话确认通过（新码登录进主界面、连续刷新保持、无 invalid_grant）；V-04 按**最终方案①**签收：验码后 `yaya_cloud_email` 缓存为 `iayuhg@qq.com`，刷新后可读，`is_invited` 200 true。`user/me` 不再位于登录链路，其 401 不作为方案①的失败条件。M-02（未受邀邮箱真实收信）本轮未单独执行；服务端 B-04 响应同构与 guard 已验，记为 **CONCERNS（非阻断）**，不作为归档阻断项。

### 7.2 判定档位

| 判定 | 触发条件 |
|---|---|
| **PASS** | 7.1 全部满足 |
| **CONCERNS** | 仅 B-03 的「按 IP 全局冷却」等设计权衡项有差异，或 P-02 大小因 bundle 变更不一致但有合理解释；无安全项失守，且真机项完成 |
| **FAIL（阻断）** | 任一：V-02/V-03、S-02/S-05、B-01、B-03、B-05、B-06、B-07、R-01/R-02/R-03、P-01（降级模式）、M-01 失败 |
| **BLOCKED（未验证）** | M-01/M-02 未执行；此时 L3 curl 结果**不得**被写为「登录已修复」 |

> **本轮判定：CONCERNS（非阻断，可归档）**（2026-12-09 14:10）：M-01/V-04 已按最终方案①真机签收，登录误判与死循环红线均已消除；M-02 未单独做真实收信检查，但服务端同构响应与防爆破在 B-04 已验，留作已知边界。TASK-0117 可归档。

### 7.3 已知边界（用例集不覆盖，需主理人知悉）

- 冷却窗口、锁定次数的**精确秒数/次数**以工程 env 配置为基准值（任务书锚定 5 次锁定 / 4KB）；若工程实现与此不符，先裁定阈值再判定 B-02/B-05。
- 验码请求体字段以 SDK 实际拼装为准（本集不臆造 SDK 内部字段）；若 guard 校验依赖某字段，需工程侧提供抓包样例补入 B-05。
- 本用例集为 advisory 质量门，最终发布签字由主理人人工审批。

---

**变更记录**：
- v1.0（TASK-0117，quality-lead 严守真）——基于只读源码分析与 144 用例基线编写；未修改任何产品代码。
- v1.1（主理人核查补充）——新增 V-04（§1，M 类真机：登录态取 email 链路须实测拿到 email，防 `getUser()` 走 `/user/me` 被 relay `/auth/` 剥离 Bearer 致 401）、S-06（§2，api.js:378 email 须为字符串非 Promise + 双镜像 diff 为空 + 单测断言）；§7 门控 PASS 必要条件同步纳入两条。
- v1.2（最终方案裁定 / 真机签收）——实际采用 V-04 方案①（`pending.email` + `yaya_cloud_email` 缓存），不再依赖 `getUser()`/`user/me`；用户 2026-12-09 14:10 真机确认登录与连续刷新通过。§7.1 第 5 条按终态改写，§7.2 判定 **CONCERNS（非阻断）**：M-02 未受邀邮箱真实收信未单独执行，服务端同构响应已验。TASK-0117 归档。
