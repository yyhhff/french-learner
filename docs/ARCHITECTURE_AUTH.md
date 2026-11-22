# 呀呀法语 · 账号系统与用户管理架构设计

> 状态：**设计稿（尚未实现）** · 日期：2026-11-22 · 参与角色：PM / 架构师 / 后端安全 / 前端交互 / QA（调研阶段）
> 本轮只做调研与设计，不写实现代码。实施需用户另行确认。

---

## 1. 背景与决策链路

现状是单用户：`users` 表只有一行（id=1 / YU / A2→B2 / XP290），后端 `db.DEFAULT_USER_ID = 1` 硬编码约 50 处。用户提出增加用户管理，经多轮确认，选型演变如下（每一步都是用户拍板，不是假设）：

| 决策点 | 最初倾向 | 最终结论 | 依据 |
|---|---|---|---|
| 产品形态 | 本地多档案切换（无密码） | **完整账号系统** | 场景确认为「家人用 + 公网用 + 跨设备用」，身份需跟着人走、公网需防陌生人 |
| 账号模型 | — | **每人一个账号 + 家庭组** | 各自进度独立、各自跨设备；家庭组用于同设备快速互切 |
| 登录方式 | 微信扫码 | **邮箱 + 密码** | 微信开放平台网站应用需企业资质 + 300元/年认证 + ICP备案域名 + 回调域严格校验，个人主体基本过不了审核，代码无法绕过 |

**关键判断**：你要的「数据不串台」靠 `user_id` 隔离就能解决（数据库已备好），但「公网 + 跨设备」必须引入真正的认证层。两者叠加，才是完整方案。

---

## 2. 设计总览：地基已备好，只需补三块

| 层 | 现状 | 要补什么 |
|---|---|---|
| **数据隔离**（地基） | 18 张表中 13 张已有 `user_id`；语料/场景表全局共享（正确） | 应用层的身份传递 + 若干漏改点修复（§5） |
| **认证层**（全新） | 无 | 注册/登录/会话/CSRF/邮箱验证/找回密码（§3、§4） |
| **家庭组**（全新） | 无 | families 表 + 成员/邀请/免密互切（§6） |

贯穿全程的硬约束（ponytail）：**零新依赖**——所有能力来自标准库 `hashlib` / `secrets` / `hmac` / `smtplib` / `sqlite3`；**保留** `db.DEFAULT_USER_ID=1` 与所有函数默认参数，确保现有测试套件零改动通过。

---

## 3. 密码与会话方案

### 3.1 密码哈希：PBKDF2-HMAC-SHA256

```
hashlib.pbkdf2_hmac("sha256", pwd, salt, 600000, dklen=32)
salt = os.urandom(16)  # 16 字节随机盐
存储格式：pbkdf2_sha256$600000$<b64url(salt)>$<b64url(digest)>
校验：hmac.compare_digest 常量时间比较
```

- 选它而非 scrypt：scrypt 底层走 OpenSSL，跨设备/精简 Python 构建偶发 `ValueError`，家庭多设备部署最怕「换台机器登录不了」；pbkdf2 纯标准库，零风险。
- 600000 次（OWASP SHA256 推荐）单次验证约 0.15–0.3s，配合登录限流足够。
- 带算法标识前缀，将来升级 argon2id 可平滑过渡。绝不存明文、绝不用 md5/sha1。

### 3.2 会话：服务端 session 表 + 随机 token（不引入签名密钥）

```
token = secrets.token_urlsafe(32)   # 256bit 熵
库中只存 sha256(token)，明文仅存在于 cookie
```

- **关键收益**：不需要任何应用主密钥，从源头消除「密钥硬编码进代码库」风险。reset/verify token 同样 `secrets` 随机 + 存哈希。
- Cookie：`yaya_session`，`HttpOnly=True` / `Secure=True` / `SameSite=Lax` / `Path=/` / `Max-Age=2592000`（30 天）。
- 滑动续期：请求时若 `expires_at` 距现在 <7 天则续至 30 天（写 `last_seen_at`，避免每请求写库）。
- 登出：`DELETE FROM sessions WHERE token_hash=?`；改密/重置：删该用户全部 session（踢掉所有设备）。

### 3.3 CSRF：SameSite=Lax + 双提交 cookie（公网必需）

- 主力防御：`SameSite=Lax` 阻断跨站 POST 携带 cookie。
- 纵深防御：另下发非 HttpOnly 的 `yaya_csrf` cookie；所有改数据操作（注册外 POST/DELETE/PUT）要求请求头 `X-CSRF-Token` 与 cookie 一致，`compare_digest` 比对。
- CORS 必须同步改（`app.py:52-58`）：`allow_credentials=True`、`allow_origins` 明确列出（禁止 `*`）、`allow_methods` 补 `DELETE/PUT/PATCH`、`allow_headers` 补 `X-CSRF-Token`。
- **部署硬约束**：SameSite=Lax + credentials 下，前端与 API 必须在同一可注册域；跨站域名浏览器不发 session cookie。

### 3.4 邮箱验证与找回密码

- `smtplib.SMTP_SSL` + `email.message.EmailMessage`（QQ `smtp.qq.com:465` / 163 `smtp.163.com:465`），零依赖。
- SMTP 授权码放 `backend/.env`（已 gitignore），`.env.example` 只留空键模板。绝不入库、不硬编码。
- 注册**不强制验证即可学习**（避免收不到信就完全用不了）；但改密/家庭组操作要求 `email_verified=1`。
- 令牌统一放 `auth_tokens` 表（type=email_verify|password_reset），30 分钟有效、一次性、存哈希。
- 找回密码：`POST /auth/password/forgot` **无论邮箱是否存在都返回 ok**（防账号枚举）。

---

## 4. 数据模型改造（DDL）

> 顺序：先建 `families` → 再 `ALTER users` 加 `family_id`。SQLite 的 ADD COLUMN 不能加 NOT NULL/UNIQUE，字段一律默认 NULL 或带 DEFAULT。

```sql
-- 家庭组
CREATE TABLE IF NOT EXISTS families (
    family_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    invite_code TEXT NOT NULL UNIQUE,              -- secrets.token_urlsafe(9)，防枚举
    created_by  INTEGER NOT NULL REFERENCES users(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL
);

-- 会话（只存 token 哈希）
CREATE TABLE IF NOT EXISTS sessions (
    token_hash   TEXT PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    last_seen_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_exp  ON sessions(expires_at);

-- 验证/找回令牌
CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type       TEXT NOT NULL CHECK(type IN ('email_verify','password_reset')),
    expires_at TEXT NOT NULL,
    used_at    TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_authtokens_user ON auth_tokens(user_id, type);

-- users 加列
ALTER TABLE users ADD COLUMN email              TEXT;                        -- 登录唯一标识
ALTER TABLE users ADD COLUMN password_hash      TEXT;                        -- pbkdf2 格式串
ALTER TABLE users ADD COLUMN email_verified     INTEGER NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN family_id          INTEGER REFERENCES families(family_id) ON DELETE SET NULL;
ALTER TABLE users ADD COLUMN role               TEXT NOT NULL DEFAULT 'user';-- 创建者=admin
ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0;-- 迁移用户强制改密
ALTER TABLE users ADD COLUMN provider           TEXT NOT NULL DEFAULT 'local';-- 第三方登录预留
ALTER TABLE users ADD COLUMN openid             TEXT;
ALTER TABLE users ADD COLUMN unionid            TEXT;

-- 索引（唯一索引允许多个 NULL，迁移前不冲突）
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_provider_openid ON users(provider, openid) WHERE openid IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_family ON users(family_id);
```

- `users.id` 保持 `INTEGER PRIMARY KEY`（无 AUTOINCREMENT），新用户从 2 起；**email 是登录唯一标识**，入库与登录都 `strip().lower()`。
- 第三方登录最小预留 = `provider/openid/unionid` 三列 + 唯一索引，将来接微信只加数据不改表。
- 删除用户级联清 15 张明细表 + `input_words.word_card_id` 置 NULL（见 §5）。

---

## 5. 数据隔离改造（复用上一轮架构调研，本轮未变）

这部分与登录方式无关，结论完全有效。改造量统计：

| 类别 | 数量 | 改法 |
|---|---|---|
| 函数已接 `user_id` 形参，只需换实参 | 约 46 处 | 调用方的 `DEFAULT_USER_ID` → 当前 uid |
| 完全写死、需新增形参并穿透 | ai.py 5 处 + 约 30 个端点签名 | 端点加 `Depends(current_user_id)` |

**高危漏改点（必须逐条验收）**：

1. **7 处隐式记账**：`common.py:163-168` 的 `_record_skill_events`（6 处调用）+ `chat.py:99-104` 本地副本（1 处）——加**可选** `user_id` 形参，默认回落 `DEFAULT_USER_ID` 保护旧测试，7 处调用全部显式传当前 uid。
2. **AI 建卡链**：`ai.py:58/191/412` 硬编码——`recast` 链 4 个函数新增 `user_id` 并穿透，否则生词全落 YU。
3. **现成跨用户漏洞**：`db.get_review_state`（720-750）/`update_review`（753-776）的 `user_id` 形参**未进 SQL**，B 拿 A 的 card_id 能改 A 的复习记录——补 `AND user_id = ?`。
4. **删除级联**：15 张明细表（dialogue_turns / word_cards / review_logs / reading_logs / attempts / pronunciation_progress / skill_events / skill_profile / achievements / feedback / xp_events / grammar_error_log / listening_logs / pron_score_logs / speaking_reports）+ 删卡前 `UPDATE input_words SET word_card_id=NULL WHERE word_card_id IN (...)`。全库零 FOREIGN KEY 声明，PRAGMA 形同虚设，必须手写事务级联。
5. **`ensure_profile_initialized`**（db.py:422-442）现只处理 DEFAULT_USER_ID，改为遍历全体未初始化用户。

**身份传递**：新建 `deps.py` 的 `current_user_id`（从 HttpOnly cookie 取 token → 查 session → 返回 uid），各端点注入。不再用上一版的 `X-User-Id` 头方案（改用 cookie 会话）。

---

## 6. 家庭组与「免密互切」

**关键约束**：session 是 HttpOnly cookie，JS 无法伪造。所以同设备「点一下切换成员」**必须后端补一个端点**，否则前端只能引导重新登录（体验降级为「预填邮箱、只输密码」）。

**推荐**：补 `POST /api/families/switch {user_id}`（后端校验目标与当前同 `family_id` → 签发新 HttpOnly session → 轮换 CSRF → 返回 `{user,csrf_token}`）。前端存新 csrf 后整页重载，内存 state 天然归零。

家庭组端点：`POST /api/families`（创建，返回 invite_code）、`POST /api/families/join {invite_code}`、`POST /api/families/leave`、`GET /api/families`、`GET /api/families/members`、`POST /api/families/switch`（新增）。

---

## 7. API 端点清单

错误码新增：`40101` 凭证错误/未登录、`40103` 会话过期、`40301` 无权限/邮箱未验证、`40901` 邮箱已注册、`42901` 限流。复用 `ok()` / `ApiError`（`common.py:109-120`）。

| 方法 | 路径 | 请求体 | 响应 data | 主要错误码 |
|---|---|---|---|---|
| POST | `/api/auth/register` | `{email,password,username?,cefr_level?,target_level?}` | `{user_id,email,email_verified}` | 40001、40901、42901 |
| POST | `/api/auth/login` | `{email,password}` | `{user,csrf_token}` + Set-Cookie | 40101、42901 |
| POST | `/api/auth/logout` | — | `{ok:true}` + 清 Cookie | 40103 |
| GET | `/api/auth/me` | — | `{id,email,username,cefr_level,xp,...,email_verified,family_id,role,must_change_password}` | 40103 |
| GET | `/api/auth/verify` | query `token` | 网页跳转 | 40001 |
| POST | `/api/auth/email/resend` | — | `{ok:true}` | 40103、42901 |
| POST | `/api/auth/password/forgot` | `{email}` | `{ok:true}`（恒定） | 42901 |
| POST | `/api/auth/password/reset` | `{token,new_password}` | `{ok:true}` | 40001、40103 |
| POST | `/api/auth/password/change` | `{old_password,new_password}` | `{ok:true}` | 40101、40301 |
| POST/GET | `/api/families` 及子路径 | 见 §6 | 见 §6 | 40103、40301 |

实现落点：新建 `backend/auth.py`（纯逻辑）+ `backend/routers/auth.py`、`backend/routers/families.py`，在 `app.py:82-102` 注册。

---

## 8. 前端设计

### 8.1 认证页面：独立 `login.html`（复用 review.html 先例）

六态同页，用 `?step=login|register|forgot|reset|change|verify` 切换区块，不引路由框架。

- 未登录拦截：`apiRequest` 收到 40101/40103 → 整页跳 `login.html?next=<原路径>`。整页跳转让内存 state 天然归零，比手动清 20 个模块态稳。
- 登录成功：`location.replace(next||'/')` 回原页。
- 认证页不加载主应用 22 个模块，首屏轻。

### 8.2 会话与 CSRF 的前端处理

- 前端**绝不碰** `yaya_session`（HttpOnly）。
- `csrf_token`：登录响应拿到 → 存 `sessionStorage['yaya_csrf_token']`（整页跳转后内存必丢）+ 内存工作副本；启动时若空则从 `yaya_csrf` cookie 读兜底。用 sessionStorage 而非 localStorage 是为缩小 XSS 留存面。
- `api.js:4-22` 集中收口：`credentials:'include'`；所有写操作自动加 `X-CSRF-Token`（豁免 login/register/forgot/reset，用 `skipCsrf`）；40101/40103 跳登录、40301 温柔提示（不跳，否则死循环）、42901 限速提示。
- `pron_coach.js:182` 的 FormData fetch 单独补 CSRF 头 + credentials；其余 8 处 ASR/TTS 不动。

### 8.3 uid 隔离落地

- uid 唯一来源 = `GET /api/auth/me` 的 `id`，不再自设。
- 新增 `js/auth.js` 的 `uidKey(uid)`：uid=1 保持原键，uid≥2 加 `__uN` 后缀。
- **顺序不可颠倒**：`main.js:24` `init()` 开头先 `await bootstrapAuth()` 拿 uid → 之后才读引导键。否则新账号读到 uid=1 的「已看过引导」漏引导。
- 6 个 localStorage 键改动态取值：`yaya_onboarding_seen`、`yaya_retention_dismissed`、`placement_done`、`placement_result`、`yaya_a1_path_done`、`pron_tip_shown`（+ sessionStorage `a1_path_launched` 切换时清）。

### 8.4 迁移 UX

- YU 首次登录 `must_change_password=true` → 跳 `?step=change`：「先把密码换成你自己的吧 🌱 呀呀用的是迁移来的临时密码……顺口好记最重要～」。
- `email_verified=0` 不挡学习，只在面板/成长页挂温和横幅提示验证。
- **注意死锁**：后端迁移须把 YU 的 `email_verified` 置 1，或对首次强制改密豁免验证，否则改密被 40301 卡死。

---

## 9. 数据迁移（id=1 / YU）

**推荐：脚本预设初始邮箱密码 + 首次登录强制改密**（不推荐「首次登录补设」——那需要无密码认领通道，公网部署前有被抢注 id=1 的窗口期）。

`backend/migrate_auth.py`（标准库 sqlite3，幂等）：
1. 执行 §4 全部 DDL。
2. 生成随机初始密码 `secrets.token_urlsafe(12)`，算 pbkdf2 哈希，打印到控制台交用户保存（不写库明文、不写文件）。
3. `UPDATE users SET email='<用户邮箱小写>', password_hash='...', email_verified=1, role='admin', must_change_password=1 WHERE id=1 AND email IS NULL;`

**数据保全**：XP290 / 52 卡 / 34 口语报告都在其他表按 `user_id=1` 关联，UPDATE 只动 users 行，零丢失。

---

## 10. 分阶段实施计划

| # | 步骤 | 内容 | 可并行 |
|---|---|---|---|
| 1 | DB migration | §4 DDL + migrate_auth.py + 加 must_change_password | 后端独立 |
| 2 | auth 核心 | auth.py：pbkdf2、session、限流、SMTP、token 工具 | 后端独立 |
| 3 | 认证依赖 | deps.py：current_user_id（cookie→session→uid） | 后端独立 |
| 4 | 认证路由 | routers/auth.py、routers/families.py（含 switch 端点） | 后端独立 |
| 5 | 装配 + CORS | app.py 注册 router、改 CORS、启动初始化 migration | 后端独立 |
| 6 | 数据隔离批量改造 | §5 的 46 处换参 + 30 端点加依赖 + 高危点 + 删除级联 | 后端（量大） |
| 7 | 前端改造 | login.html、auth.js、api.js、uid 隔离、家庭组面板、缓存升位 | **与 1-6 并行**（步骤 4 定契约后） |
| 8 | 测试 | 现有测试零改动回归 + 新增 auth/隔离/限流/CSRF 测试 | 步骤 6 后 |
| 9 | 部署前提 | Let's Encrypt 证书 + 域名 + ICP 备案 + .env 生产配置 | **全程并行**，上线前完成 |

---

## 11. 风险清单（Top 6）

1. **跨用户数据泄露（IDOR）**：`db.py:720-776` 是现成漏洞；所有端点强制带 uid 查询，逐一验收。
2. **隐式记账穿透遗漏**：7 处记账 + ai 建卡链仍硬编码，漏一处就串档。用 `grep` 计数做验收门禁。
3. **CSRF / 会话失守**：cookie 属性 + 双提交 token + token 只存哈希，漏一个写操作全被拒。
4. **邮箱验证死锁**：YU 迁移的 email_verified 与强制改密顺序。
5. **引导串档**：bootstrapAuth 必须早于所有本地键读取；整页跳转方案已降低此风险。
6. **公网部署阻塞**：域名备案 + 真证书是上线前提，非代码问题，需提前办。

---

## 12. 明确不做（ponytail）

- 不做：邮箱验证强制阻塞学习、记住我、多会话管理、密码强度动画、邮箱验证轮询、家庭组 switch 能力运行时探测（用常量开关，后端加端点后改一行）。
- 保留：`DEFAULT_USER_ID=1` 与全部默认参数（测试兼容基石）。
- 微信登录：不实现，仅预留 `provider/openid/unionid` 三列，资质齐了再补数据不改表。

---

## 13. 待用户确认的开放项

1. **SMTP 邮箱**：用哪个邮箱发验证/找回信（QQ / 163 / 企业邮箱），需要授权码。
2. **公网域名**：是否已有域名与备案；没有则需先办（决定能否真正公网访问）。
3. **YU 的登录邮箱**：迁移时给 id=1 绑定哪个邮箱。
4. 是否本轮确认后即进入实现（从步骤 1 migration 开始）。
