# Étrangère VN P7 · 语义判定正式接入契约（TASK-0125）

> 状态：方案经用户三轮确认（2026-12-09）。B 服务端权威判定因云服务 LLM Forbidden Patterns（server proxy / 手拼 `/.cloud/llm/*`）不可合规实现，改为**合规变体**：前端 SDK 合规调 LLM → 判定随 RPC 入参提交 → 服务端格式校验 + 灰度 + 微调。
> 本文是 P7 接入的**唯一真相源**：判定来源、入参 schema、服务端校验、微调口径、灰度三态、作弊边界。前端与 SQL 均按此实现，任一变更须先改本文件。
> 关联：`VN_SEMANTIC_JUDGE_PLAN.md`（P6 schema/prompt 契约）、`VN_P4_CONTRACT.md`（SQL 判定层 LOCKED）、`VN_SQL_RULES_MIGRATION.md`（云 SQL 落地）。

---

## 1. 红线（不可破）

1. **结算权在服务端**：`vn_step_atomic` 仍是唯一写入口；`semantic_verdict` 只作好感微调与硬边界拒绝的**输入证据**，不写 `affinity` 数值本身（客户端提交的 affinity 一律忽略，继续保持）。
2. **`speech_act_match` 主体 LOCKED**：语言证据（`dialogue_turns` 权威文本 + 冻结 pattern）仍是通过/否决的唯一依据；语义判定**不能**让 `passed=false` 的步骤通过（不得绕过 41004）。
3. **L 级门槛不受语义影响**：升级仍靠真实 affinity 分值 + CEFR + consent 双闸；语义只调 affinity 分值本身，幅度封顶 ±1（不采用 ±2，进一步压低伪造收益）。
4. **redline 拒绝**：`semantic_verdict.redline_flag=true` 时，该步返回新错误码 **41010**（语义硬边界），零 trace、零 run 更新——即使 `speech_act` 通过也拒绝。
5. **判定来源在前端、服务端不验真**：这是合规架构的固有边界。伪造收益 ≤ 1 affinity/步，且法语证据仍必过、不改等级门槛。用户在 TASK-0125 知情接受。

---

## 2. `semantic_verdict` 入参 schema

前端提交的 5 键对象（与 P6 输出 schema 完全一致）：

```json
{
  "intent": "profanity",
  "subject_feel": "neutral",
  "confidence": 0.86,
  "redline_flag": false,
  "evidence_fr": "Merde, j'ai oublié mon cahier, désolée."
}
```

- `intent` ∈ 8 值闭集（见 P6 契约 §2.1）；`subject_feel` ∈ 4 值；`confidence` ∈ [0,1]；`redline_flag` 布尔；`evidence_fr` 字符串。
- **可为 null**：LLM 调用失败/超时/低置信/解析失败 → 前端提交 `null`，服务端跳过语义处理，纯 SQL 结算。
- **不得提交额外键**：服务端校验键集合恰好 5 个，多余键 → 视为无效判定（置 null 效果，不拒绝整步）。

---

## 3. 前端契约（`views/vn.js` + `api.js`）

### 3.1 判定时机与输入
- 在 `vnStep()` 构造 body 前，若 `v.lastUserText` 非空且灰度开关允许，调用 SDK `llmText()`。
- `system` = P6 契约 §3.1 的 SYSTEM_PROMPT（从 `vn_semantic_shadow.py` 导出常量，避免两处维护）；`prompt` 用 `build_user_prompt` 同形：`<user_text>{text}</user_text><character>{character}</character><event>{event_id}</event>`。
- `character` = 当前 event 的冻结 character（`evDef.character`，由 `event_id` 映射，见 `vn_frozen_slots`）；`event_id` = `v.scene.event_id`。
- `temperature=0`；超时上限 `VN_SEMANTIC_TIMEOUT_MS=3500`（毫秒，超时即放弃，不阻塞剧情）。

### 3.2 解析与降级
- 解析 `llmText()` 返回文本为 JSON；校验恰好 5 键、枚举、confidence 范围、`redline_flag` 与 intent 一致（cyberattack/service_stability 才 true）、`evidence_fr` 为 `v.lastUserText` 归一化子串。
- `confidence < 0.55` 或任一校验失败 → `semantic_verdict = null`。
- 任何异常（网络/超时/SDK 错误）→ `semantic_verdict = null`，**不得阻断 step**。

### 3.3 入参接线
- `views/vn.js` 的 `STEP_FIELDS` 增 `semantic_verdict`；构造 body 时放入。
- `api.js` 的 `VN_STEP_FIELDS` 增 `semantic_verdict`；`vnStepBody` 透传；`rpcCall('vn_step_atomic', {...})` 增 `p_semantic_verdict: clean.semantic_verdict || null`。

---

## 4. 服务端 SQL 契约（`vn_step_atomic` + `vn_settlement`）

### 4.1 签名变更
`vn_step_atomic` 在现有 11 参后增 `p_semantic_verdict jsonb DEFAULT NULL`（保持旧调用兼容；新调用传第 12 参）。DCL 授权需同步更新函数签名。

### 4.2 校验顺序（在既有结算顺序之后、写库之前插入）
1. 既有 ①–⑦ 不变（鉴权/幂等/版本/choice/step/turn/speech_act/consent）。
2. **语义校验**：若 `p_semantic_verdict IS NOT NULL`：
   - 键集合恰好 5 个 → 否则整对象置 NULL（不拒绝步骤）
   - `intent` ∈ 8 值、`subject_feel` ∈ 4 值、`confidence` ∈ [0,1] 且 ≥0.55 → 否则置 NULL
   - `redline_flag = (intent IN ('cyberattack','service_stability'))` → 不一致置 NULL
   - `evidence_fr` 归一化后是权威 `v_fr`（本步 dialogue_turns 文本）子串 → 否则置 NULL（**不信客户端 text**）
3. **redline 拒绝**：校验后 `redline_flag=true` → 返回 41010，零 trace 零更新。
4. **灰度三态**（配置常量，默认 `shadow`）：
   - `off`：完全忽略语义判定，等同旧行为
   - `shadow`：语义判定写入 `vn_trace` 的 `semantic_verdict` 字段（观测），**不调 affinity**
   - `enforce`：按 §4.3 调 affinity
5. 既有 ⑧–⑨ 结算照常；`semantic_mode` 与判定摘要写入 trace 证据链。

### 4.3 微调口径（仅 enforce 态）
- `subject_feel ∈ {negative, alarmed}` → 本步 affinity 结果 **-1**（针对当前 event 冻结 character）
- `subject_feel = positive` → **+1**
- `subject_feel = neutral` → 0
- 封顶：单步语义微调绝对值 ≤ 1；且微调后 affinity 仍受 `vn_affinity.json` 阈值与单调规则约束（不越级、不绕过 consent）。
- 本步无冻结 character（功能 NPC 事件）→ 语义微调跳过（0），但 redline 仍生效。

---

## 5. 错误码新增

| 码 | 语义 |
|---|---|
| 41010 | semantic_verdict.redline_flag=true，语义硬边界拒绝（零 trace、零 run 更新） |

---

## 6. 灰度与安全

- 默认 `shadow`：语义判定只观测不结算，线上行为与 P5 完全一致。
- `enforce` 切换须用户真机验收后显式拍板；本期不切。
- 上云 DDL 实际执行须用户确认云服务账号/授权；本期只产出 SQL 脚本 + 本地 golden 对拍，不擅自执行。
- SW 升版 + 所有 `?v=N` 同步；三副本（`data/input`、`deploy_workbuddy`、`deploy_workbuddy_cloud`）逐字节同源。

---

## 7. 验收标准

- golden 58/58 零回退（`vn_dual_check.py`）；`speech_act.py` 哈希 LOCKED（d43350ff…）；`vn_events.json` 哈希 LOCKED（a8237427…）。
- 前端单测：判定成功/超时/低置信/非法 JSON/redline 五路径；失败一律 null 不阻断。
- SQL golden：新增 `semantic_verdict` 用例（redline 拒绝 41010、三态行为、±1 微调、evidence 非子串置 null），原 58 例零回退。
- 影子对拍（P6）：49 条 A=100%、B=100% 不回退（已达成，见报告 `vn_semantic_shadow_v2_report.json`）。
- 真机：shadow 模式 start/step/state 闭环 + 幂等不回退；语义观测落 trace；切 enforce 前用户签收。
- 线上零影响前提：默认 shadow、未切 enforce、SW 升版后核验。

---

## 8. 变更记录

- 2026-12-09 创建：B 方案 relay 代调撞云服务 LLM Forbidden Patterns，改合规变体（前端 SDK 判定 + 服务端校验微调）；定稿 5 键入参 schema、校验顺序、±1 微调、灰度三态、41010、作弊边界。
