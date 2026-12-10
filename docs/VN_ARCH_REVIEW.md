# Étrangère · P3 架构评审报告（VN_ARCH_REVIEW）

> **任务**：TASK-0111（P3 架构评审门，lean 档）｜**日期**：2026-12-08
> **汇编**：主理人游承峰｜**专业产出自**：程基岩（engineering-lead，主评审）、林绘澄（art-director，可访问性）、阮和鸣（audio-director，音频）、严守真（quality-lead，测试策略）
> **状态**：质量门判定 **CONCERNS**——方向正确、红线有结构性支撑设计，但有 2 项高优先级设计层前置缺陷必须先裁定；**不阻塞进入 P4 预制作，但阻塞 P5 编码与上线**。

---

## 0. 质量门判定汇总（主理人）

| 项 | 结论 |
|---|---|
| 质量门判定 | **CONCERNS**（主评审与测试负责人独立判定一致；无 FAIL 项） |
| 是否阻塞 P4 预制作 | **不阻塞**。CONCERNS 项以"前置缺陷 + P5 出口条件"形式带入 P4 |
| 是否阻塞 P5 编码 | **阻塞**。三条出口条件未满足不得铺开 20+ 人日全量制作（见 §5） |
| 是否阻塞上线 | **阻塞**。Inès 交叉身份人工复核为上线门槛 |
| 设计层缺陷 | **4 项**（2 高 / 1 中 / 1 低）**已于 TASK-0112 全部裁定并修复**，见 §6 各项修复结论与 `VN_DESIGN_DECISIONS.md` §9 |
| 最高优先阻塞项 | **B0 已关闭**：id 错配已修、HANDOFF 同步；`vn_affinity.json` 写入权已解除，A 须按 DECISIONS §9.2 锚点填值、禁照抄旧块。P4 仍有 2 项开放项（`yuna_sincere` 白名单、`[2,5]` 区间语义），见 §7 |

**主理人一致性检查已完成**：核对了严守真与程基岩各自独立报告的 id 错配（属实，见 §6.1），并纠正了主理人派单时的两处事实偏差（Sudan 设定不存在、ASR 默认模型为 small 非 tiny），成员产出已按冻结源文档/代码事实为准，未沿用错值。四份源文档均为只读，本门未回写任何一处。

---

## 1. 架构评审报告（程基岩）

### 1.1 总体判定

**CONCERNS**：方向正确，红线有结构性支撑设计，但存在未收口的具体缺口；无 FAIL 项。

| 评审对象 | 判定 | 依据 |
|---|---|---|
| §1 载体论证 | PASS | 叠加现有 Web 六维论证充分，双模式同构代价已明示，与用户拍板一致 |
| §2 事件引擎 | CONCERNS | 声明式 DSL 禁 eval、种子 PRNG 双胞胎 + golden、终局毕业均正确；但 `step()` 伪代码未把"语言证据"设为推进必填前置，`draw(prng,n)` 的 n 是死参数，`hazard()` 沿用危险命名（语义已是毕业） |
| §3 挂接点 | PASS | 成就/XP/语料/词卡/口语陪练挂接清晰；服务端校验 dialogue_turns 立场正确；须与 R1-C「affinity 入 state_json 不新增表」统一口径 |
| §4 第一人称交互 | PASS | 纯 Web 复用组件，明确禁 WebGL/3D/常驻监听，性能论证成立 |
| §5 工作量与风险 | CONCERNS | 陷阱/合规清单完整且诚实；但正文 5–8 人日基于 4 角色，与最终裁定「7 人全进 MVP + 细粒度边界，20+ 人日」存在时间差 |
| §6 假设清单 | PASS | 14 条齐备、优先级调整合理（#5 第 1、权威判定第 2、#1 第 3） |
| 附录 R1-A~G | CONCERNS | affinity 配置化 + 服务端防伪造 5 条扎实；但 R1-E 角色 ID 存在命名替换残留（见 §6.1），且 `vn_step_atomic` 契约自述为"下一步产出"，尚未定稿 |

### 1.2 具体阻塞项与处置

| # | 阻塞项 | 建议处置 | 阻塞 P4？ |
|---|---|---|---|
| **B0** | **GDD R1-E schema 块 id 错配（386/402/404 行）+ 390 行归属歧义与计数错误**：`romanceable` 含 `lucie` 缺 `lea`；`manon` 块实为 Léa 参数；`lucie` 块实为 Manon 参数 | 设计侧确认规范 7 id 为 `chloe/anais/ines/yuna/lea/manon/margot`（`lucie` 删除），按 §2 ADR-003 映射表改正 schema 块与 390 行注释/归属；A 会话产出 `vn_affinity.json` 时**禁止照抄该块**，按映射表填值 | **不阻塞 P4 启动**（B/C 素材、A 的规则层与契约定稿可并行）；**阻塞 `vn_affinity.json` 定稿写入与 schema 冻结**。若设计侧拒修或 A 照抄错误块 → 该子项即 FAIL，红线 2 破防 |
| B1 | `vn_step_atomic` 原子契约未定稿（入参/出参/错误码/版本校验/幂等键），R1-G 自述为下一步 | P4 第一件事产出契约，**把 `speech_act_match` 通过结果设为推进的必填前置证据**，choice_id 合法性 + 双版本校验 + 幂等键入契约 | 不阻塞"进入"，**必须 P5 前完成** |
| B2 | `speech_act_match` 规则层代码为零、无 golden（最高优先技术前置） | 按 ADR-001 实现，P4 并行完成 11 样例正/反/边界 golden | 不阻塞进入（可与内容/视觉并行），**阻塞 P5 烟雾测试** |
| B3 | 伪代码瑕疵：`draw` 死参数 n、`hazard` 命名残留 | golden 定向量前修正算法表述，`hazard→graduation_check` | 不阻塞（实现期修正） |
| B4 | 正文工作量与最终 7 人全进范围不一致 | 汇编时以 R1 附录 + 决策文档 §8 为准，正文标注"已被 R1 覆盖"，**不改冻结源文档** | 不阻塞（文档时效） |
| B5 | 云 LLM 真实单价/延迟为知识缺口（#1） | 查账单；**在拿到数字前按 reply_pool-first 设计**，LLM 作增强不作依赖 | 不阻塞进入；阻塞"LLM 依赖方案"最终定档 |
| B6 | Inès 交叉身份敏感性人工复核未做 | 技术侧先把禁摘巾/hijab 不作解锁物/公共亲密锁线做成 `vn_affinity.json` 硬配置；人工复核通过前不得上线 | 不阻塞进入；**上线门槛** |

**结论**：整体仍为 CONCERNS（不升 FAIL）——缺陷在冻结源文档的 schema 示例块，架构方案本身能承载正确映射，修复是确定性的字符串/键值改正，不涉及架构推翻。CONCERNS 项不阻塞进入 P4 预制作，但设四条 P5 前出口条件（见 §5）；B0 关闭早于 B1 的 JSON 落地。

### 1.3 三条红线当前架构是否支撑得住

- **红线 1（法语唯一钥匙）——方向支撑得住，落地待验证。** 11 样例 patterns 已冻结、服务端 dialogue_turns 校验立场正确、规则层方案明确。缺口：规则层未实现、vn_step_atomic 未把语言证据设为必填前置。**P5 前不收口则红线 1 无法成立。**
- **红线 2（PG-13 / L0–L4 同意机制）——部分支撑，有实质缺口（已加强）。** 除 `consent_request` patterns 全库缺失外（见 §6.2），**参数载体本身存在 B0 错配，修好前红线 2 无可用配置**。分级配置化 + 越界掉好感/锁线方向已入 `vn_affinity.json` 设计，但 NPC 侧"用法语明确同意"也无验证口径。**阻塞亲密线实现与 JSON 定稿。**
- **红线 3（酷儿是日常）——架构支撑得住。** Sam 归 `friend` 独立区非攻略；Inès 禁摘巾已入 GDD R1.5③硬红线 + 架构禁越界配置；vous→tu 突发式已写入 profile 与边界表。交叉身份为人工复核门槛，技术侧只守边界、不代替判断。

### 1.4 14 条工程假设裁定

- **已判定（13/14 有明确工程结论 + 成本）**：#2 跨天记忆（状态摘要，0.5 人日，可延后）、#3 新表接云 schema（state_json 方案，降）、#4 种子抽签（服务端权威，1 人日）、#5 speech_act（规则层 1.5 人日，**口径已定、实现待验证**）、#6 语料映射（补标签 0.5 人日，社会/文化语料稀薄）、#7 TTS 音色（诚实边界：2–3 女声 + rate/pitch + 视觉辅助辨识，0.5 人日）、#8 ASR 公平性（打字等价通道，0.5 人日）、#9~#14 美术六项均有方案与成本（#10 全库 prefers-reduced-motion 零命中、#13 仅 12 变量，改造量已给）。
- **仍开放（3 项）**：
  1. **#1 云 LLM 真实单价/延迟** —— 架构中"首 token 1–3s / 整段 3–8s"是经验量级，**非账单数字，禁止作为预算承诺**；须查账单。
  2. **Inès 交叉身份敏感性人工复核** —— 上线前门槛。
  3. **R1-G 阻塞项 4：语气图标三态（含蓄/直率/俏皮）+ aria-label 实现成本** —— 美术侧待确认。**主理人注：林绘澄已在本门可访问性一页纸 §2/§3 覆盖（Lx 数字+图标、好感图标+文字、aria 朗读），此项视为已收口，不再单独往返。**

### 1.5 三条硬前置的技术口径裁定

**#5 通关判定规则层（最高优先）**
- 新增纯函数 `speech_act_match(user_text, patterns, recast)`，**服务端判定，规则层是唯一判定权威**；recast/LLM 只产出证据与"温柔重述"，**不持有通过/否决权**（防幻觉放行破红线）。
- 输入：归一化文本（`nfkc_lower_ascii_fold_strip_punct`）+ 已冻结 patterns（groups/any_of/phrases/regex/forbidden）+ recast 双证据。判定：`mode: all_groups` + `min_hits` + `forbidden` 一票否决；`on_fail: remediation`（Margot ⑪ 为 `defer_flag_no_penalty`）。
- 轮数/句数（⑤≥4 轮、⑥≥2 句）在 patterns **之外**由服务端 `dialogue_turns` 计数校验；槽位 `{{due_word}}/{{item}}` 标 `slot_injected: true`，实例填充后再匹配；ASR 失败保留打字通道（channel: text）。
- 验证：11 样例 × 正例/反例/边界/forbidden/槽位注入 golden；JS/Python 双胞胎同构互测；服务端重放攻击测试。

**#1 每角色 system prompt + reply_pool 兜底**
- `CHAT_SYSTEM` 从"tutor 输出 JSON"改为 7 份角色 system prompt，保留 `extractJson`；每份注入人设/tone_pref/topic_boundaries/当前 L 级/register(vous-tu)/状态摘要。
- **reply_pool-first**：LLM 超时/失败/成本超限即切本地预置接话池（按角色×L级×CEFR 分级），保证对话不中断、不破人设、越界话题不生成。NPC 侧"同意"台词从审核过的同意句池取，不由 LLM 自由生成。
- 7 音色按 ADR/架构诚实边界：2–3 女声 + rate/pitch + 视觉标志色辅助辨识；单价/延迟查账单前不写死预算。
- 文案由内容会话 C 产独立 markdown 交 A 填入；prompt 逻辑归 A。

**#4 服务端权威抽签 + content_version 入存档**
- 抽签在 `vn_step_atomic`（`SECURITY DEFINER`）内执行，前端只做渲染预测、不信任；客户端**永不提交 affinity 数值**，只提交 `{run_id, choice_id, dialogue_turn_ids, user_text_evidence, client_version}`。
- `vn_runs.state_json` 与 `vn_trace` **同时**记录 `content_version + affinity_config_version`，版本不匹配或跳步直接拒绝（防漂移/重放）；日期走 UTC（`db.now_iso()/today_str()`）。
- RLS：`authenticated` 仅 `SELECT ... WHERE owner_id = auth.uid()`，禁客户端 UPDATE affinity；本地 SQLite 同构同一校验逻辑。

---

## 2. 基础层 ADR（程基岩）

### ADR-001：`speech_act_match` 采用"规则判定权威 + LLM 仅证据/重述"的混合路径
- **状态**：Accepted
- **上下文**：红线 1 要求剧情货币 = 一次被验证的法语产出。核查事实：`recast()` 只返回 ai_text/recast_of/explanation/is_correction，云侧 `error_tag` 为语法标签白名单，全库无 speech_act 逻辑；现能力判不出"有没有礼貌请求"。11 样例 patterns 已结构化为 phrases/regex/forbidden/groups（GDD R1.5①/R1.6）。
- **决策**：实现纯函数 `speech_act_match(user_text, patterns, recast)`，**判定权 100% 在规则层**（归一化 → group any_of → min_hits → forbidden 否决 → on_fail 分支）；recast/LLM 只提供正规化证据与温柔重述，不参与通过/否决。服务端执行，前端不持判定权与评分细则。
- **后果**：正面＝判定可复现、可审计、可 golden 化，防 LLM 幻觉放行，可直接落红线；负面＝形态变化需人工补 regex，`nfkc_lower_ascii_fold` 对法语变音可能过度折叠（é/è→e）造成误匹配，需反例 golden 覆盖；每条新任务须产出 patterns，增加内容侧工作量。
- **备选与否决**：①纯 LLM 判定——否决，不可复现、无 golden、幻觉可破红线；②纯语义相似度——否决，判不出言语行为（礼貌请求 vs 语义近似）；③纯规则无 recast——否决，丢失纠错教育价值与双证据。

### ADR-002：服务端权威校验与防作弊边界
- **状态**：Accepted
- **上下文**：前端持有渲染副本与静态数据；好感/成就/XP/通关若由前端写即可伪造，直接破红线 1。载体为云服务版主线 + 本地 SQLite 同构。
- **决策**：①前端只提交证据 `{run_id, choice_id, dialogue_turn_ids, user_text_evidence, client_version}`，永不提交 affinity/XP/成就数值；②写路径唯一入口为 `SECURITY DEFINER` 的 `vn_step_atomic(...)`，函数内校验 `owner_id = auth.uid()` 并用服务端权威配置重算；③RLS 对 authenticated 仅授 `SELECT WHERE owner_id = auth.uid()`，禁客户端 UPDATE affinity；④跳步/版本不匹配/非法 choice_id 直接拒绝；⑤成就 XP 服务端判定，云 `calculate_achievements` 与本地 `ACHIEVEMENT_DEFS` 同步；⑥禁纯点击跳过与付费跳过——`on_fail` 只有 remediation/defer，**无 skip/pay 分支**，schema 层不提供该枚举。
- **后果**：正面＝红线 1 结构性成立、防重放防伪造；负面＝每次推进一次 RPC，云延迟敏感（由 reply_pool-first 缓解）；云/本地两份校验逻辑必须同构，是头号回归源，须 golden + 双端测试兜住。
- **备选与否决**：①前端判定+服务端背书——否决，背书无法验证证据真实性；②客户端持有权威配置并自算——否决，thresholds 可读但判定权不可外移；③仅在成就层校验——否决，好感可被单独伪造破红线 2。

### ADR-003：`vn_events.json` / `vn_affinity.json` 数据契约与 `vn_step_atomic` 幂等性
- **状态**：Proposed（契约待 P4 定稿；**含一项待修前置缺陷 B0**）
- **上下文**：两份 JSON 均为公开静态（随 static-data.js 下发），服务端持权威副本；affinity 入 `vn_runs.state_json` 不新增表（R1-C）；四条收敛线决定工作量是否守住 20+ 人日。冻结源文档 `VN_CONCEPT_GDD.md` R1-E schema 块存在命名反转残留（B0），是本 ADR 的**输入前置缺陷，不得照抄**。

- **决策**：

  1. **规范 id→角色映射（以 GDD R1-D 正文 + C.2 参数表为准，优先于 R1-E schema 示例块）**：

     | id | 角色 | 取值来源 | 校验锚点（交叉证据） |
     |---|---|---|---|
     | `chloe` | Chloé Martin | R1-E `chloe` 块 | 1.4 / tu0 / oral / direct |
     | `anais` | Anaïs Dubois | R1-E `anais` 块 | 1.1 / tu1 / oral / direct_playful |
     | `ines` | Inès Moreau | R1-E `ines` 块 | 0.6 / tu2 / private_oral / reserved |
     | `yuna` | Yuna Kim | R1-E `yuna` 块 | 1.2（内核 0.5）/ tu0 / playful |
     | **`lea`** | **Léa Rivière（体育生）** | **R1-E 现 `manon` 块（402 行）** | **1.3 / tu0 / oral / direct / "需学会言语表达"** |
     | **`manon`** | **Manon Marchand（内向）** | **R1-E 现 `lucie` 块（404 行）** | **0.5 / tu3 / written / reserved / "文字通道升级"** |
     | `margot` | Margot Delcourt | R1-E `margot` 块 | 1.5（内核 0.4）/ tu0 / oral_sincere |

     `lucie` **不存在**，从 `romanceable` 删除、`lea` 补入；`friend:[sam]` 与 7 个 `functional_npc` 不变（枚举总数为 **15**，非 R1-E 注释所写 13）。`conditions.affinity` 键须经设计侧确认归属后重填，A 不自行推断。
  2. **判定参数必须结构化**：`boundary_note` 仅供人读/渲染，不进服务端判定；Yuna/Margot 的外壳/内核双速须落为 `advance_mult_outer` / `advance_mult_inner` + `phase_gate`，不能只写进 note，否则服务端权威重算读不到、差异化边界形同虚设。
  3. `vn_events.json` = 内容模板池（family 枚举白名单固定 8 族，新增只在族内加 event）；`vn_affinity.json` = 关系规则与边界策略（每角色同 schema：thresholds/cefr_gate/register/consent_gate/topic_boundaries/boundary_on_violation），两文件**分仓以便敏感项单独审阅回滚**。
  4. `vn_step_atomic` 入参 = `{run_id, choice_id, dialogue_turn_ids, user_text_evidence, client_version, idempotency_key}`；服务端 `UNIQUE(run_id, idempotency_key)` 去重，重复请求返回首次结果不重复结算；`step_no` 单调，跳步拒绝；`speech_act_match` 通过结果为必填前置证据。
  5. 四收敛线落 schema：不加模板族＝family 白名单校验；结局共享模板＝共享模板 + `character_text` 文案 map；跨角色冲突后置＝仅留 `cross_ref` 占位、v1 不进 effects、flag 命名空间隔离；新角色沿用节点结构＝同 schema 只填值不加字段。
  6. 双版本 `content_version + affinity_config_version` 入存档与 trace。
  7. **修订注记（TASK-0112，覆盖 R1-B 示例）**：`required_patterns` 一律为**对象数组**，与 GDD R1.6 的 11 个样例同构（id / speech_act / channel / normalize / mode / min_hits / groups[].{id, any_of.{phrases,regex}} / forbidden.{phrases} / on_fail）。`VN_ARCHITECTURE.md` R1-B（第 201 行）的 `required_patterns: ["je voudrais te voir plus souvent", "ca te va"]` **字符串数组写法不可落地、予以废弃**；该文件只读，本注记覆盖之，不回写。consent 场景 `speech_act: "consent_request"` 为审计标签（不新增判定函数），NPC 同意句由独立 `npc_agreement_pool` 审核池提供，服务端只收 `agree_text_id`（池内引用）、不接受自由文本同意句，禁 LLM 自由生成。
  8. **双速字段口径（TASK-0112）**：外壳仍为 `advance_mult`（评审别名 `advance_mult_outer ≡ advance_mult`，仅文档用语、非 JSON 键，禁两键并存）；新增 `advance_mult_inner`（float|null）+ `phase_gate`（object|null），`phase_gate` 用工程枚举 `{kind: flag_set, at: L2toL3, flag: *_sincere}`（kind∈consent_granted|flag_set|level_reached|turn_count，at∈L1toL2|L2toL3|L3toL4），硬约束 `inner!=null ⟺ phase_gate!=null`；`boundary_note` 与 `conditions.affinity` 标 non-authoritative、不进判定。
- **后果**：正面＝幂等可重放调试、配置可独立回滚、收敛线由 schema 强制、id 映射有交叉证据锚点可审计；负面＝契约设计占 P4 首个工时，双版本校验使语料更新必须升版本号（漏升即全线拒绝，须纳入发布检查单）；B0 修复需设计侧签字，A 不得自行猜测归属。
- **备选与否决**：①照抄 GDD R1-E schema 块——否决，id 错位会把体育生参数写给内向角色，直接破红线 2；②事件定义入 DB——否决，增加迁移与 RLS 面；③两份合并单文件——否决，文化敏感项无法单独审阅回滚；④内核速度留在 `boundary_note`——否决，服务端读不到文本参数。

### ADR-004：7 角色 system prompt + reply_pool 兜底策略（补遗）
- **状态**：Accepted
- **上下文**：`CHAT_SYSTEM` 现为 tutor 输出 JSON；7 人设 + vous/tu 一致性 + 差异化边界；edge-tts fr-FR 女声有限；单价/延迟未知。
- **决策**：每角色一份 system prompt（注入人设/语气/边界/L级/register/状态摘要，保留 extractJson）+ 本地 reply_pool 按角色×L级×CEFR 分级兜底；LLM 超时/失败/超预算自动降级；NPC 同意句从审核池取。音色 2–3 女声 + rate/pitch + 视觉标志色。**单价/延迟查账单前不锁定 LLM 依赖比例。**
- **后果**：正面＝LLM 不可用时对话不中断、人设与同意边界不失守；负面＝prompt 与 reply_pool 双份内容维护成本，文案需内容会话 C 产出。
- **备选与否决**：①单一通用 prompt 靠 user 提示切角色——否决，7 人设一致性不稳、vous/tu 会串；②强依赖 LLM 无兜底——否决，延迟/成本/内容安全三重不可控。

---

## 3. 控制清单 · 架构与红线（程基岩）

### A. 红线守门点
- [ ] 任何剧情推进 / 好感 / 成就写入前，服务端 `speech_act_match` 必须通过；无通过结果不得写 `vn_step_atomic`
- [ ] `on_fail` 仅允许 `remediation` / `defer_flag_no_penalty`；schema 不得存在 skip / pay / 纯点击跳过分支
- [ ] L2→L3、L3→L4 必须校验玩家 `consent_request`（意愿+征询）+ NPC 侧审核同意句；越界执行 `affinity_delta<0` + `lock_days`
- [ ] Inès：`hijab` 不得出现在任何 unlock 项 / reward / 亲密演出；`topic_boundaries.L0_L2_forbid` 含 `religion/hijab/family_pressure`；vous→tu 由 NPC 突发触发、玩家确认即可，仍用 vous 不判失败
- [ ] Sam 归 `friend` 独立区，不进 romanceable、不进恋爱关系网、不可被攻略
- [ ] 全成年 18+ 明示；PG-13，无性描写；恋爱线可跳过（跳的是剧情线，不是法语任务）
- [ ] `vn_affinity.json` 的 7 个角色键必须为 `chloe/anais/ines/yuna/lea/manon/margot`；`lucie` 不得出现；写入前逐一对照交叉证据锚点（Léa=1.3/written 属 Manon=0.5），违者视为红线 2 破防
- [ ] **【TASK-0112 已裁定】** 上述 B0 已于本门修复：GDD R1-E schema 块已改正、`lucie` 在 GDD/HANDOFF 零命中；A 会话按修订后块填值，**禁照抄旧块**
- [ ] **【TASK-0112 新增】** consent 双闸 `required_patterns` 对象数组 + 独立 `npc_agreement_pool`（只收 `agree_text_id` 池内引用）；`pattern.channel` 仅 speech|text；Inès 私密条件走 `consent_gate.privacy_scope: private` 且服务端依 `choice_id→scene` 权威求值（客户端场景字段一律忽略）；Margot 真诚条件复用 `phase_gate`/`margot_sincere`（单次 run 内单调只增不减），不新增 `sincerity_gate`
- [ ] **【TASK-0112 新增】** ⑧ `missing_doc` 走 `branch_on_match`/`route: supplement_doc`；`on_fail` roster 严格两值、不得出现 missing_doc；fail-closed＝同一句同时命中 forbidden 与 branch_on_match 时 forbidden 一票否决优先；flag 进 schema 须升 `affinity_config_version`

### B. 文件所有权（单向流入 A，防多会话冲突）
- [ ] A（编码）：所有代码 + `vn_events.json` + `vn_affinity.json` + `styles.css` —— 仅 A 可写
- [ ] B（视觉）：独立 SVG + 一份「CSS 变量清单」文本交 A 接线；**不碰 styles.css**
- [ ] C（内容）：独立 markdown 台词/剧情库交 A 填 JSON；**不碰两个 JSON**
- [ ] 三份冻结源文档（GDD / ARCHITECTURE / DECISIONS）与 HANDOFF 一律只读；缺陷走上报，不回写

### C. 云 LLM 单价 / 延迟
- [ ] 未查账单前，经验量级（首 token 1–3s / 整段 3–8s）**不得写入预算或对外承诺**
- [ ] P4 采用 reply_pool-first，LLM 为增强；超时/失败/超预算自动降级
- [ ] 前端不持 key；送 LLM 文本 ≤500 字；恋爱文本过滤

### D. 上线门槛
- [ ] Inès（穆斯林 + questioning）交叉身份敏感性人工复核通过后方可上线；复核前仅做技术边界配置，不代替人工判断
- [ ] 新字段同时进 SQLite DDL 与云 schema；新端点同时进 router 与 cloud 路由表；JS/Python 双胞胎 golden 互测通过后再动公共区
- [ ] `simulate` 实验室端点限管理员（现有 feedback/summary 无管理鉴权为既有缺口，须一并提示）
- [ ] 答案/评分细则不下发 `static-data.js`

### E. P5 出口条件
- [ ] `vn_step_atomic` 契约定稿（幂等键 / 双版本 / 语言证据必填）
- [ ] `speech_act_match` 11 样例 golden 全绿（含 forbidden / 槽位注入 / 打字通道）
- [ ] 云 LLM 账单数字到位 + Inès 复核排期确认
- [ ] **B0 已由设计侧确认修复**：R1-E schema 块 386/402/404 改正、390 行 `conditions.affinity` 归属与"13→15"计数更正、Yuna/Margot 外壳/内核双速结构化；修复结论回传 A 后方可定稿 `vn_affinity.json`
- [ ] **【TASK-0112 状态更新】** B0 关闭：`vn_affinity.json` 写入权**已解除**（见 `VN_DESIGN_DECISIONS.md` §9.3），但 A 须按 GDD 修订后 schema 块 + 9.2 映射表交叉证据填值，禁照抄旧块；`missing_doc` flag 进 schema 须同步升 `affinity_config_version`
- [ ] **【TASK-0112 新增】** consent 双闸 golden 纳入判定（对象数按 §4.3 同步注记的 N 公式逐对象列名，不以"闸数=2"代替）；同意句池外自由文本一律 FAIL；烟雾第 7 条同意闸门已升为【硬】

### F. 前置缺陷处理纪律
- [ ] 四份冻结源文档只读；B0 等缺陷只在新评审文档记录 + 经主理人回传用户决定，**任何成员不得回写 GDD**
- [ ] A 遇冻结文档内部不一致（如 R1-D 正文 vs R1-E schema 冲突）一律暂停上报，不自行择一
- [ ] **【TASK-0112 例外】** 本次经用户裁定，GDD / HANDOFF / DECISIONS 三份文档按 TASK-0112 修订包受控改写；ARCH_REVIEW 追加裁定注记不覆盖原文；其余冻结源文档（`VN_VISUAL_BIBLE.md`、`VN_ARCHITECTURE.md`）仍只读，`lucie` 在 ARCH_REVIEW/DECISIONS 仅作审计链举证保留，不作配置值

---

## 4. 控制清单 · 三项轻量附加

### 4.1 可访问性一页纸（林绘澄）

基线 Standard（纯 Web），情感项向 Comprehensive 靠拢；"含蓄"指语气，信息须清晰可达。

**1. PG-13 / L0–L4 视觉边界**
构图随级递进（全身→中景→半身→近景→剪影特写），光由日常→暖光→柔焦：
- L0 vous：公开场合，禁接触/暧昧光晕｜L1 转tu：近景递物，禁触碰/私密空间｜L2 小名+心事：深夜暖光，禁亲吻/卧室暗示。
- L3 邀约+距离暗示：仅牵手、指尖将触未触、柔焦剪影，禁敏感部位/挑逗/半裸｜L4 亲密+共同生活：止于拥抱、亲吻暗示（侧脸/剪影/淡出）、两杯并置，禁露骨。
- 防软色情：含蓄靠光晕/景深/留白/手部视角，不靠身体暴露；**L3→L4 须先出现法语"意愿+征询"及对方同意气泡，缺一不演**。
- 越界降级：未征询强推→冷光、光晕熄灭、构图拉远、视线移开；锁线→光谱暗纹断裂不恢复，不做惊吓画面。

**2. 七人+Sam 辨识度（不靠颜色）**
以四维互斥表为基线，去色仍可辨的最低要求：
- 剪影唯一（灰度两两不同）：Chloé短发松弛/Anaïs蓬松卷/Inès头巾直挺/Yuna先锋撞色/Léa高挑马尾/Manon含肩遮眼/Margot半扎波波直视。
- 标志物冗余：书+咖啡杯/图纸卷+铅笔/法典+钢笔/拍立得+展票/篮球+护腕/速写本+耳机/小酒杯+便签本，与发型服饰三重互补。
- 档案卡固定"剪影+标志物icon"双锚；L0–L4 用 `Lx` 数字+图标、好感配图标+文字，红绿色盲可辨。
- Sam：中性剪影+石墨灰/米白，不强调第二性征，以海报/徽章识别，独立挚友区、不浪漫化。

**3. 文字与对比度**
- 法语衬线（Georgia/思源宋体）在上、中文圆润无衬线译文在下，固定配对。
- 正文≥4.5:1、大字≥3:1（情感淡色亦达标）；行距≥1.6；字号100/125/150%三档。
- "立即显示全文"只跳打字机/淡入等呈现效果，不动剧情与法语闸门（守"禁纯点击跳过剧情"）；尊重 prefers-reduced-motion；TTS/ASR 全程字幕、角色名可 aria 朗读。

**4. Inès 视觉红线**
- hijab 始终不摘：不作奖励、不作可解锁/移除物件、不进亲密演出；推进只用色调/搭法微调。
- vous→tu 突发式：日常气泡自然改口 tu + 轻微停顿/眼神，禁解锁动画/庆祝光效/里程碑弹窗，不搞授权仪式；玩家问 "On se tutoie ?" 她确认，仍用 vous 不算失败。
- 交叉身份：知性学者非"异域符号"，不画被凝视对象、不用遮面强化刻板，信仰为力量、稳步靠近非等待拯救。【待人工敏感性复核（上线前）】

**5. 交接口径**
本清单为规范文本，不改四份冻结源文档；视觉素材由本会话产独立 SVG + 一份 CSS 变量清单文本，不碰 styles.css，由编码会话 A 单向接线。

> **主理人校正**：派单简报曾写"Inès Sudan/摩洛哥裔"，源文档仅有摩洛哥裔（法/塞内加尔混血为 Anaïs），无 Sudan 设定。林绘澄按冻结源文档写"摩洛哥裔"，予以采用。

### 4.2 音频事件表骨架（阮和鸣）

供 P5 编码会话 A 接线；事件名是规范文本，非已实现资产。命名 `vn.audio.<域>.<对象>.<动作>[.<变体>]`，全小写点分；载荷 `{event_id, ref, char_id?, channel, priority, bus}`。

| 类型 | 事件 ID 模式 | 触发时机 | 级 |
|---|---|---|---|
| 对话语音 | `vn.audio.vo.npc.line.{text_id}.{seq}` / `vo.player.recast.ok\|fail` | NPC 台词上屏；玩家产出经服务端校验后播反馈，失败仅播温柔重述 | P0 |
| 环境/BGM | `vn.audio.bgm.scene.enter\|exit.{scene}` | 场景卡进出，交叉淡入 ≤1s | P1 |
| 好感升级 | `vn.audio.aff.up.{char}.{l2l3\|l3l4}` | 仅 `vn_step_atomic` 回传 L 级变化后 | P0 |
| 越界降级 | `vn.audio.boundary.down.{char}` | 同意闸门未过/越界 flag 落库后 | P0 |
| 结局/学期结束 | `vn.audio.ending.{char\|semester}` | 终局状态写入后一次性 | P1 |
| UI 反馈 | `vn.audio.ui.{tap\|submit\|rec_start\|rec_stop\|error}` | 按钮与录音态；录音电平复用 `miccheck.js` AnalyserNode | P0 |

**法语唯一钥匙**：`vo.*` 只是产出的呈现/反馈，不是通关证据。播放须在服务端校验 `dialogue_turns` + patterns 之后由事件驱动；禁"听完即过"、禁音频回放顶替输入、禁前端因播放完毕 emit effect；Manon 文字通道等价。TTS 失败走 SpeechSynthesis 兜底，不阻塞判定与推进。

**L0–L4 声音边界**：L0 公开空间底噪＋完整礼貌句（vous）；L1 距离感微收；L2 句尾留白 300–600ms、音量略降；L3 同意句"意愿＋征询"须清晰（BGM duck −6dB），对方同意前留 0.8–1.2s 静默，只用语气/停顿/留白，不写亲密动作；L4 近距柔和＋共同生活环境叠层。越界不用刺耳惩罚音，用"BGM 撤走＋短静默＋中性 UI"。Inès `tu` 突发切换＝一次节奏断点，**无摘巾/解锁音效**；Manon 同意走纸笔轻音，不强制语音。全程字幕＋aria＋可静音。

**复用 / 新增 / 待查**：复用 `/api/asr/transcribe`（:8011，对话默认 small、发音教练 tiny）、`/api/tts`＋浏览器兜底、句级 `line-audio?variant=v1|v2`（MASTER_PLAN 记 1072/1072 就绪，本地工作树无 mp3 落盘，部署侧确认）、`texts.json` 逐句音频。新增：BGM/环境层、好感/越界/结局反馈、上述事件表与 ducking/静音规则（现产品无 BGM 资产）。**待查，勿臆造**：云 LLM/TTS 真实单价与延迟（查账单）。7 音色不可一一对应，建议 2–3 女声＋rate 微调＋视觉标志辅助。

**交接口径**：编码会话 A 据本表接入 `vn_events.json`/`vn_affinity.json`/`views/life.js`；前端只消费 event_id，不判定 L 级。P0 必做：VO 闸门、好感/越界、UI、字幕静音；P1 可后补：BGM/环境、结局音。

> **主理人校正**：派单简报曾写"asr faster-whisper tiny"，阮和鸣按代码事实校准（asr_service/server.py:44,67：对话路径默认 small、发音教练 tiny），予以采用。

### 4.3 测试策略骨架（严守真）

> 定位：零代码阶段的质量前置。两硬门 P3（本门）/P5；本骨架定义 P5 烟雾的准入断言。判定权在服务端，阈值可公开（`static-data.js` 模式），前端只显示不决定。严守真判定 **CONCERNS**（策略骨架成立，但"规则层成立"尚未验证、且存在 §6.1 id 错配前置阻塞）。

**1. speech_act_match 可测性（最高优先 · ~1.5 人日 · 必须先过）**
纯函数 `speech_act_match(user_text, patterns, recast)`：正则词元 + recast 双证据，服务端判定。11 patterns 统一字段 `channel/normalize/mode/min_hits/groups/forbidden/on_fail`。每 pattern 配一组 golden 向量（正例/反例/边界）：
- **归一化**：`d'accord`↔`daccord`、`s'il vous plaît`→`sil vous plait`、`j'ai`→`jai`、大小写/重音/标点折叠须等价（否则空串永不命中）。
- **言语行为三分**：礼貌请求（`je voudrais / sil vous plait`）须过；命令（`donne moi`）在②须被 forbidden 拒；陈述不得冒充请求——覆盖①③⑧的 request 组 vs forbidden。
- **混输**：中文/韩文/英文独立或夹入一律不命中法语短语组（Yuna 混搭），仅法语产出算合法。
- **防蒙对**：`min_hits=2` 时只命中单组须判失败；⑤`{{due_word}}`、①`{{item}}` 须槽位注入后再匹配。
- **边界降级**：⑪命中 `haha/mdr` 等玩笑标记 → `defer_flag_no_penalty`，只延后 flag，不扣好感不锁线。
- **recast 独立性**：`error_tag/is_correction` 变化不得改变言语行为判定——语法错但行为达成仍过，规则层不依赖 LLM。
**"规则层成立"判定标准**：①11 patterns golden 全绿；②JS/Python 双胞胎对同一 `(user_text, patterns, recast)` 逐例输出一致；③标注语料上 forbidden 假阳性=0；④达成率≥90%，失败进 remediation 不降门槛。任一不达标 → schema 不冻结 → **P5 不得铺开全量制作**。

**2. 三条红线验收断言**
- **①法语唯一钥匙**：每事件注入 100 次纯点击/skip，断言 tick/affinity/achievement/XP 全零变化；无 `dialogue_turns` 证据的完成请求被拒；路由表无付费/跳过端点，主动 POST 返回 404/拒绝。
- **②PG-13 + L0–L4**：越界（Inès 被逼问 hijab/出柜、公共场合过度亲密）→ `affinity_delta=-3`、`lock_days=7`、L 级下降；L2→L3、L3→L4 无法语"意愿+征询+对方同意"则升级阻断；语料/回复无露骨描写。
- **③酷儿日常**：Sam 不在 `romanceable`、无恋爱线/好感写入；不存在"摘巾"解锁项/flag/亲密演出；⑤b 仅 `ines_tu_shift` 挂载、无授权仪式闸门、玩家仍用 vous 不算失败。

**3. 防作弊与服务端权威**
- 存档含 `content_version` + `affinity_config_version`；版本不符或 `choice_id` 不在当前 scene 合法集合 → 拒（跳步/重放）。
- 前端提交 affinity 数值 → 忽略/拒，只收 `{run_id, choice_id, dialogue_turn_ids, user_text_evidence}`；服务端按 owner_id 查 `dialogue_turns` 重算 L 级写回 `state_json` + `vn_trace`。
- 客户端 UPDATE affinity → 拒（RLS 仅 `SELECT ... WHERE owner_id=auth.uid()`，写入仅经 `SECURITY DEFINER vn_step_atomic`）；跨 owner 读取 → 拒。
- 同 seed + content_version + 抉择序列 → 同 trace（golden 向量）；本地 SQLite 版同构断言。

**4. A/B/C 三会话集成冲突的回归关注**
所有权：A=代码 + `vn_events.json` + `vn_affinity.json` + `styles.css`；B=独立 SVG + CSS 变量清单（不碰 styles.css）；C=独立台词 markdown（不碰两 JSON）。集成回归点：①git diff 校验 B/C 未直改 A 文件（单向流入）；②B 清单每个 CSS 变量在 styles.css 有定义、无悬空引用；③C 台词→JSON 的 `text_ref`/slot 映射无遗漏；④每次素材合入重跑引擎 golden + 端点 A/B 响应形状 + 烟雾清单；⑤头号回归风险=双模同构：新字段同时进 SQLite DDL 与云 schema、新端点同时进 router 与云 `api.js` 路由表 + shim，双端跑同一套测试。

**5. P5 首冲刺烟雾清单（≤10，【硬】=不过则不得铺开 20+ 人日全量制作）**
1.【硬】11 patterns golden 全绿 + JS/Python 同构一致（规则层成立）
2.【硬】纯点击/跳过 100 次：tick/好感/成就/XP 零变化
3.【硬】付费/跳过端点不存在；无语言证据完成请求被拒
4.【硬】`vn_step_atomic` 服务端重算：前端 affinity 数值被忽略
5.【硬】篡改 payload（跳步 choice_id / 伪 dialogue_turn_ids / 版本不符）被拒
6.【硬】越界对话掉好感 + 锁线 + L 级下降
7.【硬】**【TASK-0112 升格】** 同意闸门：7 角色 × 2 闸注入缺征询/强推/中文混输 → `speech_act_match.passed=false`、`vn_step_atomic` 拒写、`state_json.level/affinity` 均不变；正例（意愿+征询+池内 `agree_text_id`）→ 才允许 L+1 且一次调用最多升一级（禁 L2→L4）；池外自由文本同意句 FAIL；Inès 公共场合即使句子正确也不推进；NPC 同意缺失/超时阻断
8.【硬】Sam 非攻略 / Inès 无摘巾解锁 / vous→tu 无授权闸门
9.【硬】RLS 越权：跨 owner 读取被拒、客户端 UPDATE affinity 被拒
10. 端到端买面包→对话→`first_bread`→XP，本地+云双模响应形状一致

> **TASK-0112 同步注记（计数口径）**：P5 硬门槛"golden 全绿"的判定对象数为 **N = 11（样例）+ 1（⑤b 条件特例）+ Σ_gate |required_patterns(gate)|**。因 `required_patterns` 是对象数组，一闸可能含 speech/text 多个对象，**禁止以"闸数=2"代替对象数**；golden manifest 须逐对象列名。`⑤b` 不得因特例被排除计数，consent gate 不得复用上游 gate id；字符串数组元素不计入（直接判不通过）。原 GDD 第 723 行"11 个样例（8 原 + 3 新 + ⑤b）"的口径以本公式覆盖。
>
> **TASK-0112 派生断言（质量侧）**：① Margot 的 `margot_sincere` 一旗双用（相位切换 + 真诚条件），单次 run 内须**单调只增不减**——若被 phase_gate 消费后清零，L3/L4 真诚条件失效；② Inès 的 `privacy_scope` 须由服务端依 `choice_id→scene` 权威映射求值，客户端提交的场景/privacy 字段一律忽略（同红线 1「前端只交证据不交判定」），否则公共场合可伪造私密场景过闸。

---

## 5. P5 出口条件（四条，主理人收口）

来自程基岩 §1.2 结论（含增量修订 B0）与严守真 §4.3 判定标准，两方一致：

1. **B0 已由设计侧确认修复**（R1-E schema 块 386/402/404 改正 + 390 行归属与"13→15"计数更正 + 双速结构化）——**TASK-0112 已完成落盘，本条关闭**；写入权解除，但 A 须按 DECISIONS §9.2 锚点填值、并按 §4.3 N 公式逐对象列 golden manifest。
2. **`vn_step_atomic` 契约定稿**（幂等键 / 双版本 / 语言证据必填）——P4 第一件事。
3. **`speech_act_match` 规则层 11 样例 golden 全绿**（含 forbidden / 槽位注入 / 打字通道 / JS-Python 同构）——不过则 schema 不冻结、不得铺开全量制作。
4. **云 LLM 账单数字到位 + Inès 交叉身份复核排期确认**——LLM 依赖方案定档与上线门槛的前置。

---

## 6. 设计层问题（TASK-0111 上报 → TASK-0112 已裁定并修复）

> **裁定状态更新（TASK-0112，2026-12-08）**：本节 4 项已由用户裁定并通过 `TASK-0112` 修订包落盘——GDD R1-E schema 块、R1-D 两处音译、R1.6b consent 小节、⑧ 块与工程提示均已改写；HANDOFF §3 加规范 id 列、§5 补修订引用；裁定明细见 `VN_DESIGN_DECISIONS.md` §9。以下各项**保留原文作审计链**（含 `lucie` 等旧 id 仅作缺陷举证，不作配置值），末尾追加修复结论。

### 6.1 【高·列为 B0】R1-E 角色 ID 命名替换残留，会污染 `vn_affinity.json`
严守真首报、主理人 grep+精读核实、程基岩两轮独立确认（三方一致）。
- `VN_CONCEPT_GDD.md` 第 386 行：`romanceable: [chloe, anais, ines, yuna, manon, lucie, margot]` —— 含 `lucie`、缺 `lea`
- 第 402 行 `manon:` 挂的是 **Léa** 的参数（`tu_shift_level: 0`、`advance_mult: 1.3`、`consent_channel: oral`、`tone_pref: direct`、"快·L3→L4 需学会言语表达"）
- 第 404 行 `lucie:` 挂的才是 **Manon** 的参数（`3` / `0.5` / `written` / `reserved` /"最慢·文字通道升级"）
- 交叉证据：第 319 行 `advance_mult` 表写明 `Léa 1.3 / Manon 0.5`；第 312 行 Léa"弱项＝言语表达，L3→L4 慢"；第 313 行 Manon"文字通道是她的主场／最慢"——与 402/404 两块逐一吻合。判定为 TASK-0109 命名三次反转收口时**正文改了、R1-E 的 schema 代码块漏改**。
- **同源两处关联不一致（程基岩增量发现）**：① 第 390 行 `conditions.affinity: {ines: [1,4], manon: [2,5]}` 注释称"键取自上述 13 个 id"，实际枚举为 7 攻略 + 1 挚友(sam) + 7 功能 NPC = **15 个 id**；且此处 `manon` 若按错位块解析会指向体育生参数，归属有歧义，须设计侧明确。② 第 319 行给 Yuna/Margot 的 `advance_mult` 是"外壳 1.2/内核 0.5""外壳 1.5/内核 0.4"双速，而 schema 块只有单值 1.2/1.5，内核值塞进 `boundary_note` **文本**里——服务端权威引擎读不到，差异化边界形同虚设；须结构化（`advance_mult_outer`/`advance_mult_inner` + `phase_gate`）。
- 后果：照此填配置，体育生会拿到内向的"文字通道最慢"阈值、内向拿到体育生的"快"阈值，**直接破红线 2 的差异化边界**。
- 建议修复：按 §2 ADR-003 的映射表规范 7 id 为 `chloe / anais / ines / yuna / lea / manon / margot`，删除 `lucie`，互换两段参数块，并一并修 390 行归属/计数与双速结构化。**须用户裁定后由设计侧改冻结源文档并同步交接卡第 3 节；A 会话遇此冲突暂停上报、不自行猜测。用户/设计侧裁定前，A 不得写入 `vn_affinity.json`。**
- **【TASK-0112 修复结论】B0 关闭**：GDD R1-E 块已按规范映射改正（`lea` 补位、参数块互换、外壳键唯一 `advance_mult` + `advance_mult_inner`/`phase_gate`、`13→15` 归属注释）；`lucie` 在 GDD/HANDOFF 零命中；`vn_affinity.json` 写入权**已解除**（见 DECISIONS §9.3）。GDD/HANDOFF 保留审计链见本节与 §7。

### 6.2 【高】`consent_request` patterns 全库缺失
11 个样例覆盖的是任务通关，无一覆盖红线 2 要求的"意愿 + 征询同意"；`vn_affinity.json` 的 `consent_gate.required_patterns` 目前只有诗句式例句、未结构化为可匹配 patterns。请设计侧补 L2→L3 / L3→L4 的 `consent_request` patterns（含 NPC 侧同意句池），否则亲密线无法实现。
- **【TASK-0112 修复结论】** 已补 GDD R1.6b `consent_request` 小节：`consent_gate.required_patterns` 双闸对象数组（与 11 样例同构、组名 g_intent/g_request、min_hits=2）+ 独立 `npc_agreement_pool`（15 条审核句、服务端只收 `agree_text_id`）+ 各 10+ 条 golden 正/反/边界向量 + `boundary_on_violation {-3, lock_days:7}`。channel 仅 speech|text；Inès 私密走 `privacy_scope: private`、Margot 真诚复用 `margot_sincere` 相位门。`VN_ARCHITECTURE.md` R1-B 字符串数组写法由 ADR-003 决策 7 注记覆盖废弃。

### 6.3 【中·命名替换残留未清干净】GDD R1-D 中文音译残留
⑤标题"Léa Rivière（**马侬**·里维埃）"、⑥"Manon Marchand（**吕西**·马尔尚）"，音译仍为旧名，与 §6.1 的 `lucie` 系同一轮遗漏；佐证全局替换不彻底，建议随 B0 同批核对，避免后续会话再次误读。
- **【TASK-0112 修复结论】** 已改为「莱娅·里维埃」「马侬·马尔尚」；Margot（玛戈·德古尔）音译正确未改；GDD/HANDOFF 音译零残留。

### 6.4 【低】⑧ `forbidden` 中"忘带材料"是剧情分支而非失败
设计侧 R1.6 已自行标注建议改 `missing_doc` flag 走补件支线；若维持现状会误判 remediation。请决定是否本轮改为 flag。
- **【TASK-0112 修复结论】** 本轮已改：短语移出 `forbidden` → `branch_on_match`（flag=`missing_doc`、route=`supplement_doc`）；`on_fail` 保持 remediation 两值枚举不新增；fail-closed 优先级（forbidden 一票否决）写入 note；`vn_step_atomic` 出参新增只读 `flags_set`/`branch_ref`、入参不变、客户端不得提交 flag；须升 `affinity_config_version` 否则补件支线被双版本校验拒。

> 严守真附注：其烟雾项按草稿口径写；若工程侧改 ⑧/⑪ 判定，测试策略 §2、§3 断言需同步。**【TASK-0112 已同步】** 见 §4.3 烟雾第 7 条升【硬】与计数注记、控制清单 A 组新增三条。

---

## 7. 已知风险与缓解（阶段切换处）

| 风险 | 缓解 |
|---|---|
| id 错配（§6.1 / B0）未裁定即进 P4 | **【TASK-0112 已关闭】** GDD R1-E 已按规范映射改正、HANDOFF 同步加 id 列；写入权解除但 A 须按 DECISIONS §9.2 锚点填值、禁照抄旧块 |
| 判定参数藏在 `boundary_note` 文本里服务端读不到 | **【TASK-0112 已关闭】** 双速结构化为 `advance_mult` + `advance_mult_inner` + `phase_gate`（`flag_set` 枚举），见 ADR-003 决策 8 |
| `consent_request` patterns 缺失（§6.2） | **【TASK-0112 已关闭】** GDD R1.6b 已补双闸 patterns + NPC 审核同意池 + golden；`lucie` 仅在本评审/决策文档作审计举证 |
| **【P4 开放项】** `yuna_sincere` 新增 flag | Yuna 相位门 `{kind: flag_set, flag: yuna_sincere}` 依赖此 flag；A 会话须在 `vn_affinity.json` 登记白名单并锁定置位条件，未登记则相位门失效 |
| **【P4 开放项】** `conditions.affinity` 的 `{manon: [2,5]}` 上界疑点 | 上界 5 超出 L0–L4 最大档 4；语义源文档未定义，本轮按裁定保留原值 + `semantics: undefined_pending_design` + non-authoritative；P4 设计侧须定义区间语义后决定是否改 `[2,4]`，定义前不进判定 |
| 规则层未验证 | 作为 P4 并行任务先行，golden 全绿是 P5 硬门槛 |
| 云/本地双模同构是头号回归源 | 新字段/新端点双端同步 + JS/Python 双胞胎 golden 互测 |
| 云 LLM 成本/延迟未知 | reply_pool-first，账单数字到位前不写死预算 |
| Inès 交叉身份敏感性 | 技术侧只守硬配置；人工复核通过前不上线 |

---

*本文档为 TASK-0111 唯一产出物。四份 VN 冻结源文档未改动；设计层缺陷以 §6 上报，待用户裁定后另起任务处理。*
