# VN_P4 服务端测试夹具与适配层约定（TASK-0114 · quality-lead）

> 配套唯一接口真相：`docs/VN_P4_CONTRACT.md` §2。本文只记录 QA 测试夹具的**口径与适配层校准**，
> 不复制 ENG 实现、不改 ENG 文件。

---

## 1. 测试文件所有权（本轮）

| 文件 | 角色 |
|---|---|
| `backend/tests/test_vn_step_atomic.py` | 11 权威测试点 + 静态契约 + 41007 守护；含共享适配层（World / make_payload / call_step） |
| `backend/tests/test_vn_economy.py` | XP 经济（方案 A）：静态 source 白名单 + 运行时封顶/正交/幂等 |
| `backend/tests/test_vn_redlines.py` | 五条红线：规则层静态 + RPC 运行时 |
| `tests/shared/vn_step_fixtures.md` | 本文，夹具口径 |

冻结只读（本轮不碰）：`tests/shared/vn_golden.json`、`backend/tests/test_vn_rules.py`、
`backend/tests/test_vn_config_contract.py`、`docs/VN_P4_CONTRACT.md`。

---

## 2. 适配层（已按 ENG 落盘接口校准）

ENG 实际落盘：`routers/vn.py` 提供契约服务函数 `vn_step_atomic(payload: dict, uid=1) -> dict`
（纯 dict，HTTP 外壳为 `POST /api/vn/step`）。适配层：

- `_discover_step()`：优先 `routers.vn.vn_step_atomic`，`inspect.signature` 按形参名绑定
  `payload` / `uid`（兼容旧 `(uid, body)` 形态）；回退 HTTP TestClient（带会话 + CSRF）。
- `World`：patch `db.get_conn` → 临时 SQLite，调 ENG 自己的 `db.init_db()` + `gamify.init_tables()`
  建表（杜绝自造 schema 漂移），主库零污染。
- `make_payload()`：契约 §2.1 的 9 项入参；`choice_id` / `pattern_id` 取冻结事件 id
  （ENG 的权威映射接受事件 id / `{id}:continue` / `continue:{id}` / group id / `gNN` 别名）。
- **flaky 隔离**：每用例全新临时库 → `vn_trace` 消费记录天然隔离（消费校验走表查询，无进程级消费缓存）；
  `_IDEM_CACHE`（幂等重放快照，键 `(uid, run_id, idem)`）是进程级全局，`World.__init__` 每用例
  clear 以防跨例重放污染。
- run 构造：`create_run()`（普通幕）、`create_consent_run()`（anais L2、projected 跨 L3，
  并预置 NPC 池内同意句 turn）用于 consent_L2_L3 闸门测试。

> **偏差上报规则**：ENG 接口若再变，只改本适配层，不改 ENG 文件、断言口径不放松；
> 与契约的实质偏差回传主理人裁定。

---

## 3. 入出参冻结口径（测试断言按此写）

- 入参 9 项：客户端提交 affinity/xp/achievement/flag/level 一律忽略并重算。
- 出参 11 项：`code/step_no/replayed/state_json/flags_set/branch_ref/level_changes/
  affinity_changes/xp_granted/achievements/evidence`。
- 幂等：`replay == {**first, replayed: true}`、`first.replayed is False`、`first.code==0`，
  不追加 `vn_trace`、不二次结算 `state_json`。
- 错误码：41001 非法 choice/跳步｜41002 双版本漂移｜41003 证据缺失｜41004 speech 未过｜
  41005 forbidden｜41006 consent/隐私/边界锁｜**41007 保留位，永不返回（守护断言）**｜
  41008 越权｜41009 turn 已消费/不属本 run。

### 与契约的偏差登记（ENG 当前实现，已按实际接口校准断言口径）

1. **41007 语义冲突 · 主理人已裁定（TASK-0114 开工前裁定）**：契约 §2.3 标 41007「保留不分配」，
   但 §2.6 步骤 7 写「相位门/privacy_scope 阻断 → 41007」，两处矛盾。裁定：**41007 永不 emitted；
   相位门未满足 / privacy_scope 阻断 / L 级(空池)统一归 41006**，响应 `data.message` 须写明规范 token。
   - 规范 token：`privacy_scope_blocked / phase_gate_unmet / level_insufficient`（置于 `data.message`）。
     ENG 源码（hash cae07509）三处均带规范 message：767 行 privacy / 929 行 phase / 378 行 level。
   - `TestGateBlockReason41006._reason()` **只认 `data.message` 的规范 token**，断言收紧到裁定规范，
     不读 `data.reason` 词表别名。边界锁（828 行 `boundary_lock`）属 consent 失败其他项、非三类规范
     token 之一，独立断言 `data.reason == "boundary_lock"`。
   - 静态守护 `test_no_failure_path_returns_reserved_41007_in_eng_source` 逐源码断言无 41007 返回。
2. **boundary_on_violation 位置**：ENG 把 `affinity_delta:-3 / lock_days:7` 置于出参
   `affinity_changes`（而非独立 `data.boundary_on_violation`）；断言读 `affinity_changes`。
   —— 数值口径 -3/lock7 不变。
3. **查无属主 turn**：ENG 对「turn 查无属主」返回 41009（契约 41003 描述"查无属主"，
   但 §2.3 亦将 41009 定为"不属本 run"）；断言按 41009（不属本 run 语义）。
4. **text_mismatch**：客户端 `evidence.text` 与 turn.fr 不一致 → 41003（`reason=text_mismatch`），
   在 speech_act 判定之前，故「speech 未过 41004」用例须令 evidence.text 与 turn.fr 一致。

---

## 4. XP 方案 A（冻结口径）

```
xp_granted = min(本步通过 speech_act_match 的 dialogue_turn_ids 数 × 3, 12)
```
- 只读：vn_step_atomic 零 `xp_events` 写入；VN 归因写 `vn_trace`。
- `xp_events.source ⊆ DAILY_CAPS.keys()`（查 source 字面量）；禁 `vn_choice` / `vn_event`。
- 第 5 轮 chat XP 照发、照常过、照常推进，只封顶 12（不得断言第 5 轮失败）。
- 三条正交：①chat 累进(detail=scene)≤12 ②`effects.xp` 无第二笔 ③成就 20XP `UNIQUE(user_id,code)` 幂等；日累计≤30。
- 负向：`xp_granted` 不随任务外当日 chat XP 变化；坏 turn → 41009。

---

## 5. 运行基线与环境

- Python 一律 `D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe`；三副本本轮不碰。
- **最终基线（ENG 已落盘，2026-12-08）**：五份 VN 测试 **89 例全绿**；本轮三文件 **51 例全绿**，
  连续两次运行无 flaky。
- 全量 discover 另有 15 个既有 error 集中在 `test_speaking` / `test_baseline_audio`
  （与本轮无关；两模块单独跑均 OK，属测试顺序隔离问题，另案）。
