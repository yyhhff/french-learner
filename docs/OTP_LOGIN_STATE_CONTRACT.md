# OTP 登录状态机契约（TASK-0120）

> 编写：严守真（quality-lead） · 性质：**契约文档 + 浏览器级 E2E 验收口径，不含产品代码改动、不改测试代码、不改任务看板、不发布、不提交 Git**
> 适用对象：OTP 五步链路第一步「验码态（`verificationId` + `isExistingUser`）」从**只读内存**升级为**会话级持久化**后的验收依据；同时固化限流可观测性与发码防抖的契约。
> 门控性质：**advisory 质量门**——本文给判定，最终放行由主理人人工审批。
> 敏感值约定：全文**不写完整 token / 验证码 / 分享码 / 邮箱 / cookie**。一律占位：`<BASE_URL>`、`<SHARECODE>`、`<INVITED_EMAIL>`、`<OTP_CODE>`、`<REDACTED>`。取证只记 **URL path + 状态码 + 错误 code**，头名可记、值一律 `<REDACTED>`。

---

## 0. 背景与定位（为什么要这份契约）

用户真机反馈两类现象：

1. `rate_limited`（「验证码发送太频繁」）——发码侧限流命中；
2. **发码失败后前端不让填写验证码提交登录**——因为第一步的 `pending` 只存在 JS 内存，一旦发码失败/限流/刷新/误关，验码态即丢，前端把「验证码输入框 + 登录按钮」锁死在 disabled。

根因定位（主理人确诊）：OTP 五步链路中，**第一步产出的 `verificationId` + `isExistingUser` 只存内存 `pending`**（修复前基线：三份 `cloud-login.js` 均为 `let pending = null`；本轮修复范围按授权为 `js/`+`frontend/js/` 双镜像，第三目录见 OPEN-1），限流 / 刷新 / 误关页面即丢；其余四步已在 TASK-0117 / 0118 / 0119 / SW v8 修复。

四层修复方案（用户已确认）：

| 层 | 方案 | 归属 |
|---|---|---|
| ① | 验码态持久化：`sessionStorage`，15 分钟 TTL，429 不清空 | 工程实现 |
| ② | 限流 429 带 `retry_after` + `window`，前端倒计时 | 工程实现 |
| ③ | 发码 60 秒防抖 | 工程实现 |
| ④ | 主理人浏览器会话真机验收 + 本状态机契约 + 浏览器级 E2E | 本文 / `tests/e2e/otp_login.e2e.sh` |

**核心判定**：第二步「验码」的输入凭证能否在第一步中断后**被恢复**，是本轮唯一的功能成败点。任何「只读内存作为唯一来源」的实现都不满足本契约。

---

## 1. 五步状态机

### 1.1 状态转移图

```mermaid
stateDiagram-v2
    [*] --> S0_empty: 打开登录页 / boot()
    S0_empty --> S1_pending: ① 发码成功<br/>产出 verificationId+isExistingUser
    S1_pending --> S2_verified: ② 验码成功<br/>产出 session
    S2_verified --> S3_bound: ③ 绑邮箱<br/>rememberCloudEmail(session,email)
    S3_bound --> S4_invited: ④ 判名单 isInvited=true
    S4_invited --> S5_main: ⑤ location.replace(next)
    S5_main --> [*]: 进入主界面

    S0_empty --> S0_empty: 发码 429 / 失败（无 pending 可留）
    S1_pending --> S1_pending: 429 限流（保留 pending 不清空）
    S1_pending --> S1_pending: 码错/过期（文案①，保留 pending）
    S3_bound --> S3_bound: 名单 RPC 失败（文案②，保留 bound）
    S3_bound --> S6_notinvited: 不在名单 → signOut（文案③）
    S1_pending --> S7_interrupted: 刷新 / 误关重开
    S7_interrupted --> S1_pending: 从 sessionStorage 恢复（TTL 内）
    S7_interrupted --> S0_empty: 无持久化态 / 超 15 分钟
```

### 1.2 逐步契约表（每步五要素）

| 步 | 名称 | 输入凭证 | 产出 | 持久化位置 | 失效条件 | 中断恢复路径 |
|---|---|---|---|---|---|---|
| ① | 发码 `sendEmailCode(email)` | 邀请邮箱 `<INVITED_EMAIL>` | `verificationId`、`isExistingUser`（+ `email`） | **`sessionStorage['yaya_pending_otp']`**（持久化）；内存 `pending` 仅作运行期镜像，不得作唯一来源 | 超过 15 分钟 TTL；用户主动换邮箱重发；验码成功即消费 | 限流/刷新/误关后从 `yaya_pending_otp` 读回，恢复「可填码、可登录」态（见 §3） |
| ② | 验码 `verifyEmailCode(pending, otp)` | ①的 `verificationId` + 用户 `<OTP_CODE>` | 完整 `session`（不再二次 `getSession()`） | session 由 SDK 管理；验码成功后**清除** `yaya_pending_otp` | 码错/过期；`verificationId` 失效（统一文案①，不泄露差异） | 保留 pending，用户可重试填码；pending 从 §1 存储读回 |
| ③ | 绑邮箱 `rememberCloudEmail(session, email)` | ②的 `session` + 已验证邮箱 | 本地 email↔uid 缓存 | 既有本地 email 缓存（`cloud.js` 既有机制） | `signOut()` 清理（未受邀分支） | 依赖 ② 的 session；刷新后由 `boot()` 的完整登录态判定接管 |
| ④ | 判名单 `isInvited(email)` | 已验证邮箱 | `true`/`false` | 不落本地（权威判定在云端） | RPC/网络失败→文案②；返回 false→文案③ | 名单 RPC 失败不误报验证码错；刷新后走云端权威判定 |
| ⑤ | 进主界面 `location.replace(next)` | ④ `true` + 完整登录态 | 跳转 `next`（受 `safeNext` 收口） | —— | `next` 自指 `/login.html` 等由 `safeNext` 拦截 | 刷新后 `boot()` 若判定完整登录态，直接 `replace(next)` |

> **红线提醒**：③ 必须在 ④ 之前完成（TASK-0117 既有约定）——即使名单 RPC 失败，刷新后 `requireInvitedUser` 也能读到 email 走云端权威判定，不会落到 `no-email` 死循环。

---

## 2. 验码态字段定义（§1 第一步持久化契约）

### 2.1 存储位置与键

- 载体：**`sessionStorage`**（会话级，关标签页即由浏览器回收；不用 `localStorage` 避免跨会话残留 token 面）。
- 键名：**`yaya_pending_otp`**（固定；授权范围内的两份镜像 `js/`、`frontend/js/` 必须逐字一致。第三目录 `deploy_workbuddy_cloud/` 是否纳入本轮属授权问题，见 §5 R-07 OPEN ITEM）。
- 写入时机：① 发码成功、拿到 `verificationId` 后立即写。
- 读取时机：登录页 `boot()` 初始化、② 验码点击前校验 `email` 一致性。
- 清除时机：② 验码成功即消费清除；③ 未受邀 `signOut()`；TTL 命中；用户主动换邮箱重发。
- **429 不清空**：发码返回 429 时，若已有有效 pending（手头旧码），**保留** `yaya_pending_otp`，只是不允许再发新码（倒计时），旧码仍可用于验码。

### 2.2 值结构

```json
{
  "email": "<INVITED_EMAIL>",
  "verificationId": "<REDACTED>",
  "isExistingUser": false,
  "issuedAt": 1733769600000
}
```

| 字段 | 类型 | 语义 | 校验 |
|---|---|---|---|
| `email` | string | 发码所用邀请邮箱（规范化后） | 与输入框当前值比对，不一致提示「请先获取当前邮箱的验证码」 |
| `verificationId` | string | ② 验码必传凭证 | 非空；真实值不落日志、不入文档 |
| `isExistingUser` | boolean | SDK 返回的是否已有用户位（决定 signIn/signUp 路由） | 布尔，缺省按 `false` 处理 |
| `issuedAt` | number | 写入时刻 epoch **毫秒** | 用于 TTL 判定；`now - issuedAt > 900000` 即失效 |

### 2.3 TTL 与失效

- TTL = **15 分钟 = 900 秒 = 900000 毫秒**（与 `relay_guard.py` 的 `verify_window` 对齐）。
- 读回时先判 TTL：超时则删除键、回落 `S0_empty`（提示重新获取验证码）。
- **内存不得作为唯一来源**：`let pending` 只能是 `yaya_pending_otp` 的运行期镜像；页面刷新/脚本重载后必须能从 `sessionStorage` 重建 `pending`，否则判 FAIL（见 §6 R-07）。
- 存储写入异常（隐私模式/`QuotaExceeded`）：**静默降级**为纯内存态但**不阻断**当前页验码流程。本轮**不设**专用 observability 降级标记、不补 `console.warn`（team-lead 已裁决，静默降级即为最终实现）；任何情况下均不得打印字段值。此路径不纳入门控判定，不因缺少日志而判 FAIL。

---

## 3. 三类中止场景恢复矩阵

| 场景 | 触发 | pending 来源 | 恢复动作 | 预期结果 | 判定 |
|---|---|---|---|---|---|
| **A. 限流中手头旧码** | 用户已收到码，再点发码命中 429；或上一轮发码成功但页面提示限流 | `sessionStorage['yaya_pending_otp']`（上轮写入） | ① 429 响应带 `retry_after`/`window` → 前端发码按钮进入倒计时并禁用；② **不清空** pending，验证码输入框保持可填、登录按钮保持可用；③ 用户填手头旧码直接走 ② 验码 | 旧码在 TTL 内可正常登录；不再出现「发码失败后无法填码」；倒计时结束后按钮恢复 | PASS  iff 旧码可登录且按钮态正确 |
| **B. 刷新页面** | 用户拿到码后按 F5 / 页面自动重载 | `sessionStorage['yaya_pending_otp']`（同标签页会话保留） | `boot()` 先读 `yaya_pending_otp`：TTL 内 → 重建 `pending`、放开输入框与登录按钮；超 TTL → 清键回落 `S0_empty`；恢复时按**当前邮箱**判定——邮箱框为空则登录按钮保持禁用，用户填入/浏览器自动填充后解锁 | 15 分钟内刷新，仍可直接填码登录，无需重新发码 | PASS  iff TTL 内刷新后一次填码成功 |
| **C. 误关重开** | 用户关掉标签页后从分享链接重新打开（**新会话**） | 无（sessionStorage 随标签页回收） | 走 `S0_empty`：**必须重新发码** → 写 `yaya_pending_otp` → 新码登录 | 需重新发码（符合会话级持久化预期）；不发码不得卡死填码态；不再报「请先获取当前邮箱的验证码」时永久锁死 | PASS  iff 重新发码后可正常登录 |

> 说明 1：C 与 A/B 的差别是**会话边界**。sessionStorage 不跨标签页是设计使然，不应被误判为缺陷；契约要求的是「同会话内限流/刷新不丢验码态」。
> 说明 2（B 防串号）：刷新恢复按「当前邮箱」比对 `pending.email`——邮箱框为空时按钮保持禁用，填入或被浏览器自动填充后解锁。这是**防串号设计，不是缺陷**，不得据此判 FAIL。
> 说明 3（C 真机口径）：**场景 C 必须重新发码**是会话级持久化的设计边界。真机验收时若用户处于场景 C、手里握着旧码，**不得直接判 FAIL**——应先请用户重新发码，用新码走登录闭环；只有「重新发码后仍无法登录」才算 FAIL。

---

## 4. 限流窗口表与 429 字段语义

### 4.1 窗口表（`relay_guard.py` 现值，脱敏后的契约口径）

| 窗口 | 阈值 | 命中标识 `block_reason` | 环境变量 | 客户端表现 |
|---|---|---|---|---|
| 发码冷却 | 同邮箱/IP 上次发码后 **60 秒**内不得再发 | `send_cooldown` | `YAYA_RELAY_SEND_COOLDOWN_SECONDS=60` | 发码按钮倒计时 60s，禁用 |
| 发码短窗 | **10 分钟**内最多 **3 次** | `send_rate_limit` | `YAYA_RELAY_SEND_WINDOW_SHORT_SECONDS=600` / `MAX_PER_10MIN=3` | 429 + `retry_after`，倒计时到窗口释放 |
| 发码长窗 | **1 小时**内最多 **5 次** | `send_rate_limit` | `YAYA_RELAY_SEND_WINDOW_LONG_SECONDS=3600` / `MAX_PER_HOUR=5` | 429 + `retry_after`，倒计时到窗口释放 |
| 验码窗口 | 验码尝试 **15 分钟**滑窗 | `verify_locked` | `YAYA_RELAY_VERIFY_WINDOW_SECONDS=900` | 429，`{error,message}`（**本轮不增字段**，见下）；文案「尝试次数过多，请稍后再试」 |

> 邮箱与 IP 双桶独立计数，任一桶命中即拦截（现有实现不变）。

> **口径说明**：依 team-lead 任务书「其余 guard 行为（含验码锁定）不变」，`retry_after`/`window` **仅加在发码 `check_send` 的 429 分支**；验码锁定（`verify_locked`）429 维持 `{error,message}`，`window` 枚举**不含 `verify`**。前端倒计时只针对发码按钮，验码锁定沿用原文案与原等待方式。

### 4.2 429 响应体字段契约（本轮新增，工程实现对齐项）

现状 429 body 仅 `{"error","message"}`。本轮仅在 `relay_guard.py` **发码 `check_send` 的 429 分支**补下列两字段（验码锁定 `verify_locked` 不补），`cloud_relay.py` 的 `_guard_response` 保证原样透传：

```json
{
  "error": "rate_limited",
  "message": "验证码发送太频繁，请稍后再试",
  "retry_after": 42,
  "window": "short"
}
```

| 字段 | 类型 | 语义 | 消费方 |
|---|---|---|---|
| `retry_after` | int（秒） | 自响应时刻起，客户端还应等待多少秒才能再次**发码**；等于「命中窗口的释放时刻 − now」向上取整，**最小 1**（工程实现口径，避免 0 秒导致前端立刻重试） | 前端发码按钮倒计时；归零后恢复可点 |
| `window` | string 枚举 | 命中的发码窗口类型：`cooldown` / `short` / `long`（**不含 `verify`**）；用于 observability 与文案分支，不承载敏感值 | 前端区分文案 + 日志打点 |

**字段红线**：
- `retry_after`/`window` 只在**发码** 429 体出现；验码锁定 429 与非限流分支不得携带误导字段。
- 值必须来自服务端窗口计算，**不得由前端臆测**；前端只消费不生成。
- `cloud_relay.py` 对 guard 返回的 429 body **不得剥离/覆盖**这两个字段（回归红线 R-08）。
- 字段值均为非敏感值；`message` 沿用既有统一文案，不泄露是邮箱桶还是 IP 桶命中。

---

## 5. 与 TASK-0117 / 0118 / 0119 的边界与回归红线

本轮改动范围仅：`cloud.js` / `cloud-login.js` 双镜像的验码态持久化与发码防抖 + `relay_guard.py` 429 增字段 + `cloud_relay.py` 透传 + 对应单测（双目录 + Python）。**不得触碰以下既有契约**：

| 编号 | 回归红线 | 来源 | 核查手段 | 违反后果 |
|---|---|---|---|---|
| R-01 | **不得恢复入站 `Authorization` 透传**：非 auth 路径只能从 `x-yaya-cloud-token` 重建云端 `Authorization` | TASK-0119 | §3.2(a)(b) + 行为单测 + 真机 | 401 invalid_grant 复发，阻断发布 |
| R-02 | 不破坏 TASK-0117 **三段文案**：①「验证码不对或已过期，重新试一次吧～」②「暂时无法确认邀请资格，请稍后再试～」③「这个邮箱不在邀请名单里，暂时不能进入呀呀。」 | TASK-0117 | 双镜像 grep + 现有用例 + 真机观察 | 文案串位误导用户，阻断发布 |
| R-03 | 不破坏 **safeNext**（`auth.js` 双镜像）：`next` 自指 `/login.html` 防护、跳转统一收口 | TASK-0117 | `diff js/auth.js frontend/js/auth.js` + 用例全绿 | 死循环/跳转嵌套复发，阻断发布 |
| R-04 | auth 路径（verification / verify / signin）**不得带 `Authorization`**；OTP guard 与限流阈值不变 | TASK-0117/0119 | 静态核对 + Python 单测 | 发码/验码 401、限流失效，阻断发布 |
| R-05 | 不破坏 TASK-0118 **验码 session 直接复用 + boot 清理**：验码成功直接消费 `verifyEmailCode` 返回的 session、**不再二次 `getSession()`**；`boot()` 遇残留会话主动 `signOut()` | TASK-0118 | 双镜像 grep + 用例 + 连续刷新 | invalid_grant（旧会话续期）复发，阻断发布 |
| R-06 | `is_invited` 权威判定与白名单逻辑不变；本轮不改名单判定语义 | TASK-0117/0119 | `git diff relay_guard.py` 的名单段 | 越界改动触发全量回归，阻断发布 |
| R-07 | **验码态持久化双镜像一致（授权范围）**：`js/` ↔ `frontend/js/` 的 `cloud-login.js`、`cloud.js` 两对 `yaya_pending_otp` 读写逻辑逐字一致（`diff -qr` 为空）；内存不得作唯一来源。第三目录 `deploy_workbuddy_cloud/` **已裁决废弃、不参与发布**（见 OPEN-1，已收口） | 本轮 | §6 S 静态 diff + 行为单测 | 线上命中未修镜像，症状依旧，阻断发布 |
| R-08 | **发码 429** 的 `retry_after`/`window` 从 guard 到 relay **原样透传**，不被剥离；验码锁定 429 不在本轮增字段范围 | 本轮 | Python 单测 + 静态核对 | 前端倒计时拿不到值，限流可观测性失效，阻断发布 |

> **OPEN-1（已裁决收口）**：`deploy_workbuddy_cloud/frontend/js/cloud-login.js` 与 `cloud.js` 仍为 12-07 老版本（缺失 TASK-0117/0118 修复）。**team-lead 裁决：该目录已废弃、不参与发布、线上不可达，本轮不动**；发布路径只走 `deploy_workbuddy/js` + `frontend/js` 双镜像，R-07 维持双镜像口径。engineering 依任务书未擅自扩大范围，正确。本 OPEN ITEM 关闭，不再阻断真机签收。
| R-09 | **SW 已升 v9（TASK-0120）**：`yaya-cache-v9`、`SHELL_CORE`/白名单含 `?v=9` 版本化脚本；本轮改了 `cloud.js`/`cloud-login.js`，必须升版以免旧缓存挡住新版脚本 | TASK-0120 | `sw.js`/index/login 静态核对（`v8` 残留 0、`v9` 命中）+ 真机强刷 | 若未升版，旧缓存挡住新版脚本，症状依旧，阻断发布 |

> **R-09 实现事实（engineering 回传，QA 已独立复核确认）**：`CACHE='yaya-cache-v9'`、`SHELL_CORE` 与 index/login 的 `?v=9`、三份 js 的 `cloud.js?v=9`，双镜像逐字一致；`grep` 整个 `deploy_workbuddy` 的 `v8`/`yaya-cache-v8` 残留 **0**，`v9` 命中 **14** 处。状态二 S 静态项复核时据此取数。

> 若 diff 显示上述红线契约被改动，需 engineering-lead 说明理由并追加回归，否则不予自测通过。

---

## 6. 门控三态模板（advisory）

三态**顺序递进**，不得跳态签署。每态给出判定标准、证据要求、签字人与状态勾选。

### 状态一：开发完成（DEV-DONE）

- [ ] 工程实现落地：`js/` + `frontend/js/` 双镜像的 `cloud-login.js`、`cloud.js` 验码态持久化；`relay_guard.py` 发码 429 增字段；`cloud_relay.py` 透传；60s 发码防抖。
- [ ] 双镜像 diff 为空（R-07，`diff -qr` 两对文件）；`git diff` 范围未越界（§5）。第三目录状态按 OPEN-1 裁决结论处理。
- [ ] 单测已补：行为级断言覆盖「刷新恢复 pending」「429 不清空 pending」「TTL 失效」「429 字段透传」「60s 防抖」（双目录 + Python）。
- 判定：**DEV-DONE / 未完成**
- 签字：engineering-lead ＿＿＿＿　时间：＿＿＿＿

### 状态二：自测通过（SELF-TEST-PASS）

- [ ] **L1 单测**：`node --test tests/*.test.mjs`、`node --test frontend/tests/*.test.mjs` 全绿且计数不低于基线（TASK-0119 基线各 165）；Python `unittest discover` 全绿且计数不下降。
  - 工程报数：node 双目录各 **179/179**（基线 170，新增 9 个 behavior 用例 `tests/otp-state.test.mjs`，覆盖刷新恢复 pending / 429 不清空 / TTL 失效 / 429 字段透传 / 60s 防抖）；Python **28/28**（基线 23，新增 5 个字段/透传用例）；`diff -qr js frontend/js` 与 `diff -qr tests frontend/tests` 均为空。
  - **QA 独立复核（2026-12-09，quality-lead）**：实跑 `node --test tests/*.test.mjs` = 179 pass/0 fail；`node --test frontend/tests/*.test.mjs` = 179 pass/0 fail；Python `unittest discover` = Ran 28 / **OK**（`edge-tts ... boom` 为测试内故意注入的兜底路径告警，非失败）；`diff -qr js frontend/js` 与 `diff -qr tests frontend/tests` 均为空。**L1 与 S 静态项据实满足。**
  - **SW v9 复核（v9 升版后，quality-lead）**：`grep -rInE 'yaya-cache-v8|\?v=8'`（js/html，排除 node_modules）命中 **0**；`v9` 命中 **14**；`diff -q` 逐对比对 `sw.js`、`index.html`、`login.html` 与 `frontend/` 对应文件均为空。**R-09 据实满足。**
- [ ] **S 静态**：§5 回归红线 R-01~R-09 逐条核对通过；`yaya_pending_otp` 键名/字段/TTL/存储类型双镜像一致（R-07）；发码 429 字段链路完整；OPEN-1 已裁决（第三目录废弃）；**SW v9 已升版、双镜像一致、`v8` 残留 0（R-09）**。
- [ ] **H 线上黑盒**：端点可达、发码 429 体含 `retry_after`/`window`（验码锁定 429 保持原样不含字段）、脚本 `?v=9` 与缓存 `yaya-cache-v9` 已上线（**H 不得冒充 M**）。
- 判定：**SELF-TEST-PASS / CONCERNS / FAIL**
- 签字：quality-lead ＿＿＿＿　时间：＿＿＿＿

### 状态三：真机验收通过（E2E-PASS）

> **硬约束**：本态必须由**主理人起浏览器会话**（`agent-browser`，单会话复用）+ **用户提供真实验证码**完成；**严禁用 curl / 伪造 token 冒充真机**。脚本见 `tests/e2e/otp_login.e2e.sh`，执行人为主理人，验证码由用户本人提供并读入。

- [ ] 正常闭环：真邮箱收码 → 填码登录 → `is_invited` **200** → 进入主界面。
- [ ] Network 观察点：`is_invited` RPC **200**、`vn_step_atomic` **200**（推进剧情时）；**无** 401 invalid_grant、**无**注入头透传；`verification` / `verify` 正常。
- [ ] 恢复矩阵 §3 三类场景（A 限流旧码 / B 刷新 / C 误关重开）逐项真机通过。
- [ ] 连续两次刷新保持登录态、无 `no-email` 横跳、无文案串位（R-02/R-03/R-05）。
- [ ] 脚本结束已 `agent-browser close`，无僵尸会话。
- 判定：**E2E-PASS / BLOCKED（证据不足，不得判 PASS）**
- 签字：主理人 ＿＿＿＿　用户提供验证码：是/否　时间：＿＿＿＿

> **门控关系**：状态一、二全绿只代表「具备验收条件」；**状态三未做 = 未验证，整体不得判 PASS**。发布签字由主理人人工审批（advisory）。

---

## 7. 关联交付物

- 浏览器级 E2E 脚本骨架：`tests/e2e/otp_login.e2e.sh`（执行人：主理人；验证码：用户提供；脚本内无任何敏感值明文）。
- 本文为 TASK-0120 的质量契约与验收口径；tests 行为级断言由 engineering-lead 按 §5 / §6 落地，QA 只给口径不改测试代码。
