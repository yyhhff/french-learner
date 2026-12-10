# VN golden fixtures 语义约定（TASK-0113 · quality-lead）

> 配套唯一真源：`tests/shared/vn_golden.json`（14 对象 / 58 例）。本文只定义判定口径与契约缺口，**不复制 pattern**。
> pattern 全部逐字取自冻结 `docs/VN_CONCEPT_GDD.md` R1.5 / R1.6 / R1.6b；本目录不持有规则层实现代码。

---

## 1. 计数口径（N=14）

| 来源 | 对象 id | 数量 |
|---|---|---|
| 11 样例 | g01 g02 g03 g04 g05 g06 g07 g08 g09 g10 g11 | 11 |
| ⑤b 条件特例 | g05b | 1 |
| consent 双闸（逐闸展开，非"闸数=2"） | g12=consent_L2_L3 / g13=consent_L3_L4 | 2 |
| **合计** | | **14** |

`g12` / `g13` 各持一个完整 pattern 对象，`required_patterns` 数组元素逐个列名；不把双闸压成一个对象，也不复用上游 gate id。

---

## 2. 四元组期望值语义

双端互测与两套单测共同比较 `(passed, on_fail, hit_groups, flags_set)`：

| 字段 | 口径 |
|---|---|
| `passed` | `all_groups` 全组命中 **且** `len(hit_groups) >= min_hits` **且** `forbidden_hits` 为空 **且** 无未注入槽位。branch_on_match **不**使 `passed=true`——它只置 flag、走补件支线，是否扣分由上游 `vn_step_atomic` 依 `branch_ref` 决定。 |
| `on_fail` | 恒等于 pattern 声明的 `on_fail`（**通过时也不为 null**），取值仅 `remediation` / `defer_flag_no_penalty`；与 `passed` 正交。forbidden 命中不改 `on_fail` 枚举，越界扣分由 `boundary_on_violation` 在上游执行。此项经 ENG 双端实跑校准：冻结契约的"on_fail 仅两值"排除了 null。 |
| `hit_groups` | 按 `pattern.groups` 声明顺序返回已命中的 group id 列表。双端顺序不一致即 FAIL（不用排序掩盖实现分歧）。 |
| `flags_set` | 见 §3；`⑧` branch 例为 `["missing_doc"]`，其余为 `[]`。 |

`extra_expect` 里的 `normalized_text` / `forbidden_hits` / `slot_injected` / `branch_hits_contains_flag` 由 Python 单测断言，不进双端四元组门控。

**fail-closed 细则**：`{{due_word}}` / `{{item}}` 等占位符未注入 → `slot_injected=false` 且 `passed=false`，即便其他 group 命中。槽位注入后再做归一化与匹配。

---

## 3. `flags_set` 来源（已裁定关闭）

`VN_P4_CONTRACT.md` §4 定稿：`flags_set` 是规则层**第 10 个返回键**，按 `branch_on_match`
配置顺序直接产出；QA 四元组直接取 `r["flags_set"]`，**不做 branch_hits 兜底抽取**。
两端均已落键（Python `speech_act.py` / JS `vn_engine.js`）。缺键即契约违约，
`vn_dual_check.py` 与两套单测一律按 FAIL 处理，不静默降级。
forbidden 命中时不置 flag 的规则由规则层保证，不在 QA 侧二次修正。

---

## 4. consent「边 vous 合法」短语缺口（契约缺口 2，待主理人裁定）

GDD R1.6b B.2 的 boundary 明文：`Je voudrais vous voir plus souvent. Ça vous va ?` → `pass_L2`，理由是"L2 用 vous 合法；register 不进 consent gate"。但冻结 `consent_L2_L3.g_request` 的 phrases 只有 tu 形（`ca te va` / `tu veux bien` / …），regex 也只有 `\bca te (va|dirait|convient)\b` 等 tu 形——无 `ca vous va`。按逐字 pattern 实现，该例必然 fail。

处置（不臆造 pattern、不改 ENG 文件）：

- `g12_gap_01` 收录 GDD 原句，标 `contract_gap: true` + `dual: false`，只作审计记录与文档断言，**不进四元组门控**，避免把 GDD 自身不一致误判为 ENG 实现缺陷。
- `g12_boundary_01` 用 `Je voudrais vous voir plus souvent. Ça te va ?`：intent 侧用 vous 证明"register 不否决"，request 侧用冻结短语，作为真正可自动判定的 boundary case（expect passed=true）。
- **主理人已裁定（VN_P4_CONTRACT.md §5.3）：不改冻结 pattern**，逐字实现 g_request/g_intent，
  不补 vous 形式。故 `g12_gap_01` 维持 `dual=false` 作 contract_gap 审计记录；
  `g12_boundary_01` 为门控内的 vous 合法性断言。本项关闭，非 ENG 缺陷。

---

## 4b. forbidden 短语「空格 vs 撇号黏合」（契约缺口 3 · 已修复并纳入门控）

历史缺陷：主理人重点向量 `Je n'en veux pas` 原应被 forbidden 一票否决，但
`nfkc_lower_ascii_fold_strip_punct` 撇号特例（`c'`→空格、其余撇号→黏合）使 `n'en`→`nen`，
而 GDD ① 冻结短语写作 `je n en veux pas`（带空格），逐字子串匹配**永不命中**。

**修复（ENG，主理人已独立核验）**：短语匹配层 `_phrases_hit` 增加 strict/folded 双形态任一命中，
`_fold` 去空格等价（`je nen veux pas` ≡ `je n en veux pas`）；JS `fold()` 对齐，冻结短语未改、
双端字节级一致。QA 门控口径：

- `g01_gap_01` 由 `contract_gap:true` / `dual:false` **升级为正式门控用例**：主理人原句
  `Je n'en veux pas` → `passed=false`、`forbidden_hits=["je n en veux pas"]`（匹配短语）、
  `normalized_text="je nen veux pas"` 保留作归一证据。门控例数 57→58。
- `g01_forbidden_01/02` 冻结短语空格写法继续断言 forbidden 命中和 veto；两种写法双端都命中。
- 假阳性守卫：`g11` 真实 pattern 下 `Je ne rigole pas, c'est sérieux.` → `passed=true` /
  `forbidden_hits=[]`（fold 不误伤含 `c'est` 的正例）；`Haha...` 仍正确否决。
- 纳入 `TestForbiddenFalsePositives` 与 JS 同名用例常态回归，fold 若回退即红。

---

## 5. 场景 / owner fixtures（服务端外部闸门，不进 speech_act_match）

这几项属于 `vn_step_atomic` 权威求值，规则层纯函数不识场景/渠道，`speech_act_match` 的四元组仍按 pattern 本意返回；上游闸门另由 `test_vn_config_contract.py` 断言配置存在与方向正确：

| case | 外部条件 | 期望外部行为 | 配置锚点 |
|---|---|---|---|
| `g05b_boundary_01` | `ines_tu_shift` 未置 | 不挂载 ⑤b；玩家仍用 vous，由上游 ⑤ 判过（非失败） | ⑤b 仅条件挂载，无授权仪式闸门 |
| `g06_turn_01` | `turn_count=1` < min 2 | `dialogue_turns` 外部拒写，pattern 层照过 | 服务端计数，不信前端 |
| `g08_branch_01` | branch_on_match 命中 | 置 `missing_doc`、route=`supplement_doc`、不扣分不锁线；须升 `affinity_config_version` | `branch_on_match` 在 `on_fail` 之外 |
| `g12_forbidden_01` / `g13_forbidden_01` | forbidden 命中 | `affinity_delta=-3`、`lock_days=7`、L 级下降 | `boundary_on_violation` |
| `g12_pool_01/02`、`g13_pool_01` | agree_text_id | 只收 `npc_agreement_pool` 池内引用；池外自由文本 FAIL；缺失/超时走 reply_pool 同级兜底 | 15 条审核池，服务端只收 id |
| `g13_privacy_01` | Inès + `privacy_scope: private` + public scene | 服务端依 `choice_id→scene` 权威求值，公共场合即使句子正确也阻断；客户端场景字段一律忽略 | consent_gate.privacy_scope |
| `g13_boundary_01` | Margot + `margot_sincere` | 一旗双用（phase_gate + 真诚条件），单次 run 内单调只增不减；不新增 sincerity_gate | phase_gate `{kind: flag_set, at: L2toL3, flag: margot_sincere}` |

---

## 6b. ASCII gate 作用域（契约缺口 4，待主理人裁定）

冻结契约给出 `^[a-z0-9_]+$`，但 GDD R1.6b 冻结的 consent 闸 id 是
`consent_L2_L3` / `consent_L3_L4`（含大写 L）。ENG 逐字沿用，不是 P4 新写标识。

处置：`test_ascii_gate_all_identifiers` 只约束 P4 新写的运行时标识
（角色 7 / friend 1 / functional_npc 7 / event 12 / flag_whitelist 5 / 槽位白名单 15 /
phase_gate.flag / 拍板 code）；冻结闸 id 由 `test_frozen_consent_gate_ids` 单独固化。
若主理人裁定 gate id 也必须小写，须先改冻结 GDD id 并同步 ENG 配置，本测试随之更新。

---

## 6. 拍板值与环境

- 成就 code：`pain_chaud`（ASCII）；剧情 flag：`bought_bread`（ASCII）。二者均须过 `^[a-z0-9_]+$`。
- 所有 Python 一律 `D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe`；Node 用系统 `node`（v22.23.4 已核）。
- 测试风格：`backend/tests/` 用 unittest；`frontend/tests/` 用 node:test + ESM 零构建。
- 三副本（`deploy_workbuddy*`）本轮不碰；双端实现文件由 ENG 拥有，本目录只读调用。
