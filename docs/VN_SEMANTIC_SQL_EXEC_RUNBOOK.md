# VN P7 语义结算 SQL 上云 + 切 enforce 执行手册（TASK-0125）

> 状态：**已于 2026-12-10 全部执行完成**。目标应用改为站点应用 `wbapp_EJ9n73H0NPfXIMXefG2J9F`
> （TASK-0127 单账号迁移后云库在站点应用自身，原 §0 账号阻塞失效）。因新库为空，实际执行 =
> ①基础层重建（CLOUD_MIGRATION_MAP §6.1 两表+RLS+策略 / §6.3 vn_start/vn_reset/vn_simulate_admin /
> VN_SQL_RULES_MIGRATION §3-§5 十三函数）→ ②本文 step_01..12 → ③DCL → ④切 enforce → ⑤前端开关+发布。
> 22 函数已逐行指纹与 golden 通过源 100% 对齐；执行中发现并修复 `vn_semantic_delta` STRICT 与
> settlement NULL delta 两个边界缺陷（详见 TASK-0125 变更记录 2026-12-10 第二条）。本文其余内容保留作回滚参考。

## 0. 前置阻塞：账号归属（必须用户操作）

当前登录账号**不是**云服务版应用 `wbapp_Axofthq5Vhewj6RD0IncyL` 的 owner，实测：

- `db_exec_sql(list_tables, Axofthq5Vhewj6RD0IncyL)` → `18302 does not belong to caller`
- `workbuddy_cloud_service(inspect)` → 该应用 `lifecycleState=unknown (query failed)`
- 站点发布版 `wbapp_EJ9n73H0NPfXIMXefG2J9F` 与第三应用均无云服务（18304）

VN 数据表只存在于云服务版应用。按工具规则，权限错不能换 ID 绕过、不能重试，需用户切换账号。

**用户需做**：把 WorkBuddy 登录账号切到 `wbapp_Axofthq5Vhewj6RD0IncyL` 的 owner（即此前成功查改 `invited_emails` 白名单的那个账号）。切回后主理人先只读核验再执行。

## 1. 切账号后第一步：只读核验（必须先做）

```
db_exec_sql(mode=read, applicationId=wbapp_Axofthq5Vhewj6RD0IncyL,
  sql="SELECT proname, pg_get_function_identity_arguments(oid) AS args
       FROM pg_proc WHERE proname IN ('vn_step_atomic','vn_settlement','vn_semantic_mode')
       ORDER BY proname")
```

期望：
- `vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)` — 11 参，未上云前
- `vn_settlement(...,text)` — 9 参
- `vn_semantic_mode` 不存在

若 `vn_step_atomic` 已是 12 参，说明已上过云，跳过 §2 直接到核验。

## 2. 上云执行（切账号后由主理人逐条调用）

按序执行 `docs/generated/vn_semantic_sql_steps/step_01.sql` … `step_12.sql`：

| 步骤 | 内容 | mode | 失败处理 |
|---|---|---|---|
| 01 | `vn_semantic_mode()` 返回 shadow | migrate | 函数不存在则确认在 public schema |
| 02 | `vn_semantic_normalize(text)` | migrate | — |
| 03 | `vn_validate_semantic_verdict(jsonb,text)` | migrate | 依赖 02，必须先建 |
| 04 | `vn_semantic_delta(jsonb,text)` | migrate | 依赖 01/03 |
| 05 | `vn_settlement(11 参)` 覆盖 | migrate | 依赖 04；LOCKED 段未动 |
| 06 | `vn_step_atomic(12 参)` 覆盖 | migrate | 依赖 03/04/05；函数体含 `vn_runs%ROWTYPE` 需表已存在 |
| 07-12 | DCL：REVOKE/GRANT | migrate | **必须在 05/06 之后**（新签名才存在） |

执行要点：
- `db_exec_sql` 每次一条；用 `sqlBase64` 传含换行/引号的长函数体（避免转义损坏）。
- 任一步失败：停在该步，不要跳到下一步；DCL 顺序错会报 `function does not exist`。
- 12 条全部成功 = 上云完成，此时前端仍是 shadow 关态，线上零影响。

## 3. 上云后核验（read 模式，以系统目录为准）

```sql
-- 3.1 函数签名
SELECT proname, pg_get_function_identity_arguments(oid) args, prosecdef
FROM pg_proc WHERE proname LIKE 'vn_semantic%' OR proname IN ('vn_step_atomic','vn_settlement')
ORDER BY proname;
```
期望：`vn_step_atomic` 12 参、`vn_settlement` 11 参、4 个 `vn_semantic_*` 存在；`vn_step_atomic.prosecdef=true`。

```sql
-- 3.2 权限（proacl 直接看 grantee）
SELECT proname, proacl FROM pg_proc WHERE proname='vn_step_atomic';
```
期望：`vn_step_atomic` 仅 owner + `authenticated`（无 anon、无 service_role）；内部 4 函数 proacl 无 authenticated。

```sql
-- 3.3 三态当前值
SELECT vn_semantic_mode() AS mode;
```
期望：`shadow`（此时还未切 enforce）。

## 4. 切 enforce（用户已拍板「切 enforce，真机列为待办」）

切档**只改一个函数体**，一条 SQL：

```sql
CREATE OR REPLACE FUNCTION vn_semantic_mode() RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
  SELECT 'enforce'::text;
$fn$;
```

执行后用 §3.3 核验返回 `enforce`。

### 4.1 前端开关同步（否则语义判定不生效）

- 文件：`deploy_workbuddy/frontend/js/vn_semantic.js` 的 `SEMANTIC_V2_ENABLED` 改为 `true`
- SW 版本再升一级（当前 v13 → v14），所有 `?v=N` 同步
- 重新发布（完整后端参数，链接不变）
- 线上核验：`vn_semantic.js` 含 `SEMANTIC_V2_ENABLED=true`、`sw.js` 为 `yaya-cache-v14`

> 说明：SQL 侧 `vn_semantic_delta` 仅在 `vn_semantic_mode()='enforce'` 时调 affinity；前端不发第 12 参则 `v_sem` 为 NULL，不结算。两侧必须同时生效。

## 5. 回滚（任一环节出问题）

1. 前端 `SEMANTIC_V2_ENABLED` 改回 false 并升 SW、重发（立即停发第 12 参，线上回 P5 行为）；
2. SQL 侧切 off：
   ```sql
   CREATE OR REPLACE FUNCTION vn_semantic_mode() RETURNS text
   LANGUAGE sql IMMUTABLE STRICT SET search_path=public AS $fn$
     SELECT 'off'::text;
   $fn$;
   ```
3. 彻底恢复 11 参原函数：用 `data/cache/vn_sql_blocks/11.sql` + `13.sql` 原文 CREATE OR REPLACE 覆盖，并重做 DCL（见 `VN_CLOUD_SQL_EXEC.md` §7）。本接入不新增表/列，无需 DROP。

## 6. 剩余风险

- **真机 UI 端到端未验**（TASK-0126 RR-1）：切 enforce 前用户明确将其列为待办。SQL/前端均已本地验证，但登录用户实际点「记录这句→推进 step」未实测。闭环方法见 `tests/e2e/otp_resilient.sh`（发码频控冷却后用）。
- **作弊边界**：语义 verdict 由前端计算随第 12 参传入，服务端只做格式校验+evidence 子串校验（不信客户端 text，用 dialogue_turns 权威文本），伪造 verdict 最多 ±1 微调，用户已知情接受。
- 切 enforce 后若某幕好感异常，先用 §3.3 确认 mode，再查 `vn_trace.response_json` 的 `semantic_verdict`/`semantic_delta` 观测键定位。

## 变更记录

- 2026-12-10 创建：SQL 生成/拆分/自检/golden 全过，因账号归属阻塞未执行；待用户切 `wbapp_Axofthq5Vhewj6RD0IncyL` owner 账号后按 §1-§4 执行。
