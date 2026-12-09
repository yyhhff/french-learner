# TASK-0117 返工验证用例集（死循环根治 + 误报文案修复）

> 编写：严守真（quality-lead） · 性质：**只读分析产出的回归用例，不含任何产品代码改动**
> 适用对象：engineering-lead 本轮三处修复（boot 缓存校验 / rememberCloudEmail 前移 / catch 三段分诊）完成后的验收；发布签字由主理人人工审批（advisory 质量门）。
> 与旧文档关系：`TASK-0117_VERIFY.md`（v1.1）**本轮不修改**；本文另起，专测本轮"刷新死循环 + 误报文案"两现象同源问题。
> 判定口径：每条用例给「目的 / 命令·步骤 / 预期结果 / 失败含义」；**所有真机项集中在 §3、§4，严禁用 curl 结果冒充**。
> 敏感值约定：凡线上 access-key / sharecode 一律用 `<ACCESS_KEY>` / `<SHARECODE>` 占位，执行时由用户本人填入真值，文档中不落真实值。

---

## 0. 前置与约定

### 0.1 路径与变量

- 项目根：`D:/code/tool_box/tools/french-learner/deploy_workbuddy`
- 测试目录：`tests/`、`frontend/tests/`（两份基线，编写时实测**各 146/146 全绿**）
- 双镜像：`js/cloud-login.js` ↔ `frontend/js/cloud-login.js`，`js/cloud.js` ↔ `frontend/js/cloud.js`
- 线上变量（占位，执行前在 shell 里设置一次）：

```bash
BASE="<BASE_URL>"                       # 线上应用根 URL，例 https://<HOST>
SC="sharecode=<SHARECODE>"              # 分享码，必须带在每个 URL query 上，否则网关 403
CK="<ACCESS_KEY>"                       # 取自 js/cloud-config.js 的 publishableKey
AUTH_PATH="/api/cloudrelay/.cloud/auth/v1/verification"
```

- 真机收码邮箱：`iayuhg@qq.com`（受邀邮箱，用户本人可控）
- 本地缓存键：`yaya_cloud_email`（`js/cloud.js:33` 的 `CLOUD_EMAIL_KEY`），值为 `{"uid":"<云uid>","email":"iayuhg@qq.com"}`

### 0.2 执行层级图例

| 层级 | 标记 | 手段 | 能否代替真机 |
|---|---|---|---|
| L1 单测 | `U` | `node --test` | 否（仅逻辑） |
| L2 静态门禁 | `S` | `grep` / `diff` 源码契约 | 否（仅文本） |
| L3 线上黑盒 | `H` | curl 打线上域名 | **否**（不读邮件、不跑浏览器） |
| L5 真机 | `M` | 真浏览器 + 真邮箱收码 | —— 唯一可签收登录闭环 |

本轮主角是 `S` + `U` + `M`；`H` 仅用于 §5 防误伤快速抽测。

### 0.3 死循环机理（被测对象速览）

```
验码成功 → SDK session 建立（token 落盘）
        → isInvited() 抛错 → 单一 catch 误报"验证码不对或已过期"
        → rememberCloudEmail() 未执行 → localStorage 无 yaya_cloud_email
刷新 → login.html boot(): getSession 有 session → 无条件 location.replace(next)
     → 首页 main.js init(): requireInvitedUser() → reason='no-email'
     → auth.js redirectToLogin() → login.html → ...（观测到 1566 请求）
```

修复三处（engineering-lead 实施）：
1. `boot()` 跳首页前校验 `sessionEmail(existing)`；缓存缺失/uid 不匹配 → `signOut()` 清残缺 session + 渲染登录表单，不跳转；
2. `rememberCloudEmail()` 前移到 `verifyEmailCode()` 之后、`isInvited()` 之前；
3. `catch` 分三段：`verifyEmailCode` 失败→"验证码不对"；`isInvited` 失败→"暂时无法确认邀请资格"；未受邀→`signOut` + "不在邀请名单"。

**判定核心**：session 与本地邮箱缓存必须同生共死；残缺 session（有 session 无缓存 / uid 不匹配）不得驱动任何跳转。

> 注：编写时读到的 `cloud-login.js` 仍为**修复前**状态，故 §1 静态门禁当前**必然 FAIL**；这是修复验收的目标态，不是现存缺陷清单。

---

## 1. 死循环静态门禁（S 类 · 源码契约）

> 全部命令在项目根 `D:/code/tool_box/tools/french-learner/deploy_workbuddy` 下执行；两份镜像都要过。

### S-01【S】boot() 中 getSession 后存在 sessionEmail 校验分支，不再无条件跳转

- **目的**：从源码契约上堵死"有 session 就跳首页"这一死循环上游。
- **命令**：
  ```bash
  cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
  for f in js/cloud-login.js frontend/js/cloud-login.js; do
    echo "=== $f"
    grep -nE 'async function boot|getSession\(\)\.catch|sessionEmail\(|card\.replaceChildren|location\.replace\(' "$f"
  done
  ```
- **预期**：每份文件的 `boot()` 区间内（`async function boot` 与 `card.replaceChildren` 之间）**同时出现** `getSession().catch(...)` 与 `sessionEmail(...)`；`boot()` 区间内**不出现** `location.replace(next)`（修复前 `js/cloud-login.js:33` 那行必须消失）；`location.replace(next)` 只允许存在于 `verifyBtn` 成功分支（行号 > `card.replaceChildren`）。
- **失败含义**：`sessionEmail` 未进入 `boot()` → 残缺 session 仍无条件跳首页 → 死循环根因未除，**阻断发布**。

### S-02【S】缓存缺失 / uid 不匹配分支会 signOut 且不跳转

- **目的**：确认残缺 session 被真正清理，而不是"不跳转但留着脏 session"给下一次刷新埋雷。
- **命令**：
  ```bash
  grep -nE 'sessionEmail\(|await signOut\(\)|signOut\(\)' js/cloud-login.js frontend/js/cloud-login.js
  ```
  并人工核对 `sessionEmail(existing)` 为假的分支上下文：
  ```bash
  nl -ba js/cloud-login.js | sed -n '28,45p'
  ```
- **预期**：`signOut()` 在修复后至少出现 **2 处**——`boot()` 残缺态分支 1 处（位于 `sessionEmail` 判定之后）+ 未受邀分支 1 处；残缺态分支内**无** `location.replace`；`signOut` 前有 `await`（`cloud.js:132` 的 `signOut` 是 async，且它内部 `forgetCloudEmail()` 会清 `yaya_cloud_email`）。
- **失败含义**：残缺分支未 `signOut` → SDK session 残留而本地缓存仍空，刷新后首页闸门再次踢回登录页 → 死循环以另一种形态复发；漏 `await` → 清理未完成就继续，竞态残留。

### S-03【S】rememberCloudEmail 调用位置在 isInvited 之前（行号顺序断言）

- **目的**：斩断"isInvited 一抛错 → 缓存写不进去 → 刷新无邮箱"的因果链。
- **命令**：
  ```bash
  cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
  for f in js/cloud-login.js frontend/js/cloud-login.js; do
    v=$(grep -n 'await verifyEmailCode' "$f" | head -1 | cut -d: -f1)
    r=$(grep -n 'rememberCloudEmail(' "$f" | grep -v '^.*import' | head -1 | cut -d: -f1)
    i=$(grep -n 'await isInvited' "$f" | head -1 | cut -d: -f1)
    echo "$f: verifyEmailCode@$v  rememberCloudEmail@$r  isInvited@$i"
    if [ -n "$v" ] && [ -n "$r" ] && [ -n "$i" ] && [ "$v" -lt "$r" ] && [ "$r" -lt "$i" ]; then
      echo "  OK: verifyEmailCode < rememberCloudEmail < isInvited"
    else
      echo "  FAIL: 顺序不符或缺失调用"
    fi
  done
  ```
- **预期**：两份文件均输出 `OK`；即行号满足 `verifyEmailCode < rememberCloudEmail < isInvited`。修复前 `rememberCloudEmail@114` 在 `isInvited@107` 之后，必判 FAIL。
- **失败含义**：缓存写入仍在 `isInvited` 之后 → 云端 RPC 一抖动就制造"有 session 无缓存"态 → 每次刷新必走死循环，**阻断发布**。

### S-04【S】catch 三段分诊 + 新文案，且 isInvited 的 catch 与 verifyEmailCode 的 catch 分开

- **目的**：验证误报文案根治，避免"云端确认失败"被说成"验证码不对"。
- **命令**：
  ```bash
  cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
  for f in js/cloud-login.js frontend/js/cloud-login.js; do
    echo "=== $f"
    grep -nE 'try \{|catch \(|验证码不对|暂时无法确认邀请资格|不在邀请名单' "$f"
    echo "try 块数=$(grep -c 'try {' "$f")  catch 块数=$(grep -c 'catch (' "$f")"
  done
  ```
- **预期**：
  - 新文案"暂时无法确认邀请资格"在两份文件中各出现 **≥1 次**；
  - 三段文案语义归位：①"验证码不对或已过期"只属于 `verifyEmailCode` 的 catch；②"暂时无法确认邀请资格"属于 `isInvited` 的 catch；③"不在邀请名单"仍位于 `invited` 为假的 `if (!invited)` 分支（非 catch），且该分支内 `await signOut()`；
  - `try` / `catch` 块数均 **≥2**（不再是一个大 try 包三段：`verifyEmailCode` 一段、`isInvited` 一段）。
- **失败含义**：新文案缺失或仍单 catch → isInvited 故障仍误报"验证码不对"，用户反复收码验码无效；未受邀分支丢失 `signOut` → 未受邀用户残留 session，可能触发下一轮死循环。

### S-05【S】双镜像 diff 为空

- **目的**：防止"修了一份、漏了一份"，确保线上发布副本与源副本行为一致。
- **命令**：
  ```bash
  cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
  diff js/cloud-login.js frontend/js/cloud-login.js && echo "OK: cloud-login.js 双镜像一致"
  diff js/cloud.js       frontend/js/cloud.js       && echo "OK: cloud.js 双镜像一致"
  ```
- **预期**：两条 `diff` 均**无任何输出**（只回显 OK 行）。
- **失败含义**：diff 非空 → 两套副本行为分叉，测试结论与线上不符；真机若命中未修的那份，死循环依旧，**阻断发布**。

### S-06【S · 可选加固】safeNext() 是否拦截 next 自指 login.html

- **目的**：验证 `next` 参数不再无限嵌套（截图证据：`next=%2F%3F%2F...`）。`js/auth.js:108` 的 `safeNext()` 当前只校验"非空字符串 / 以 `/` 开头 / 非 `//` 开头"，**不拦** `next` 指向 `login.html` 自身；`safeNext` 在 `auth.js:138`（`redirectToLogin` 拼 next）与 `:403 / :426 / :469`（登录后跳 next）共 4 处被调用，自指 next 会被反复追加形成嵌套。
- **命令**：
  ```bash
  cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
  for f in js/auth.js frontend/js/auth.js; do
    echo "=== $f"
    nl -ba "$f" | sed -n '104,112p'
    grep -n 'safeNext' "$f"
  done
  diff js/auth.js frontend/js/auth.js && echo "OK: auth.js 双镜像一致"
  ```
- **预期（工程侧选择加防护时）**：`safeNext()` 内出现对 `/login.html` 的自指判定（典型形态：`/\/login\.html/.test(next)` 或解析 pathname 后比较），命中则返回 `'/'`；两份 `auth.js` diff 为空；上述 4 处调用点保持不变。若工程侧导出该函数，可补单测：`safeNext('/login.html') === '/'`，且 `safeNext('/?next=/login.html')` 不再叠加嵌套。
- **判定例外（重要）**：本条为**可选加固项，不列入 §6.1 PASS 硬门槛**。若 engineering-lead 评估后选择**不改**，本条记 **CONCERNS（可接受）**——理由：主循环已由 S-02 的"清残缺 session + 不跳转"打断，`next` 嵌套只是次要放大项，不再能独立驱动 login.html ↔ 首页循环；但须在验收报告中留痕说明"已知 next 自指未拦，风险经评估可接受"。
- **失败含义**：若工程侧**声称已加防护**但代码中未体现，或只改了一份镜像 → 声明与实现不符 / 双镜像不同步，按 S-05 同级判 **FAIL**，不可记 CONCERNS。

---

## 2. 单测覆盖清单（U 类）

### 2.1【U】两目录测试全绿核验命令（基线 146）

```bash
cd D:/code/tool_box/tools/french-learner/deploy_workbuddy
node --test tests/*.test.mjs
node --test frontend/tests/*.test.mjs
```

- **预期**：两个目录各 `tests 146`、`pass 146`、`fail 0`（编写时实测两目录均 146/146 全绿）；工程侧补齐 U-01~U-04 后，计数应 **≥146**（只增不减）。
- **失败含义**：
  - 任一 FAIL → 本轮改动破坏既有契约，**阻断发布**；
  - 计数 <146 → 有用例被删除/跳过，需工程侧说明，**不可交付**；
  - 只有一份目录绿 → 双镜像不同步（回看 S-05）。
- **备注**：`cloud.test.mjs`（`tests/` 与 `frontend/tests/` 各一份）现有 fake 已覆盖 `cloud.js` 的 `sessionEmail`/`requireInvitedUser`/`rememberCloudEmail`/`signOut`，可作为 U-01~U-04 的 mock 基础。

### 2.2【U】工程侧应补的 4 类用例（QA 给验证要点，工程实施）

> `cloud-login.js` 顶层直接执行 `boot()` 且依赖 DOM/`location`，现有 `cloud.test.mjs` 未覆盖它。工程侧需新建独立测试文件（两目录各一份，如 `cloud-login.test.mjs`）：import 前把 `document` / `location` / `localStorage` 挂到 `globalThis`，用 fake SDK 控制 `getSession` / `verifyOtp` / `isInvited` / `signOut` 的返回与抛错，对 `location.replace` 做 spy 记录调用参数，异步 `boot()` 完成后再断言。两份测试文件也须 diff 为空。

#### U-01【U】session 无缓存 → signOut 且不跳转

- **目的**：把 boot() 残缺态处理固化为可执行断言，死循环根治的第一道闸。
- **验证要点**：`getSession()` 返回 `{ user: { id: 'uid-1' } }`（无 email），`localStorage` 清空（无 `yaya_cloud_email`）；import `cloud-login.js` 触发 `boot()`；断言 `location.replace` **未被调用**、`signOut` 调用 **1 次**、登录表单已渲染（`.auth-card` 内含 `#cloudEmail`）。
- **关键断言骨架**（供工程侧参考，非产品代码）：
  ```js
  assert.equal(replaceCalls.length, 0, '残缺 session 不得触发跳转');
  assert.equal(signOutCalls, 1, '必须清理残缺 session');
  assert.ok(card.textContent.includes('欢迎回来'), '应渲染登录表单');
  ```
- **失败含义**：`replaceCalls` 非空 → 死循环上游未堵；`signOut` 未调用 → 残缺 session 残留，下次刷新复发。

#### U-02【U】有缓存且 uid 匹配 → 跳 next

- **目的**：防误伤——确保正常登录态用户不受 boot() 新校验影响。
- **验证要点**：`getSession()` 返回 `{ user: { id: 'uid-1' } }`，`localStorage` 预写 `{"uid":"uid-1","email":"iayuhg@qq.com"}`，`location.search = '?next=/review'`；断言 `location.replace` 被调用且参数正是 `/review`，`signOut` **未**调用。
- **关键断言骨架**：
  ```js
  assert.deepEqual(replaceCalls, ['/review']);
  assert.equal(signOutCalls, 0);
  ```
- **失败含义**：不跳或跳错 → 正常用户被挡在登录页（功能性回退）；uid 不匹配场景若仍跳转 → 串号防护失效，追加断言 `sessionEmail({user:{id:'other'}}) === ''`。

#### U-03【U】isInvited 抛错后邮箱缓存已写入

- **目的**：验证 `rememberCloudEmail` 前移，斩断"误报 → 缓存空 → 死循环"因果链。
- **验证要点**：`verifyOtp` 成功（`session = {user:{id:'uid-1'}}`），`isInvited` mock 为 `async () => { throw new Error('rpc down') }`；触发验码按钮点击；断言 `localStorage.getItem('yaya_cloud_email')` 已被写成 `{ uid: 'uid-1', email: 'iayuhg@qq.com' }`，且写入发生在抛错之前。
- **关键断言骨架**：
  ```js
  assert.deepEqual(JSON.parse(store.get('yaya_cloud_email')), { uid: 'uid-1', email: 'iayuhg@qq.com' });
  ```
- **失败含义**：缓存为空 → 云端 RPC 一抖就制造"有 session 无缓存"态 → 下一次刷新必死循环，**阻断发布**。

#### U-04【U】isInvited 抛错显示新文案

- **目的**：验证 catch 分诊生效，错误文案不再误导用户。
- **验证要点**：同 U-03 让 `isInvited` 抛错；捕获 `showMessage` 的输出，断言为"暂时无法确认邀请资格"，且**不含**"验证码不对"；同时断言未发生 `location.replace`（故障态不跳转）。
- **关键断言骨架**：
  ```js
  assert.match(authMsgText, /暂时无法确认邀请资格/);
  assert.doesNotMatch(authMsgText, /验证码不对/);
  assert.equal(replaceCalls.length, 0);
  ```
- **失败含义**：仍显示"验证码不对" → catch 未拆，用户被误导反复收码验码，**阻断发布**。
- **补充**：另加一条"verifyOtp 抛错仍显示'验证码不对'"（可编号 U-05），防止分诊把真实验码错误也改成新文案；该条与 §4 T-02 真机相互印证。

---

## 3. 真机死循环复现 → 验证步骤（M 类 · 必须用户本人）

> 以下**必须真浏览器 + 真邮箱执行**。curl 不读邮件、不执行 SDK、不触发页面跳转，不能作为这些条目的证据。截图/录屏留证。

### M-00【M】复现前提：人为制造"有 session 无邮箱缓存"态

- **目的**：可重复地构造事故前提，作为 M-01 的前置。
- **步骤**：
  1. 先用 `iayuhg@qq.com` 正常登录一次，确认主界面可达（SDK session 已建立）。
  2. DevTools → **Application → Storage → Local Storage** → 选中 `<BASE_URL>` 域 → 找到 `yaya_cloud_email` → 右键 **Delete**（**只删这一项**；不要 Clear site data，不要删 SDK 的 token/cookie）。
  3. Console 确认：
     ```js
     console.log('缓存=', localStorage.getItem('yaya_cloud_email')); // 期望 null
     ```
- **预期**：稳定处于"SDK session 仍在、本地邮箱缓存为空"的残缺态。
- **失败含义**：删不掉，或删后 SDK 也一起掉登录 → 前提不成立，改用 M-03 的 uid 篡改方式，或请 engineering-lead 提供注入手法后再测；**不得跳过前置直接判 M-01**。

### M-01【M】修复后刷新不再死循环（核心验收）

- **目的**：证明死循环已消除。
- **步骤**：承接 M-00，在 login.html 打开 DevTools → **Network（勾选 Preserve log）** → F5 刷新 → 观察 10 秒；记录地址栏变化与请求总数。
- **预期**：
  - 地址栏稳定停在 `/login.html?...`，页面正常显示"欢迎回来"登录表单，**不再** login.html ↔ 首页反复横跳；
  - Network 中 `login.html` 与首页文档请求各约 **1 次**，总请求数为**个位数到几十**（绝不再是数百/上千/1566）；
  - localStorage 中 `yaya_cloud_email` 仍为空（被 `signOut` 清理），SDK session 已失效——即残缺 session 被正确清除，需重新登录。
- **失败含义**：仍在两页间反复跳转、请求数持续攀升 → 根因未除，**阻断发布**；若跳到首页但显示闸门错误文案（而非死循环）→ boot 校验生效但下游处理需再核，按严重度记 CONCERNS 或 FAIL。

### M-02【M】正常登录闭环（签收项）

- **目的**：证明修复未破坏正常路径，且缓存/session 同生共死。
- **步骤**：
  1. 无痕窗口打开 `<BASE_URL>/?sharecode=<SHARECODE>` → 应落到 `/login.html?next=/...`。
  2. 填 `iayuhg@qq.com` → "获取验证码" → 到 QQ 邮箱收真码 → 填入 → "登录，继续学"。
  3. 观察进入主界面 → **F5 刷新** → 仍在主界面。
  4. 退出登录 → 重新走一遍收码验码 → 再次进入主界面。
- **预期**：三步全通；验码后 localStorage 出现 `yaya_cloud_email`（uid/email 正确）；刷新不踢回 login.html；退出后缓存被清；二次登录可再进。
- **失败含义**：验码后进不去 / 刷新被踢回 / 退出后残留缓存 / 二次登录失败 → 任一即 **FAIL**。
- **强调**：必须用户本人真机 + 真邮箱；curl 不能冒充。

### M-03【M】uid 不匹配残缺态（可选强化）

- **目的**：验证 `sessionEmail(session)` 的 uid 校验在 boot() 新分支中生效（防串号）。
- **步骤**：正常登录后，DevTools 把 `yaya_cloud_email` 的 `uid` 改成任意别的值（如 `"uid-other"`）→ F5 刷新。
- **预期**：与 M-01 一致——`signOut` 清残缺 session、渲染登录表单、请求数正常、不跳转。
- **失败含义**：篡改 uid 后仍跳首页 → 串号防护失效，需工程侧修复后重测。

---

## 4. 误报文案回归（M 类为主，U 类印证）

### T-01【M】isInvited 失败 → 显示"暂时无法确认邀请资格"

- **目的**：验证云端确认失败不再被误报成验证码错误。
- **步骤**（真机）：DevTools → Network → **Request Blocking** → 屏蔽包含 `is_invited` 的数据库 RPC 请求 → 走一次真实验码登录（输入正确验证码）。若 blocking 导致 SDK 长超时，以 U-04 单测为准并在报告注明。
- **预期**：页面显示"暂时无法确认邀请资格"（或同义新文案），**不出现**"验证码不对或已过期"；邮箱缓存此时已写入（U-03 已验）。
- **失败含义**：仍报"验证码不对" → catch 未拆，**阻断发布**。

### T-02【M】验证码真错 → 仍显示"验证码不对或已过期"

- **目的**：防误伤——新文案不能覆盖真实验码错误，否则用户失去自检依据。
- **步骤**：真机收码后故意输入错误码（如 `000000`）点击登录 **1 次**（只错一次，避免触发防爆破锁定；锁定阈值见 `TASK-0117_VERIFY.md` B-05）；随后输入正确码补验。
- **预期**：错码显示"验证码不对或已过期，重新试一次吧～"；随后正确码可正常进入主界面。
- **失败含义**：真错码显示"暂时无法确认邀请资格"或"不在邀请名单" → 分诊串位，**阻断发布**。

### T-03【U 必测 / M 可选】未受邀 → "不在邀请名单" 且 signOut

- **目的**：确认未受邀分支文案与清理动作未被本轮改动波及。
- **步骤**：单测 mock `isInvited` 返回 `false`（两目录各一条）；真机可选——用受邀邮箱但让 RPC 返回 false（改响应较难，不强求）。
- **预期**：显示"这个邮箱不在邀请名单里，暂时不能进入呀呀。"；`signOut` 被调用 1 次，缓存被清。
- **失败含义**：误报其他文案或不 `signOut` → 未受邀用户残留 session，可能触发下一轮死循环。

---

## 5. 防误伤快速回归（低风险）

> 本轮**只动** `cloud-login.js` / `cloud.js`（及镜像），**不碰** `cloud_relay.py`、后端路由或鉴权中间件。因此 VN RPC、SSE、服务端防爆破理论上不受影响，标注为**低风险，快速回归**；仅当快速回归发现异常，才升级为 `TASK-0117_VERIFY.md` §3/§4 的全量 curl 回归。

| 编号 | 对象 | 手段 | 预期 | 失败含义 |
|---|---|---|---|---|
| Q-01 | V-04 取 email 链路 | M（M-02 刷新步骤已覆盖）：登录态下刷新仍在主界面、缓存可读 | 不被踢回 login.html；缓存非空 | 被踢回 → `cloud.js` 改动误伤 `sessionEmail`/`requireInvitedUser`，升级排查 |
| Q-02 | 云 RPC `is_invited` | M（M-02 登录闭环天然覆盖） | 受邀邮箱可进主界面 | 失败 → 后端/relay 受影响，升级全量 |
| Q-03 | VN RPC `vn_step_atomic` | H 抽测 1 次（见下方命令） | HTTP 200、body 与基线一致 | 非 200 / 401 → 升级全量（旧文档 §4 R-01） |
| Q-04 | SSE `chat/completions` | H 抽测 1 次或真机发一句法语 | 200 `text/event-stream`、逐块到达 | 被缓冲 / 非 200 → 升级全量（旧文档 §4 R-02） |

Q-03 抽测命令（敏感值占位）：

```bash
curl -sS -w '\nHTTP %{http_code}\n' "$BASE/api/cloudrelay/.cloud/database/v1/rpc/vn_step_atomic?$SC" \
  -H 'content-type: application/json' -H "x-wb-webapp-access-key: $CK" \
  -H 'Authorization: Bearer <USER_TOKEN>' -d '<契约9项参数>'
```

- **预期**：HTTP **200**，body 结构与改动前基线一致。
- **失败含义**：出现 401 → relay 的 Bearer 透传被破坏（非本轮改动范围，需立即回报并升级全量回归）。

---

## 6. 门控判定（advisory，放行由主理人决定）

### 6.1 PASS 必要条件（缺一即不可交付）

1. §1 **S-01~S-05 全过**：boot 缓存校验 + 残缺态 signOut 不跳转 + rememberCloudEmail 前移 + catch 三段新文案 + 双镜像 diff 为空。S-06（safeNext 自指防护）为**可选加固项**，不列入 PASS 硬门槛；不改记 CONCERNS（可接受），声称已改却未落地则判 FAIL。
2. §2 **两目录测试全绿且各 ≥146**：U-01~U-04（及 U-05 补充）已补齐并通过。
3. §3 **M-01 真机死循环消除 + M-02 登录闭环通过**（含刷新仍在主界面、退出再登录）；M-00 前提成立。
4. §4 **T-01 / T-02 通过**，T-03 单测通过。
5. §5 **Q-01~Q-04 快速回归无异常**。
6. 真机项由**用户本人**执行并留截图/录屏证据。

> 硬门槛重申：**真机死循环消除 + 登录闭环 + 双目录测试全绿**三者同时满足才算可交付；**真机未做 = 未验证，不得记 PASS**。

### 6.2 判定档位

| 判定 | 触发条件 |
|---|---|
| **PASS** | 6.1 全部满足 |
| **CONCERNS** | 静态（S-01~S-05）与单测全过、真机死循环已消除且登录闭环通过，但存在非阻塞差异：如 T-03 仅单测覆盖未真机、SSE 抽测块数与基线略有差异但有合理解释、**S-06 next 自指防护经工程侧评估后选择不改并留痕**；无安全项失守，且真机项已完成 |
| **FAIL（阻断）** | 任一：S-01 / S-02 / S-03 / S-05 不过（根因未除或双镜像不同步）；两目录测试 FAIL 或计数 <146；U-01~U-04 任一失败；M-01 死循环仍在；M-02 登录闭环任一步失败；T-01 / T-02 文案串位；Q-02 / Q-03 / Q-04 异常且确认为本轮改动引起 |
| **BLOCKED（未验证）** | M-00 / M-01 / M-02 任一未执行——**真机未做 = 未验证**；此时 S 类静态与 U 类单测结果**不得**被表述为"登录已修复 / 死循环已消除" |

### 6.3 已知边界（需主理人知悉）

- 静态门禁是**文本契约**（grep/diff），无法证明控制流语义；最终以 M 类真机结果为准。修复进行中源码短暂不满足 S 类属正常，验收以修复完成态为准。
- T-01 的真机模拟依赖 DevTools Request Blocking；若 SDK 超时行为导致判定困难，以 U-04 单测为准并在报告中说明，不据此直接判 FAIL。
- 本报告为 advisory 质量门；最终发布签字由主理人人工审批，高影响动作不自动执行。

---

**变更记录**：
- v1.0（TASK-0117 返工，quality-lead 严守真）——基于只读源码分析（`js/cloud-login.js`、`js/cloud.js`、`js/main.js:59-69`、`js/auth.js:135-145`）与两目录 146/146 实测基线编写；覆盖死循环静态门禁、4 类单测、真机复现/闭环、文案回归、防误伤快速回归与四档门控；未修改任何产品代码，未改动旧文档 `TASK-0117_VERIFY.md`；线上敏感值全部占位。
- v1.1（team-lead 补充 · 截图证据 `next=%2F%3F%2F...`）——新增 S-06（§1，可选加固）：核查 `js/auth.js:108` / `frontend/js/auth.js:108` 的 `safeNext()` 是否拦截 next 自指 `/login.html`；工程侧选择不改则记 CONCERNS（可接受，主循环已由 S-02 清残缺 session 打断），声称已改却未落地或双镜像不同步则判 FAIL。§6.1 明确 S-06 不列入 PASS 硬门槛，§6.2 CONCERNS 档同步纳入。其余用例不变；仍未修改任何产品代码。
