# Étrangère · P4 契约定稿（VN_P4_CONTRACT）

> 任务：TASK-0113（P4 编码预制作）｜作者：engineering-lead（程基岩）｜日期：2026-12-08
> 上游冻结：`VN_CONCEPT_GDD.md` R1.5①/R1.6/R1.6b、`VN_DESIGN_DECISIONS.md` §9、
> `VN_ARCH_REVIEW.md` ADR-001/002/003/004、`VN_HANDOFF.md`。
> 本文是 QA 与编码侧的**唯一接口真相**：speech_act_match 双端签名、`vn_step_atomic` 入出参、
> 错误码、幂等、XP 口径、控制清单。任何改动须经主理人回传用户拍板后升版本。

---

## 0. 文件与所有权

| 产物 | 路径 | 角色 |
|---|---|---|
| 规则层（权威） | `backend/speech_act.py` | 后端唯一判定实现 |
| 引擎核心（Python 孪生） | `backend/vn_engine.py` | 确定性抽签/状态/effects |
| 判定+引擎（JS 孪生） | `frontend/js/vn_engine.js` | **仅渲染预测/互测**，前端不持判定权 |
| 内容模板池 | `data/input/vn_events.json` | 12 事件（11 样例 + ⑤b 特例） |
| 关系规则与边界策略 | `data/input/vn_affinity.json` | 7 角色 + consent 双闸 + 15 同意池 |
| golden / 互测脚本 | `tests/shared/vn_golden.json`、`scripts/vn_dual_check.py`、`backend/tests/test_vn_*.py`、`frontend/tests/vn_*.test.mjs` | **QA 所有权**，本文不写 |

三副本（`deploy_workbuddy` / `deploy_workbuddy_cloud`）本轮不碰。

---

## 1. `speech_act_match` 契约（ADR-001 权威规则层）

### 1.1 签名

```
Python: speech_act_match(user_text, pattern, recast=None, *, slots=None, turn_count=0) -> dict
JS:     speechActMatch(userText, pattern, recast, {slots, turnCount})
```

JS 侧为**零构建 ESM `export`**，浏览器 `<script type="module">` 直接加载，不引入打包器。

### 1.2 返回字典（10 键，缺一即契约不符）

| 键 | 类型 | 语义 |
|---|---|---|
| `passed` | bool | 言语行为是否达成（recast/LLM 不得改写） |
| `on_fail` | str | 仅 `remediation` / `defer_flag_no_penalty` 两值；**无 skip/pay 分支** |
| `hit_groups` | list | 命中的 group id（顺序按 groups 定义） |
| `misses` | list | 未命中的 group id；槽位缺失时＝全部 group id |
| `forbidden_hits` | list | 命中的 forbidden 短语/正则（证据） |
| `branch_hits` | list[str] | 排序去重的 flag 名（审计视图，保留） |
| `flags_set` | list[str] | **第 10 键**：规则层按 `branch_on_match` 配置顺序直接产出的 flag 名；QA 四元组直接取 `r['flags_set']`，不做兜底抽取。无 branch / forbidden 命中 / 槽位失败 / consent 场景均为 `[]` |
| `normalized_text` | str | 归一化后的文本（双端字节级一致） |
| `slot_injected` | bool | 槽位是否全部注入；未注入即 fail-closed |
| `reason` | str | `ok` / `slot_missing` / `forbidden` / `misses` / `min_hits` |

### 1.3 归一化 `nfkc_lower_ascii_fold_strip_punct`

`NFKC → 小写 → NFD 去 combining marks（é/è/ç 折叠） → 去标点 → 空白折叠`。
JS 用 NFD 去 combining marks 对齐 Python，须**字节级一致**。

撇号特例（冻结 phrases 既有写法，两端口径一致）：
- `c' → 空格`：`C'est sérieux.` → `c est serieux`
- 其余撇号 `→ 直接黏合`：`j'ai`→`jai`、`d'accord`→`daccord`、`qu'en`→`quen`
- 其余 Unicode P/S 类标点 → 单个空格

**双形态短语匹配（缺口 3 根因修复）**：冻结短语混用黏合/空格撇号写法
（`jai/daccord/sil/quen` vs `je n en veux pas/c est serieux`）。短语匹配层在
strict 之外另算 folded（删除全部空格的连续串），文本侧与短语侧各生成两份，
**命中任一即算**；`normalized_text` 输出保持 strict 不变。于是 `Je n'en veux pas`
→ `je nen veux pas` 与冻结 forbidden `je n en veux pas` 的 folded 同为
`jenenveuxpas`，撇号无法再绕过一票否决；空格写法依旧命中。regex 与槽位检查口径不变。

### 1.4 判定流程（fail-closed，顺序不可换）

1. **槽位检查**：pattern 中任一 `{{key}}` 在 `slots` 无非空字符串值，或归一化文本仍含 `{{`/`}}` → `passed=false`、`slot_injected=false`、`reason=slot_missing`，立即返回。
2. **group any_of**：phrases（归一化后子串）或 regex（作用于归一化文本）任一命中即该组通过。
3. **通过条件**：`mode=all_groups` 须全组命中，且 `len(hit_groups) >= min_hits`；未知 mode → fail-closed。
4. **forbidden 一票否决，优先于 branch_on_match**：同句同时命中 forbidden 与 branch → **不置** `missing_doc`、不进补件支线、`reason=forbidden`。
5. **branch_on_match**：仅 forbidden 未命中时置位 `branch_hits` 与 `flags_set`（后者按配置顺序）；**不扣分、不判失败**；补齐材料后复用本模板重判。
6. **forbidden 命中** → `reason=forbidden`；扣分**不在本函数**（由上层 `boundary_on_violation` 处理）。
7. **`on_fail`** 仅 `remediation` / `defer_flag_no_penalty`；schema 层不提供 skip/pay 枚举。
8. **`consent_request`** 是审计标签，不新增判定函数，走同一 `speech_act_match`。
9. **`recast` / `error_tag` / `is_correction` / `turn_count`** 只作证据，**不参与通过/否决**。

### 1.5 双端互测四元组

QA 比较 `(passed, on_fail, hit_groups, flags_set)`，四元组直接取 `r['flags_set']`
（规则层第 10 键），**不做 `set(branch_hits)` 兜底抽取**。
任何一端多置/漏置 flag、命中组顺序不同、归一化差异，均判互测失败。

---

## 2. `vn_step_atomic` 契约（服务端唯一写入口，SECURITY DEFINER RPC）

### 2.1 入参（9 项；客户端永不提交 affinity / XP / 成就 / flag 数值）

| 字段 | 类型 | 必填 | 语义 |
|---|---|---|---|
| `run_id` | uuid | ✓ | 运行实例 |
| `choice_id` | str | ✓ | 当前 scene 合法抉择；非法/跳步 → 41001 |
| `dialogue_turn_ids` | str[] | ✓ | 本步用于语言证据的对话轮；逐轮过 `speech_act_match` |
| `user_text_evidence` | object | ✓ | `{text, channel, pattern_id, agree_text_id?}`；`channel∈{speech,text}`；同意句只收 `agree_text_id` 池内引用 |
| `idempotency_key` | str | ✓ | 与 `run_id` 组成唯一键；重复请求重放首次响应 |
| `client_version` | str | ✓ | 客户端版本 |
| `content_version` | str | ✓ | 事件定义版本，须与存档一致 |
| `affinity_config_version` | str | ✓ | 关系配置版本，须与存档一致 |
| `step_no` | int | ✓ | 单调步号；跳步 → 41001 |

### 2.2 出参

| 字段 | 类型 | 语义 |
|---|---|---|
| `code` | int | 0 成功；非 0 见 §2.3 |
| `step_no` | int | 落库后的步号 |
| `replayed` | bool | 是否幂等重放 |
| `state_json` | object | `{level, affinity, tick, prng_state, flags}`（权威重算结果） |
| `flags_set` | str[] | 只读，本步置位 flag（单调只增） |
| `branch_ref` | str\|null | 命中支路引用（如 `supplement_doc`） |
| `level_changes` | object | L 级变化明细 |
| `affinity_changes` | object | 好感变化明细 |
| `xp_granted` | int | 只读结算值，见 §2.5 |
| `achievements` | str[] | 本步成就 code |
| `evidence` | object | speech_act / consent / branch / 版本证据链 |

### 2.3 错误码

| 码 | 语义 |
|---|---|
| 41001 | 非法 `choice_id` / 跳步 |
| 41002 | `content_version` 或 `affinity_config_version` 与存档不符 |
| 41003 | 语言证据缺失（`user_text_evidence` 缺 text/channel/pattern_id） |
| 41004 | `speech_act_match` 未过（passed=false） |
| 41005 | forbidden 命中（交上层 `boundary_on_violation`，不在规则层扣分） |
| 41006 | consent 双闸未过 / 同意句不在 `npc_agreement_pool` 池内 |
| 41007 | 保留不分配（L 级未到、privacy_scope 阻断、相位门未满足） |
| 41008 | 越权（`owner_id != auth.uid()`、跨 owner 读、客户端 UPDATE affinity） |
| 41009 | `dialogue_turn_id` 已消费 / 不属本 run（防重放） |

### 2.4 幂等与版本

- 唯一键 `UNIQUE(run_id, idempotency_key)`；重复请求返回首次响应快照，`replay == {**first, replayed: true}`，**不重复结算**。
- 双版本 `content_version + affinity_config_version` 同时入存档 `state_json` 与 `vn_trace`；任一不符 → 41002。
- `missing_doc` flag 进 schema 后须升 `affinity_config_version`，否则补件支线被判版本不符拒绝、flag 成死代码。
- `step_no` 单调；`dialogue_turn_ids` 消费后记入已用集合，重复消费 → 41009。

### 2.5 XP 口径（只读、封顶归因）

```
xp_granted = min(本步通过 speech_act_match 的 dialogue_turn_ids 数 × 3, 12)
```

- **只读**：不写 `xp_events`；仅作为出参展示与上层归因。
- 第 5 轮及以后照常判定与发证据，只受 12 上限封顶，不因超轮数判失败（防"刷轮数"与"惩罚多说"两种偏差）。
- 成就 code `pain_chaud`（GDD §4 + §5.1 双处冻结）；其余 code 为 P4 占位 ASCII，待设计侧签字。

### 2.6 结算顺序（不可换）

1. 鉴权 `owner_id == auth.uid()` → 41008。
2. 幂等查重 → 命中直接重放。
3. 双版本校验 → 41002。
4. `choice_id` 合法性 + `step_no` 单调 → 41001。
5. `dialogue_turn_ids` 归属/未消费校验 → 41009。
6. 逐轮 `speech_act_match` → 失败 41004；forbidden 命中 41005 并交 `boundary_on_violation`（`affinity_delta:-3, lock_days:7`）。
7. consent 双闸（若本步为 L2→L3 / L3→L4）+ `agree_text_id` 池内校验 → 41006；相位门/privacy_scope 阻断 → 41007。
8. 服务端权威重算 level / affinity / flags（单调只增）→ 写 `state_json` + 追加 `vn_trace`。
9. 计算 `xp_granted`（只读）与 `achievements`，组装 evidence 出参。

---

## 3. 配置契约要点

### 3.1 `vn_events.json`
- `family` 白名单固定 8 族：`errands/cafe/wayfinding/health/study/night_help/admin/sport`；不加族。
- 12 事件 id 固定：`boulangerie_pain / premier_cafe / ou_est_metro / doctor_headache / bibliotheque / ines_tu_shift / nuit_deadline / marche_aux_puces / titre_de_sejour / premier_kilometre / mot_sur_papier / elle_ne_regarde_pas`。
- 结局用共享模板 `ending_template` + `character_text` map（7 人），不写 7 套分支。
- 槽位 `{{due_word}}/{{item}}` 标 `slot_injected: true`，由事件实例填充后再匹配。
- `conditions.affinity` 为 non-authoritative 的 `affinity_point_band`；判定代码**零引用**，权威门槛走 `level_min` / `cefr_min`。

### 3.2 `vn_affinity.json`
- 7 角色 id 固定 `chloe/anais/ines/yuna/lea/manon/margot`；Sam 独立挚友区无恋爱字段。
- `advance_mult_inner != null ⟺ phase_gate != null`；`advance_mult_outer` 仅为文档别名、非 JSON 键。
- `thresholds {L1:2,L2:5,L3:9,L4:14}` 与 `cefr_gate {L1:A1,L2:A2,L3:B1,L4:B1}` 标**可配置·待审批**，不写死为冻结值。
- flag 白名单 5 项：`bought_bread / missing_doc / margot_sincere / yuna_sincere / ines_tu_shift`，均落库、单调只增。
- `ines_tu_shift` 置位幂等：NPC 突发改口置位一次、玩家确认语不置位。
- consent 双闸 `required_patterns` 为**对象数组**；`boundary_on_violation {affinity_delta:-3, lock_days:7}` 全角色统一。
- `npc_agreement_pool` 15 条：L2→L3 8 条（oral_01–04 / ines_01–02 用 vous / manon_01–02 text）；L3→L4 7 条（oral_01–03 / ines_01 / manon_01–02 / margot_01）。
- `agree_text_id` 命名 `consent_<gate>_<variant>_<nn>`（gate∈l2l3/l3l4，variant∈oral/ines/manon/margot）。

---

## 4. 控制清单（一页规则，程序员立即可执行）

- [ ] 任何剧情推进 / 好感 / 成就写入前，服务端 `speech_act_match.passed` 必须为真；无通过结果不得写 `vn_step_atomic`。
- [ ] 客户端只提交证据 9 项；affinity / XP / 成就 / flag 数值一律忽略，服务端重算。
- [ ] `choice_id` 不在当前 scene 合法集合、跳步、版本不符 → 直接拒绝，不 fallback。
- [ ] `dialogue_turn_ids` 消费后不可复用；幂等键重复 → 重放快照，不二次结算。
- [ ] L2→L3 / L3→L4 必须校验玩家意愿+征询 + 池内 `agree_text_id`；越界执行 -3/lock7；一次调用最多升一级（禁 L2→L4）。
- [ ] consent channel 仅 `speech` / `text`；Inès 私密条件走 `consent_gate.privacy_scope: private`，服务端按 `choice_id→scene` 权威求值，忽略客户端场景字段。
- [ ] Margot 真诚条件复用 `phase_gate/margot_sincere`；不新增 `sincerity_gate`。
- [ ] 7 角色键必须 `chloe/anais/ines/yuna/lea/manon/margot`；写入前逐一对照 GDD §9.2 锚点，违者视为红线 2 破防。
- [ ] `forbidden` 一票否决优先于 `branch_on_match`；同句双命中不置 `missing_doc`。
- [ ] `on_fail` 只有 `remediation` / `defer_flag_no_penalty`；schema 不提供 skip/pay。
- [ ] `xp_granted = min(通过轮数×3, 12)` 只读；不写 `xp_events`；第 5 轮照发只封顶。
- [ ] 归一化双端字节级一致，互测四元组 `(passed, on_fail, hit_groups, flags_set)` 全绿方可进 P5。
- [ ] Inès 禁摘巾：hijab 不作奖励/可解锁物件/亲密演出；交叉身份敏感性人工复核通过前不得上线。
- [ ] 双版本入存档 + trace；语料/配置更新必须升版本，漏升即全线拒绝，纳入发布检查单。

---

## 5. 偏离注记 / 知识缺口 / 待审批

1. **`c'` 撇号特例 + 双形态匹配（缺口 3 根因修复）**：冻结 phrases 中同时存在 `daccord/jai/sil/quen`（黏合）与 `c est/quen penses tu`（空格）。P4 归一化定 `c' → 空格`、其余撇号黏合，并在短语匹配层加 folded（去空格）等价，使同一句法语的两种写法互认、堵住 forbidden 撇号假阴性红线。两端字节级一致，不改冻结短语与 forbidden 表。须 QA golden 覆盖正反例与假阳性。
2. **① 追加 `{{item}}`**：在 GDD R1.6 ①冻结 phrases 上追加 `{{item}}` 占位（取值仍来自 `slots.item` 白名单），使槽位注入语义可测；为超集，不新增判定分支。
3. **consent vous 矛盾（主理人裁定：不改冻结 pattern）**：GDD R1.6b B.2 golden 边界项 `Ça vous va ? → pass_L2` 与 consent_L2_L3 g_request 冻结仅 tu 形短语冲突，属设计层开放项（contract_gap）。本轮 fail-closed 逐字实现冻结 g_request/g_intent，不补 vous 形式；QA 将该例标 contract_gap 不进门控，另加可判定的 vous 例。
4. **`thresholds` / `cefr_gate`** 为基准值、标「可配置·待审批」，非冻结值；上线前须用户确认。
5. **成就 code**：仅 `pain_chaud` 双处冻结；其余 ASCII code 为 P4 占位，待设计侧签字。
6. **知识缺口**：云 LLM 真实单价/延迟待查账单（不臆造）；Inès 交叉身份敏感性待人工复核（上线门槛）。
7. **P5 出口**：`vn_step_atomic` 服务端实现 + golden 全绿 + 双模式同构 + 云账单/敏感性排期确认。本轮 P4 只定契约与规则层，不写 RPC 实现、不改三副本。
