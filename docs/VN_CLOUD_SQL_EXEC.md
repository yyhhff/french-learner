# VN P4 云端 SQL 执行清单（TASK-0115 工程核对）

> 依据：`deploy_workbuddy_cloud/docs/CLOUD_MIGRATION_MAP.md` §6（与 `deploy_workbuddy/docs/` 同源）。
> 契约唯一真相：`docs/VN_P4_CONTRACT.md`。
> **2026-12-08 主理人已在云端执行全部 20 条 SQL 并完成核验，详见文末「执行记录」。**

## 一句话结论

云端现有 **24 表 = §3 预期的 19 核心表 + 5 模块表**，恰缺 `vn_runs` / `vn_trace` 两张 VN 表，与「尚无 vn_runs/vn_trace」完全吻合；执行 §6.1 后达到 26 表即与 §3 预期闭合，另有 **两条执行顺序前置依赖**（见下）必须遵守，否则会报「函数不存在」或 `%ROWTYPE` 解析失败。

## 前置依赖与执行顺序（重要）

文档排版为 §6.1 → §6.2 → §6.3，但**实际执行顺序必须是 §6.1 → §6.3 → §6.2**：

1. §6.2 的 `REVOKE/GRANT ON FUNCTION` 要求函数**已存在**；照原排版先执行会报 `function ... does not exist`（这正是已修 bug 的成因，签名也须与 §6.3 严格一致）。
2. §6.3 的 `vn_step_atomic` 函数体声明 `v_run vn_runs%ROWTYPE`，plpgsql 创建时解析该复合类型 → `vn_runs` 表必须先于函数创建。
3. 平台需提供 `auth.uid()`；`gen_random_uuid()` 在 PG13+ 内置，低版本需先 `CREATE EXTENSION IF NOT EXISTS pgcrypto`（知识缺口，需按云端实际版本确认）。
4. `vn_simulate_admin` 查询 `users` 表（云端 24 表内已含），无阻塞。
5. `vn_trace` 的 `UNIQUE(run_id, idempotency_key)` + `UNIQUE(run_id, step_no)` 是幂等与首快照语义的物理保证，建表时不得裁剪。
6. RLS 只给 `authenticated` 的 `SELECT`；写入全部经 SECURITY DEFINER RPC。REVOKE 必须先于 GRANT。

## 已修复的签名 bug（两份文档均已改，仅 §6.2 签名字符串）

| 函数 | 修复前（§6.2） | 修复后（与 §6.3 严格对齐） |
|---|---|---|
| `vn_start` | `(uuid,text,text,jsonb)` | `(bigint,text,text,jsonb)` — 首参 bigint |
| `vn_step_atomic` | `(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text,text)`（12 参） | `(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)`（11 参，删尾部多余 text） |
| `vn_reset` | `(uuid)` | 一致，未改 |
| `vn_simulate_admin` | `(text,integer)` | 一致，未改 |

## 逐条 SQL 清单（按推荐执行顺序编号）

`mode` 取值：`DDL` 建表 / `IDX` 索引 / `RLS` 开关 / `POLICY` 策略 / `FUNC` 函数 / `DCL` 授权；括号内为重复执行安全性。

| 序号 | 用途 | mode | 签名核对结果 |
|---|---|---|---|
| 1 | `CREATE TABLE IF NOT EXISTS vn_runs` | DDL（幂等） | 不涉及（§6.1 无函数签名） |
| 2 | `CREATE INDEX IF NOT EXISTS idx_vn_runs_user` | IDX（幂等） | 不涉及 |
| 3 | `ALTER TABLE vn_runs ENABLE ROW LEVEL SECURITY` | RLS（幂等） | 不涉及 |
| 4 | `CREATE POLICY vn_runs_self_select`（authenticated SELECT，owner_id=auth.uid()） | POLICY（**非幂等**，重跑报 already exists） | 不涉及 |
| 5 | `CREATE TABLE IF NOT EXISTS vn_trace`（含两个 UNIQUE） | DDL（幂等） | 不涉及 |
| 6 | `CREATE INDEX IF NOT EXISTS idx_vn_trace_user` | IDX（幂等） | 不涉及 |
| 7 | `ALTER TABLE vn_trace ENABLE ROW LEVEL SECURITY` | RLS（幂等） | 不涉及 |
| 8 | `CREATE POLICY vn_trace_self_select`（authenticated SELECT） | POLICY（**非幂等**） | 不涉及 |
| 9 | `CREATE OR REPLACE FUNCTION vn_start(bigint,text,text,jsonb)` | FUNC（幂等） | §6.3 基准：4 参，首参 `p_seed bigint` |
| 10 | `CREATE OR REPLACE FUNCTION vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)` | FUNC（幂等） | §6.3 基准：11 参，末参 `p_choice_id text` |
| 11 | `CREATE OR REPLACE FUNCTION vn_reset(uuid)` | FUNC（幂等） | §6.3 基准：1 参 `p_run_id uuid` |
| 12 | `CREATE OR REPLACE FUNCTION vn_simulate_admin(text,integer)` | FUNC（幂等） | §6.3 基准：2 参，`p_seed text` |
| 13 | `REVOKE ALL ON FUNCTION vn_start(bigint,text,text,jsonb) FROM PUBLIC, anon` | DCL（幂等） | **已修正** uuid→bigint，与序号 9 严格一致 |
| 14 | `REVOKE ALL ON FUNCTION vn_step_atomic(...11 参...) FROM PUBLIC, anon, authenticated` | DCL（幂等） | **已修正** 12→11 参，与序号 10 严格一致 |
| 15 | `REVOKE ALL ON FUNCTION vn_reset(uuid) FROM PUBLIC, anon` | DCL（幂等） | 一致，与序号 11 匹配 |
| 16 | `REVOKE ALL ON FUNCTION vn_simulate_admin(text,integer) FROM PUBLIC, anon` | DCL（幂等） | 一致，与序号 12 匹配 |
| 17 | `GRANT EXECUTE ON FUNCTION vn_start(bigint,text,text,jsonb) TO authenticated` | DCL（幂等） | **已修正** uuid→bigint，与序号 9 严格一致 |
| 18 | `GRANT EXECUTE ON FUNCTION vn_step_atomic(...11 参...) TO service_role` | DCL（幂等） | **TASK-0115 历史**：12→11 参修正、仅 service_role；**TASK-0116 起改为 authenticated**（见文末方案B变更注记） |
| 19 | `GRANT EXECUTE ON FUNCTION vn_reset(uuid) TO authenticated` | DCL（幂等） | 一致，与序号 11 匹配 |
| 20 | `GRANT EXECUTE ON FUNCTION vn_simulate_admin(text,integer) TO authenticated` | DCL（幂等） | 一致，与序号 12 匹配 |

> 序号 9–12 的 SQL 文本见 §6.3 代码块；序号 13–20 的 SQL 文本见 §6.2（已修复版）。序号 4/8 若需重跑，先 `DROP POLICY IF EXISTS ...`，其余可原样重复执行。

## 后端 vn.py RPC 调用核对

**结论：vn.py（主仓 + 两个 deploy 副本逐字一致）当前是 SQLite 直连实现，全文无 `.rpc(` / `cloud.` / `database.` 调用**（Grep 验证零匹配）。文档 §2.7/§6 描述的是云侧 shim 的**目标形态**，尚未落到该 Python 文件；因此不存在「已写错的实参数」可核对，**无需修改 vn.py**。云端 shim 应按下列形态调用：

| 端点 | §6.3 RPC | 正确调用形态（形参顺序/类型，共几个） | vn.py 字段来源 | 核对结果 |
|---|---|---|---|---|
| `POST /api/vn/start` | `vn_start` | `(p_seed bigint, p_content_version text, p_affinity_config_version text, p_state_json jsonb)` — 4 参 | `seed`(int/hash32)、`content_version`、`affinity_version`、`state`(_engine.new_state 投影) | 个数/顺序一致；`p_seed` 须按 bigint 传，勿按 uuid |
| `POST /api/vn/step` | `vn_step_atomic` | `(p_run_id uuid, p_owner_id text, p_idempotency_key text, p_step_no integer, p_content_version text, p_affinity_config_version text, p_event_id text, p_state_json jsonb, p_response_json jsonb, p_dialogue_turn_ids jsonb, p_choice_id text)` — **11 参** | `run_id`、`p_owner_id`(TASK-0116 起 deprecated 占位，P3 传 NULL/`''`)、`idempotency_key`、`step_no`、cv/av、`event_id`、`state`/`response`、`dialogue_turn_ids`、`choice_id` | 个数/顺序一致；**TASK-0116 方案B 变更**：判定下沉 SQL，经 auth.uid() 校验后 `authenticated` 可调；owner 一律取 auth.uid()，非空伪造 p_owner_id → 41008；详见 `VN_SQL_RULES_MIGRATION.md` |
| `GET /api/vn/state` | **无对应 RPC** | §2.7 定义为 A 类：`vn_runs.select(*).eq(owner_id).eq(run_id).single()` + `vn_trace` count | vn.py 直接 SQL SELECT | 不适用，无需改签名 |
| `POST /api/vn/reset` | `vn_reset` | `(p_run_id uuid)` — 1 参 | `body.run_id` | 个数/顺序一致 |
| `POST /api/vn/simulate-admin` | `vn_simulate_admin` | `(p_seed text, p_ticks integer)` — 2 参 | `seed`(vn.py 为 **int**)、`ticks`(clamp 0..365) | 个数一致但**类型不一致**：shim 须把 seed 显式转 `text` 再传，否则可能类型不匹配（见知识缺口） |

## 风险与知识缺口（需主理人确认）

- **seed 类型**：§6.3 的 `vn_simulate_admin(p_seed text)` 与 vn.py 的 int seed 不一致；PostgREST 是否把 JSON number 隐式转 text 未验证，按「显式 `String(seed)`」处理最稳。该 RPC 只做管理员门 + 回显，模拟本体在 Python，故不影响业务正确性。
- **云端版本**：`gen_random_uuid()` / `auth.uid()` 的可用性取决于 WorkBuddy 托管 PG 实际版本与 auth schema，本轮未调用云数据库工具核实。
- **表清单**：24 张表仅按**数量**与 §3（19+5）核对；表名逐一对齐需主理人在执行 §6.1 前用现有表清单复核（本角色按约束未调用云数据库查询工具）。

## 执行记录（2026-12-08，主理人）

- **目标应用**：`wbapp_Axofthq5Vhewj6RD0IncyL`（切回原账号后恢复访问；24 表齐全、vn_* 执行前为空）。
- **环境实测**：PG **17.11**，`gen_random_uuid()` 与 `auth.uid()` 均存在 → 无需 pgcrypto 扩展。
- **执行顺序**：§6.1（8 条）→ §6.3（4 函数）→ §6.2（8 条 DCL），共 **20 条全部成功**，与工程成员前置依赖一致。
- **核验结果**：
  - `vn_runs` / `vn_trace` 两表创建，字段/默认值/两个 UNIQUE 与 §6.1 一致；`list_tables` 由 24→26 表。
  - RLS：`pg_class.relrowsecurity=true` 两表均启用；各有且仅有一条 `*_self_select`（`authenticated` / `owner_id=auth.uid()`）。注：`describe_table` 的 `RLSOn:false` 是平台元数据缓存未刷新，以 `pg_class` 为准。
  - 函数：4 个均 `SECURITY DEFINER`，签名与修复版 §6.2 严格一致；`vn_step_atomic` 的 `proacl` **仅 service_role + owner**，`authenticated` 已排除 → 客户端无法自报判定结果。〔**TASK-0116 方案B 变更注记**：以上是 2026-12-08 执行时的历史事实；本轮起 `vn_step_atomic` 改为 `authenticated` 可执行、service_role 撤销，判定改在 SQL 内由 `vn_speech_act_match` 完成；新函数清单与 DCL 见 `docs/VN_SQL_RULES_MIGRATION.md`。DDL/DCL 仍由主理人统一执行，本条记录未被追溯改写。〕
  - 表级授权：平台默认已给 `authenticated` 全权限、`anon` SELECT；无 INSERT/UPDATE/DELETE 策略 → 第二道门挡住客户端直写，"写入仅 RPC"成立。
- **存档闭环冒烟**（migrate 角色，显式 owner）：`vn_start` 在无 JWT 时抛 41008（身份闸门生效）；直接插入测试 run 后，`vn_step_atomic` 正常步进返回 `{"passed":true}`、同 idem key 重放返回 `replayed:true` 且 trace 不增、跳步返回 41001；终态 step_no=2 / trace=2 符合预期。测试行已全部删除（0 runs / 0 traces），4 函数保留。
- **本地回归**：`test_vn_step_atomic` 22/22 + `test_vn_economy`/`test_vn_redlines` 32/32 全绿（venv python，cwd=backend）。
- **范围界定**：云端真机存档闭环（登录用户 start→step→state 读回）仍需用户邮箱收码配合；且 `vn.py` 当前为 SQLite 直连（无云 RPC 调用），本轮完成的是**云端 schema/RPC 落地**，前端 S9 接线与云 shim 改造属后续任务。

## 待审批项

- 未做 git commit；两份 `CLOUD_MIGRATION_MAP.md` 的 §6.2 签名修复、`docs/VN_CLOUD_SQL_EXEC.md`（新增）与 `tasks/` 登记为本轮改动。
- `vn_simulate_admin` 的 seed 类型差异（text vs vn.py int）留给后续云 shim 任务显式转 `String(seed)`。

## TASK-0116 规则层 DDL 执行记录（2026-12-08，主理人）

- **目标应用**：`wbapp_Axofthq5Vhewj6RD0IncyL`；沿用 `docs/VN_SQL_RULES_MIGRATION.md` 导出的 SQL 块（缓存 `data/cache/vn_sql_blocks/00..15.sql`）。
- **执行范围**：块 08–13 + 块 14（DCL）。前 8 个基础函数（normalize / inject_slots / pg_regex / any_of_hits / frozen_pattern / frozen_slots / frozen_event_meta / frozen_cfg）在会话前半段已建并实测。
  - 新建：`vn_draw(numeric)`、`vn_level_for_points(integer)`、`vn_state_project(jsonb)`、`vn_pick_event(jsonb)`、`vn_settlement(9 参)`、`vn_speech_act_match(text,jsonb,jsonb)`。
  - 替换：`vn_step_atomic(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)` 改为 SQL 内判定 + `vn_settlement` 权威结算；`p_state_json` / `p_response_json` / `p_owner_id` / `p_event_id` 降级为 deprecated 占位，不参与结算与 owner 判定。
  - DCL：`vn_step_atomic` 撤销 `PUBLIC/anon/service_role`、仅授予 `authenticated`；13 个内部纯函数撤销 `PUBLIC/anon/authenticated`；`vn_speech_act_match` 保留 `authenticated` 可执行（供只读对拍）。
- **只读核验**（`pg_proc` / `pg_get_function_identity_arguments` / `prosecdef` / `proacl`）：
  - 18 个 `vn_*` 函数全部存在，签名与迁移文档一致。
  - `vn_step_atomic`：`prosecdef=true`，`proacl = owner + authenticated`（无 anon、无 service_role），11 参签名不变。
  - `vn_speech_act_match`：`proacl = authenticated + owner + service_role`；内部函数仅 owner + service_role。
  - `vn_start` / `vn_reset` / `vn_simulate_admin` 授权未变（TASK-0115 口径）。
- **云端 SQL golden 对拍（2026-12-08 补记，已完成）**：
  - 工具恢复后以 `mode=read` 在 `wbapp_Axofthq5Vhewj6RD0IncyL` 执行 `docs/generated/vn_sql_rules_golden.sql` 的 59 例对拍。
  - 6 批大 SQL（`data/cache/vn_golden_batches/batch_01..06.sql`）中 batch 01/02 各 10/10 通过；batch 03 起因 base64 人工转录损坏（byte 13197）中断。改由脚本拆成短批次
    `data/cache/vn_golden_small/s01..30.sql`（每批 2 例）与 `data/cache/vn_golden_single/c21..59.sql`（单例，b64 1356–2268 字符），逐批重跑。
  - 结果：**59/59 全等（`sql_result = py_expected`），0 失败，`failed_ids` 全为空**；门控 58 例全过，`g12_gap_01` 观察项语义一致、不进门控。覆盖中文混合 case、同意双闸（consent_L2_L3 / consent_L3_L4）与自报 flags 分支。
  - 已回填 `tests/shared/VN_S9_ACCEPTANCE.md` §2 执行记录与 §5 质量门表（SQL golden 由「未签字」改为「云端 59/59 PASS」）。全过程只读，未对云库做任何写操作。
