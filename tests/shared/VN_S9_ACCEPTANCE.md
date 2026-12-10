# VN S9 验收清单（TASK-0116 P4 · quality-lead）

> 范围：Étrangère VN 出向契约、云端 SQL 判定、前端直调 RPC、红线断言与真机闭环。
> 架构口径（用户拍板）：**纯 SQL 判定，前端直调 SECURITY DEFINER RPC（`rpcCall('vn_step_atomic')`），
> 不经后端 Bearer 验签透传**；云后端 step 路径零 SQLite 写。
> 唯一真相：`docs/VN_P4_CONTRACT.md` §2（入参 9 / 出参 11 / 错误码 / 幂等 / 结算顺序）。
> 纪律：一律 venv 绝对路径；无重试、无 flaky 侥幸；一次运行一次结论。
> 标记：`[x]` 已自动化（已落测试/脚本并实跑）；`[~]` 待真机（需主理人/用户在云端配合）。
> **口径已收口（2026-12-08 用户拍板）**：客户端自报 `state_json` / `response_json` 的安全缺口按
> 「补完结算下沉」修复——`vn_settlement()` 在 SQL 内重算 level/affinity/flags/XP/成就，
> `vn_step_atomic` 完全不读客户端 state/response 做结算；云后端旧 VN 路由已移出部署包，
> Python 侧无 step 落库路径。1.6 / 1.7 / 4.2 / 4.4 / 4.6 / 4.7 的「暂不 final」标记随之解除。
> 质量门为**建议性（advisory）**：本角色给判定，最终放行由用户签字。

---

## 0. 环境与冻结路径

| 项 | 值 |
|---|---|
| Python | `D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe`（下文简写 `$PY`，**禁裸 python/pip**） |
| Node | 系统 `node`（实测 v22.23.4）；`node --test`，零 npm 依赖 |
| 仓库根 | `D:/code/tool_box/tools/french-learner`（下文简写 `$ROOT`，命令示例用相对于此的路径） |
| 后端 cwd | `$ROOT/backend`（五套件须在此 cwd 运行，适配层按相对路径加载冻结资产） |
| 云后端 cwd | `$ROOT/deploy_workbuddy_cloud/backend` |
| 契约 9 项 | `run_id, choice_id, dialogue_turn_ids, user_text_evidence, idempotency_key, client_version, content_version, affinity_config_version, step_no` |
| 出向禁字段 | `affinity / xp / flags / level / passed / achievements / owner_id` 及一切自报判定值，出向证据映射一律不带 |
| 直调 RPC | 云前端 `rpcCall('vn_step_atomic', <契约9项证据映射>)`；禁止 `fetch/apiRequest('/api/vn/step')` 回落后端 |

---

## 1. 自动门（全部 `[x]`，命令 + 通过判据 + 本轮实测）

### 1.1 [x] backend VN 六套件 · 94 例

```bash
cd $ROOT/backend
$PY -X utf8 -m unittest \
  tests.test_vn_config_contract tests.test_vn_rules \
  tests.test_vn_economy tests.test_vn_redlines \
  tests.test_vn_step_atomic -v
```

- 判据：`Ran 94 tests` + `OK`；0 failure / 0 error / 0 skip。
- 覆盖：配置冻结契约、speech_act 规则层、XP 经济（方案 A）、五条红线、`vn_step_atomic` 权威结算、
  `chat.py` 回传 `user_turn_id`（2 例）。
- 本轮实测：**94/94 PASS**（15.806s）。任一例 FAIL → 门控 FAIL，禁止进入真机。

### 1.2 [x] speech_act JS/Python 双端互测 · 58 例

```bash
cd $ROOT
$PY -X utf8 scripts/vn_dual_check.py
# 排查用：$PY -X utf8 scripts/vn_dual_check.py --list / --object g08 / --case g08_branch_01
```

- 判据：`[SUMMARY] 58/58 通过；失败 0 例` + `[质量门] PASS`；四元组
  `(passed, on_fail, hit_groups, flags_set)` Python 端 == JS 端 == golden。
- 本轮实测：**58/58 PASS**（14 对象全等）。脚本不重试、不随机化；不等即 FAIL 并打印五段中间量。
- 契约缺口例 `dual:false` 只作文档断言，不进四元组门控。

### 1.3 [x] 前端全量（本地零构建 node:test）

```bash
cd $ROOT/frontend
node --test tests/*.test.mjs
```

- 判据：`# pass` == `# tests`、`# fail 0`、`# cancelled 0`。
- 本轮实测：**144/144 PASS**（3.43s）。

### 1.4 [x] 云前端 shim 单测

```bash
cd $ROOT/deploy_workbuddy_cloud/frontend
node --test tests/*.test.mjs
```

- 判据：`# fail 0`、`# cancelled 0`。
- 本轮实测：**144/144 PASS**（P3 新增 `tests/vn_cloud.test.mjs` 后总数由 138→144，全绿）。
- P3 新测试路径：`deploy_workbuddy_cloud/frontend/tests/vn_cloud.test.mjs`（5 例）。
  - `defs` 零 fetch + 双版本键原样保留；`start/reset/simulate` RPC 名与参数类型严格一致；
    `state` 走 `selectRows(vn_runs/vn_trace)` + owner_id 投影；
    step 例命中 `rpcCall('vn_step_atomic')`，断言零 fetch / 零 Bearer / 参数仅契约 9 项，并覆盖 RPC 返回 jsonb 字符串的解析分支。
- `entry.contract.test.mjs` 视图基线已由 11→12，`/js/vn_engine.js` 加入 SW 白名单例外（P3 同步）。

### 1.5 [x] 云 Python shim 单测 · 18 例（含 1.6 的 2 例守卫）

```bash
cd $ROOT/deploy_workbuddy_cloud/backend
$PY -X utf8 -m unittest tests.test_cloud_shim tests.test_cloud_llm_tts
```

- 判据：`Ran 18 tests` + `OK`。本轮实测：**18/18 PASS**。
- 其中 `ChatCloudShimTests.test_cloud_shim_skips_all_sqlite_writes` 用
  `mock.patch.object(..., side_effect=AssertionError)` 守护 chat 端点零写；本轮新增的
  step 守卫（1.6）沿用同一手法。

### 1.6 [x] 云副本 step「零 SQLite 写」守卫（已转绿）

```bash
cd $ROOT/deploy_workbuddy_cloud/backend
$PY -X utf8 -m unittest tests.test_vn_cloud_shim -v
```

- 两条守卫：
  1. `test_step_function_never_opens_sqlite_connection`：仍在的 `vn_step_atomic` 只要打开 `db.get_conn`
     即 FAIL（`mock.patch.object(db, "get_conn", side_effect=AssertionError)`）。
  2. `test_source_has_no_vn_sqlite_write_sql`：云 vn.py（若仍存在）全文 `INSERT/UPDATE/DELETE ... vn_runs|vn_trace`
     命中即 FAIL。
- 两种 PASS 形态（均无 SQLite 写）：A. 云后端已删除 vn 路由 / 不再导出 `vn_step_atomic`
  （前端直调 RPC，Python 侧无 step 落库路径）；B. 函数仍在但只验签透传、不碰 `db.get_conn`。
- **最终实测：2/2 PASS**。P2 结算下沉 + P3 前端直调 RPC 落盘后，云后端旧 VN 路由
  （`deploy_workbuddy_cloud/backend/routers/vn.py`，与本地版逐字相同）已移出部署包至
  `data/cache/vn_router_legacy_20261208.py`（可恢复），`app.py` 同步移除 import 与 include_router；
  `vn_step_atomic` 守卫判形态 A（无 Python step 入口）→ 2/2 PASS。实测云后端 18 tests OK，
  `import app` 成功（79 routes）。若未来该守卫再 FAIL，说明 step 又走 Python，是真问题。

### 1.7 [x] 静态红线扫描（出向证据映射 + 前端直调 RPC）

```bash
cd $ROOT
$PY -X utf8 scripts/vn_redline_scan.py
```

- 红线：
  1. `R-OUT`（**非 step 资产，口径稳定、可 final**）出向 step 证据映射顶层键 ⊆ 契约 9 项
     （兼容 `p_` 前缀形参），无 `affinity/xp/flags/level/passed/owner_id` 等自报字段；
     **递归下钻嵌套层**——`p_state_json` / `p_response_json` 内若夹带 `affinity/xp/flags/level/passed`
     同样命中（对应 P2 已发现的客户端自报 `state_json` 击穿红线缺口）。已用自测样本验证：合法 9 项零命中，
     攻击样本精准报出嵌套 `level/affinity/flags/passed/xp_granted` 及行号。
  2. `R-RPC`（**team-lead 定稿口径**）云前端 step **必须** `rpcCall('vn_step_atomic', {...})` 直调；
     **禁止** Bearer / getAccessToken / Authorization 鉴权注入；**禁止** `backendRequest/fetch` 直发后端
     `/api/vn/step`。CLOUD_POST 注册键与视图 `apiRequest('/api/vn/step')` 是 shim 接管形态（shim 内转 RPC），
     不判「走后端」。直调参数顶层键 ⊆ 契约 9 项 + 4 空占位（`p_owner_id/p_event_id/p_state_json/p_response_json`
     传空值豁免，非空判越线）。
- 输出逐文件 PASS/FAIL/SKIP + 命中行号；判据：`FAIL=0` 且出向目标与云直调路由均 `PASS` → 质量门 PASS。
- 本轮实测（scan 自身语法 `py_compile` OK）：**PASS=3 / FAIL=0 / SKIP=5 → 质量门 PASS**。
  - PASS：云 `api.js`（R-OUT 契约 9 项 + R-RPC 唯一 `rpcCall('vn_step_atomic')` 直调 @L810）、
    云 `views/vn.js`（视图经 `apiRequest('/api/vn/step')` 交 shim 接管）。
  - SKIP=5 均为合法无关形态：本地 `api.js` / 本地 `views/vn.js`（本地部署非云 shim 管辖）、
    云 `views/vn.js` 的 R-OUT 视图无 RPC 参数对象、`main.js`、`vn_engine.js`（仅注释含 vn_step_atomic）。
  - 自测红线有效：Bearer/getAccessToken/Authorization → 命中；fetch/backendRequest 直发 step → 命中；
    shim 注册键与视图 apiRequest → 不误伤；4 空占位 → PASS，非空占位/嵌套 affinity → FAIL。

### 1.8 [x] 云 SQL 只读核验（数据库工具，仅 SELECT / 元数据查询）

在目标应用（本轮 `wbapp_Axofthq5Vhewj6RD0IncyL`，PG 17.11）用云数据库只读工具执行：

```sql
-- S1 表与 RLS 开关
SELECT relname, relrowsecurity FROM pg_class WHERE relname IN ('vn_runs','vn_trace');
-- S2 两个 UNIQUE 物理保证
SELECT conname, conrelid::regclass AS tbl FROM pg_constraint WHERE conname LIKE 'vn_%' ORDER BY 1;
-- S3 RLS 策略（各仅一条 authenticated SELECT）
SELECT tablename, policyname, roles, cmd FROM pg_policies WHERE tablename IN ('vn_runs','vn_trace');
-- S4 四个 RPC 签名 / SECURITY DEFINER / 授权
SELECT proname, pg_get_function_identity_arguments(oid) AS args, prosecdef, proacl::text
FROM pg_proc WHERE proname IN ('vn_start','vn_step_atomic','vn_reset','vn_simulate_admin') ORDER BY 1;
-- S5 step RPC 不得写 xp_events（期望 0 行）
SELECT proname FROM pg_proc WHERE proname='vn_step_atomic' AND prosrc ILIKE '%xp_events%';
-- S6 真机前数据基线（期望 0/0）
SELECT (SELECT count(*) FROM vn_runs) AS runs, (SELECT count(*) FROM vn_trace) AS traces;
```

- 判据：
  - S1 两表存在且 `relrowsecurity=true`；
  - S2 含 `UNIQUE(run_id, idempotency_key)` 与 `UNIQUE(run_id, step_no)`；
  - S3 各仅一条 `*_self_select`，`roles={authenticated}`、`cmd=SELECT`（无 INSERT/UPDATE/DELETE 策略）；
  - S4 四函数均 `prosecdef=true`；`vn_step_atomic` 签名 11 参
    `(uuid,text,text,integer,text,text,text,jsonb,jsonb,jsonb,text)`；
    **新架构下 `vn_step_atomic` 须 `GRANT EXECUTE ... TO authenticated`**（前端 SDK token 直调的前提，anon 无权限），
    同时 RPC 内必须 `owner_id == auth.uid()` 强校验（见 4.6 / 4.7）；不得因开放执行而拆掉 owner 门。
  - S5 返回 0 行；S6 真机前 0/0。
- 已核基线（2026-12-08 主理人执行记录，见 `docs/VN_CLOUD_SQL_EXEC.md`）：20 条 SQL 全成，26 表，
  4 函数 SECURITY DEFINER，RLS 与 UNIQUE 到位；测试行已清零。
- TASK-0116 复跑补记：18 个 `vn_*` 函数存在；`vn_step_atomic` 为 11 参、`prosecdef=true`，
  `proacl = owner + authenticated`（anon / service_role 均已撤销）；SQL 函数体按 `auth.uid()` 定 owner
  并 `SECURITY DEFINER` 写库，owner 门未因 GRANT 放开而拆除。S5 / S6 随真机前最后一遍只读核验（工具已恢复，与真机 4.8 一并做）。

---

## 2. SQL golden 对拍流程（`[x]` 非 step 资产，口径稳定、可 final；脚本由 P2 产出）

> 对拍对象是 speech_act 规则层（纯函数、无结算写入），与 step 结算架构决策无关，
> 故本门不受「暂停 step 断言」影响，按既定口径执行即可放行。

1. 前置：P2 产出 `scripts/vn_sql_rules_check.py`；主理人用 `$PY` 执行，生成 `.sql` 产物（落盘路径以脚本输出为准）。
2. 取期望：读 `tests/shared/vn_golden.json` 的 14 对象 / 58 例 `expected` 四元组
   `(passed, on_fail, hit_groups, flags_set)`。本轮已确认 `vn_dual_check.py --list` 口径为 58 例。
3. 取 SQL 侧结果：对每条 golden case，用只读方式在云端执行对应 SQL（SELECT 或 SECURITY DEFINER 函数），
   采集同四元组；禁止在生成脚本里写死 golden 值再回读（那是对拍自证，不是验证）。
4. 逐条 diff：三方比较 `python_output == sql_output == golden_expected`，逐例打印 `case_id / input / py / sql / golden`；
   任一不等即 FAIL，打印五段中间量（normalize / groups / min_hits / forbidden / branch）。
5. 判据：**58/58 全等**方可签字；与 1.2 的 Python↔JS 互测共同构成三端一致性。
6. 纪律：脚本不实现重试/随机化，一次运行一次结论；`dual:false` 的契约缺口例不进对拍门。

执行记录：
- 脚本已产出：`scripts/vn_sql_rules_check.py`（P2）。本地回归 venv python 运行 OK——
  golden 用例 **59 条**，SQL → `docs/generated/vn_sql_rules_golden.sql`，
  Python 期望 → `docs/generated/vn_sql_rules_expected.json`；严格基线 **58 条 / 0 差异**。
- `g12_gap_01` 按 golden 自带 `contract_gap:true / dual:false` 仅生成 SQL 供观察、不进门控；
  `g05b_boundary_01` 用例级 pattern 覆盖已正确处理。
- 云端执行准备：先生成 6 个分批比对 SQL（`data/cache/vn_golden_batches/batch_01..06.sql`，
  每批输出 `passed / failed / failed_ids`，jsonb 语义比较，规避键序漂移）；长批次 base64
  在人工转录时两次损坏（byte 13197 / 2936 / 2804，属传输层手误、非 SQL 缺陷），
  改由脚本拆为两条/单条短批次（`data/cache/vn_golden_small/s01..30.sql`、
  `data/cache/vn_golden_single/c21..59.sql`，单条 b64 1356–2268 字符）逐批执行。
- **云端执行记录（2026-12-08，主理人，`mode=read` 只读，应用 `wbapp_Axofthq5Vhewj6RD0IncyL`）**：
  - batch 01（case 1–10）：`passed=10, failed=0, failed_ids=null`；
  - batch 02（case 11–20）：`passed=10, failed=0, failed_ids=null`；
  - 单条 c21–c59（case 21–59，39 条）：逐条 `passed=1, failed=0, failed_ids=null`。
  - 汇总：**59/59 全等，0 失败，失败 case_id 无**。门控 58 例全过；
    `g12_gap_01` 为观察项（golden 自带 `contract_gap:true / dual:false`），云端同样返回与
    期望一致的语义结果，不进门控。三方 `python_output == sql_output == golden_expected` 成立。
  - 覆盖法语重音/撇号/连字、中文混合 case（`g09_mixed_01` / `g13_mixed_01`）、同意双闸
    （`g12_*`，`consent_L2_L3` / `consent_L3_L4`）与自报 flags 分支（`g11_*`）。
- 结果判定：**云端 58/58（门控）PASS**，可执行签字（advisory，最终放行由用户签字）。

---

## 3. 红线断言与验证方法（全部 `[x]` 自动断言已落 1.1 套件）

### 3.1 [x] 客户端自报 affinity / XP / flag / level / passed 无效

- 断言所在：`backend/tests/test_vn_step_atomic.py`（静态契约 `INPUT_FIELDS` 恰 9 项）、
  `test_vn_redlines.py`、`test_vn_economy.py`。
- 验证：在证据映射中额外塞入 `affinity={...}, xp=99999, flags=["forged"], level=9, passed=true`，
  调用 SQL RPC / `vn_step_atomic(payload, uid)`：出参 `state_json.level/affinity/flags` 与不塞字段时**逐字段相同**，
  `xp_granted` 仍为 `min(通过轮数×3,12)`；`vn_trace` 只记权威值。自报判定字段不存在写入路径。
- 静态侧：`scripts/vn_redline_scan.py` R-OUT 扫描出向证据映射顶层键，**并递归下钻嵌套层**——
  若把 `affinity/xp/flags/level/passed` 塞进 `p_state_json` / `p_response_json` 等嵌套对象，
  同样命中并报行号（P2 缺口防线的静态兜底）。R-RPC 直调判定见 1.7（定稿 PASS）。

### 3.2 [x] 法语唯一钥匙（权威文本只认服务端 `dialogue_turns.fr`）

- 口径：服务端以 `dialogue_turns` 中**属主=当前 uid、role=user、未消费、created_at ≥ run.created_at** 的 `fr`
  为唯一权威文本；`user_text_evidence.text` 仅作审计比对，`normalize_text` 后必须落在权威集合内，
  否则 41003 `reason=text_mismatch`（`routers/vn.py:791-794`）。
- 验证三步：
  1. 篡改 `evidence.text` 使其与所选 turn.fr 不一致 → 41003，state/trace 零变化；
  2. 客户端自报 `passed=true` 但 turn.fr 不满足 pattern → 41004，affinity/level/flags 不变；
  3. 传他人 uid 的 turn id → 41009（不属本 run），不得计入证据。
- 客户端无法凭空造证据：口语/文本通道只在 `evidence.channel ∈ {speech,text}` 内引用，权威文本不从 body 取。

### 3.3 [x] 零 xp_events 写入（SQL 路径下）

- 自动侧：`test_vn_economy.py` 断言 `xp_events.source ⊆ DAILY_CAPS.keys()`、禁 `vn_choice/vn_event`，
  `vn_step_atomic` 全文无 `xp_events` 写入；`test_vn_redlines.py` 运行时封顶/正交/幂等。
- SQL 侧：1.8 的 S5 查 `vn_step_atomic.prosrc` 不含 `xp_events`（期望 0 行）；
  真机侧：4.8 记录 step 前后 `xp_events` 行数不变。
- 口径：`xp_granted = min(本步通过 speech_act_match 的 turn 数 × 3, 12)` 只读回传，
  不写 `xp_events`；第 5 轮照发只封顶，不判失败。

---

## 4. 真机清单（全部 `[~]` 待真机；需主理人/用户邮箱收码配合）

> 执行顺序建议 4.1 → 4.2 → 4.3 → 4.4 → 4.5 → 4.6 → 4.7 → 4.8；每项的「判据」未满足即停止后续。
>
> **口径状态**：结算下沉已完成，8 项真机清单口径全部定稿；均为 `[~]`，待用户登录配合逐项验收。
> 下表保留原分项描述，不再有「暂不 final」项。

### 4.1 [~] 邮箱收码登录（✅ 非 step，可 final）

- 步骤：真机登录页输入邮箱 → 请求验证码 → 收码 → 填入 → 登录。
- 预期：签发 SDK token，`sessionEmail` 与输入一致；错码/无码不签发。
- 判据：能进入应用且 `/api/auth/me` 返回本人档案。

### 4.2 [~] start → step → state 闭环（前端直调 RPC）
- 步骤：`POST /api/vn/start`（带双版本）→ 记 `run_id`；前端 `rpcCall('vn_step_atomic', 契约9项证据映射)` 直调
  （**不经 `/api/vn/step` 后端路由**）；`GET /api/vn/state?run_id=...` 读回。
- 预期：start 返回 `run_id` / `step_no=0`；step `code=0`、`step_no=1`、`replayed=false`；
  state 读回 `step_no=1`、`trace_count=1`、`state_json` 含双版本与权威 level/affinity/flags。
- 判据：三端点同一 owner，状态一致；不得出现 41007；网络面板确认 step 为 RPC 请求、无 `/api/vn/step` 后端调用。

### 4.3 [~] 跨 owner 41008（✅ 非 step 越权门，可 final）

- 步骤：用户 A 创建 run；用户 B 用自己的 SDK token 对 A 的 run 发起 step 直调与 state 读。
- 预期：两者均 `code=41008`；A 的 run/trace 数据不变。
- 判据：无任何越权写；RLS `owner_id=auth.uid()` + RPC 内 owner 校验双门生效。

### 4.4 [~] 幂等重放（前端直调）
- 步骤：同一 `(run_id, idempotency_key, step_no)` 经 RPC 直调连发两次（间隔 > 1s，排除并发去重侥幸）。
- 预期：首次 `replayed=false`，二次 `replayed=true` 且**逐字段相同**（除 replayed）；
  `vn_trace` 行数只 +1。
- 判据：`UNIQUE(run_id, idempotency_key)` 物理保证 + 首次响应快照，不二次结算。

### 4.5 [~] 41006 同意双闸
- 步骤：构造 L2→L3 临界存档，分别提交 (a) 池内同意句 + 正确 `agree_text_id`、 (b) 自由文本同意、
  (c) 错误 gate 前缀的 `agree_text_id`。
- 预期：(a) `code=0` 且 level 升至 3；(b)/(c) `code=41006`，`data.message` 写明规范 token
  （`privacy_scope_blocked / phase_gate_unmet / level_insufficient`）；失败零写入。
- 判据：**41007 永不出现**（保留位）；相位/隐私/L 级不足统一落 41006 + 明确原因。

### 4.6 [~] authenticated 直调被授权 / 伪造 owner 被 SQL `auth.uid()` 门拒
- 步骤：有效 authenticated SDK token 直调 `vn_step_atomic`：(a) 传自己的 run + 合法证据；
  (b) 把 `owner_id` 伪造成他人、或传他人的 run。
- 预期：(a) 正常步进（新架构必须允许 authenticated 执行该 RPC）；(b) `code=41008` / 权限拒绝，零写入他人 run。
- 判据：**授权执行 ≠ 放弃 owner 门**——RPC 内 `owner_id == auth.uid()` 强校验必须生效；
  复跑 1.8 的 S4 确认 `proacl` 含 authenticated 且 RLS SELECT 策略未放开写。

### 4.7 [~] authenticated SDK token 直调鉴权（原 Bearer 验签项作废）
> 新架构无后端 Bearer 透传链路，本项改为验证 SDK token 直调 RPC 的身份闸门。

- 步骤：以三种身份直调 `vn_step_atomic`：(a) 无 token（anon）；(b) 有效 authenticated SDK token 调自己的 run；
  (c) 有效 token 但伪造 `owner_id`。
- 预期：(a) 被拒（RPC EXECUTE 仅 grant authenticated，anon 无权限）；(b) 通过并返回权威出参；
  (c) 被 SQL 内 `auth.uid()` 门拒（41008 / 权限拒绝，与 4.6 一致）。
- 判据：身份闸门在 SQL RPC 内生效；无 token 不可写、有效 token 只能写自己的 run。

### 4.8 [~] 零 xp_events 写入真机核验（✅ 非 step 红线，可 final）

- 步骤：记录 step 前 `SELECT count(*) FROM xp_events WHERE owner_id = auth.uid() AND day = current_date`；
  完成一次成功直调 step；再查。
- 预期：行数不变；出参 `xp_granted = min(通过轮数×3,12)`，仅展示与上层归因。
- 判据：SQL 路径下 `xp_events` 零新增（与 3.3 自动断言一致）。

---

## 5. 质量门判定（advisory）

| 门 | 口径状态 | 当前判定 | 阻塞项 |
|---|---|---|---|
| 自动门 1.1–1.3 / 1.5 / 1.6 | ✅ 可 final | **PASS** | 94 + 58 + 144 + 18 全绿，零 SQLite 守卫 2/2 |
| 云前端单测 1.4 | ✅ 可 final | **144/144 PASS** | rpcCall 直调断言 + 零 fetch / 零 Bearer，全绿 |
| 云 SQL 结构核验 1.8 | ✅ 已核（S4） | **PASS** | 18 个 vn_* 函数齐；step 11 参 / SECURITY DEFINER / proacl=owner+authenticated |
| SQL golden 对拍 2 | ✅ 云端已签字（2026-12-08） | **云端 59/59 PASS（门控 58）** | `mode=read` 只读对拍，0 失败；`g12_gap_01` 观察项语义一致、不进门控 |
| 红线扫描 1.7 · R-OUT + R-RPC | ✅ 定稿 | **PASS** | PASS=3 / FAIL=0 / SKIP=5；无自报、无鉴权注入、无后端直发 |
| 真机 4.1–4.8 | ✅ 口径定稿 | **MISSING** | 待用户邮箱收码 + 云端登录闭环，8 项全部未做 |

**总判定：CONCERNS（未达 QA 放行条件）**。结算下沉与前端直调已落盘，
静态/本地自动门全绿，云端 SQL golden 59/59（门控 58/58）对拍已签字；
**唯一剩余硬阻塞：真机 8 项（4.1–4.8）待用户配合**。真机闭环并由用户签字后方可转 PASS。
