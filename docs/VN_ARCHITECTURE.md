# Étrangère · 技术架构草案

> 项目：呀呀法语 × 留学剧情模式 | 任务：TASK-0109 | 日期：2026-12-08
> 状态：设计稿（未编码）| 作者：engineering-lead（程基岩），主理人汇编
> 核查依据：`docs/ARCHITECTURE.md`、`ARCHITECTURE_AUTH.md`、`PIPELINE.md`、`backend/db.py`、`gamify.py`、`routers/ai.py`，以及 `deploy_workbuddy_cloud/` 全链路（前端 `api.js` 约 800 行路由分发、`cloud.js/config.js`、`generated/static-data.js`）。未改任何文件。

---

## 1. 载体技术论证与推荐

| 维度 | 叠加现有 Web | 新建独立 Web | 小程序 |
|---|---|---|---|
| 复用成本 | **极低**：FastAPI + 原生 ES modules + 现成 auth/成就/XP/语料/口语/ASR/TTS，新增一个 view + router + 表即可；零构建零新依赖 | 中：语料/AI 可走 API 复用，但登录/白名单/前端需重做 | 高：需 WXML/WXSS 重写，前端零复用 |
| 数据打通 | **天然**：同一 `user_id` 隔离，`dialogue_turns`/`skill_events`/`xp_events`/`achievements` 进程内直连 | 差：跨应用身份共享难，成就/XP 要建 API 桥 | 中：后端可复用，云 SDK/鉴权要另接 |
| 叙事引擎自由度 | 中高：现有 `store.js` + view-tab 模式可承载卡片/对话/抉择；无框架状态管理但可控 | **最高**：白纸一张，可用框架 | 中：包体主包 2MB 上限，与 106 篇语料 + 事件数据冲突 |
| 部署与白名单 | **最低**：云服务版已上线，白名单 OAuth（`is_invited` RPC）+ 单链接单 sharecode，加新 view/RPC 即可 | 中：第二应用、第二 sharecode、第二套白名单 | **差/受阻**：微信网站/小程序需企业资质 + 300 元/年 + ICP，个人主体过不了——与 `ARCHITECTURE_AUTH.md §1` 已记录的微信登录结论一致，是硬阻塞 |
| 性能 | 好：事件定义可打包进 `static-data.js`（公开静态），仅同步轻量运行状态；与参考品「3.2MB 单页无框架」理念同构 | 好 | 中 |
| 风险 | **低-中**：唯一大风险是云/本地双模式同构维护 | 中高：产品碎片化、双端身份混乱 | 高：资质合规阻塞 + 审核周期，无法快速迭代 |

**工程结论：推荐「叠加现有 Web」，且以 `deploy_workbuddy_cloud` 云服务版为主线、本地 SQLite 版保持同构。**（用户已确认此方案）

理由：MVP 最快、白名单与用户身份零成本复用、成就/XP/语料/口语全可直连；参考品「单页无框架」哲学与本仓零构建栈天然一致。选独立 Web 需 +3 人日；选小程序 +10 人日且受资质阻塞。
**已明示代价**：任何新功能都要同时改本地 `backend/routers/` 与云版 `frontend/js/api.js` 路由表 + 云后端 pure shim，**双模式同构是本项目头号回归风险**。

---

## 2. 事件引擎架构草案

**Schema（`data/input/vn_events.json`，静态版本化，不入 DB、随 `static-data.js` 下发公开字段）**
- 事件：`id, type(historical|random|choice), title_fr/cn, body_fr/cn, text_ref(关联 texts.json 的 text_id), condition, weight, weight_expr?, exclusive_group, once, cooldown_ticks, effects[], choices[]`
- 效果：`{op: add|set|mul|flag|unlock, target: money|fr_level|energy|affection.<角色>|flags.<key>, value}`
- 条件语法：**声明式 DSL，禁用 eval**。例：`{"all":[{"field":"age","op":">=","value":18},{"field":"flags.has_club","op":"==","value":true}]}`；支持 `all/any/not` + 白名单字段 + 比较 / `in` / `has`。
- 权重：累计权重抽样；`weight_expr` 允许按状态修饰基础权重。
- 互斥：同 tick 内 `exclusive_group` 只出一个；`once` 终身一次；`cooldown_ticks` 冷却。
- 种子 PRNG：**显式状态持久化**，用 mulberry32/xorshift32 写成 JS/Python 双胞胎，配 golden 测试向量；绝不用 `Math.random()` / 全局 `random`。同一 seed + 同一 `content_version` + 同一抉择序列 + 同一 PRNG 算法 ⇒ 同一人生轨迹。`content_version` 必须写进存档，语料更新会改变结果。
- **终局：学业阶段结束 = 毕业 / 学期结束**（用户已确认，不做死亡 hazard，青少年保护）。
- 实验室：`simulate(seed_from, seed_to, ticks, policy)` = 纯函数对 seed 序列 map，聚合结局分布；确定性核心零 I/O，与现有 `calculate_achievements` 纯计算 shim 同构。

**关键伪代码（≤40 行）**

```python
def draw(prng, n):                          # mulberry32，JS/Python 同构
    prng = (prng + 0x6D2B79F5) & 0xFFFFFFFF
    t = prng; t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
    t ^= (t + ((t ^ (t >> 7)) * (t | 61))) & 0xFFFFFFFF
    return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 2**32, prng

def eligible(defs, s):
    return [e for e in defs if cond(e["condition"], s)
            and e["id"] not in s["fired"] and not in_cooldown(e, s)]

def sample(cands, prng):                     # 累计权重抽样
    total = sum(weight(e, s) for e in cands)
    r, prng = draw(prng, total); acc = 0.0
    for e in cands:
        acc += weight(e, s) / total
        if r < acc: return e, prng
    return cands[-1], prng                   # 浮点兜底

def step(s, defs, choice_id=None):
    if choice_id is not None:                # 应用上一步抉择 effect
        for ef in s["pending"]: apply(ef, s)
        s["pending"] = []
    u, s["prng"] = draw(s["prng"], 1.0)
    if u < hazard(s): return terminal(s), s  # 毕业/学期结束
    pool = dedup_group(eligible(defs, s))    # exclusive_group 去重
    e, s["prng"] = sample(pool, s["prng"])
    s["fired"].add(e["id"]); s["tick"] += 1
    s["pending"] = e["effects"]
    s["scene"] = {"event_id": e["id"], "choices": e["choices"]}
    return s["scene"], s

def simulate(seed, defs, ticks, policy):     # 实验室模式
    s = new_state(hash32(seed), defs["version"]); trace = []
    for _ in range(ticks):
        scene, s = step(s, defs, policy(s)); trace.append(scene["event_id"])
    return trace, s
```

---

## 3. 与现有模块的挂接点

- **成就表**：`ACHIEVEMENT_DEFS`（`db.py:1519`）新增如 `first_bread` / `romance_01`，metric 取新状态派生值；`UNIQUE(user_id,code)` 幂等、读时懒判定 + 20XP 机制原样复用。**云版 `calculate_achievements` 必须同步同一份 defs 列表**（同构红线）。
- **XP**：`gamify.award(source='vn_choice'/'vn_event', ...)`，在 `DAILY_CAPS` 加对应 Source；云版由前端 `insertRow('xp_events')` + `updateRows('users',xp)` 记账，两端口径一致。
- **每日任务**：现为**无表实时聚合**（`today_summary()` 读 reading/review/dialogue/users）。MVP 建议不并入；如需第 4 件「过一天人生」，从新 `vn_runs.tick` 聚合，云版 `today.py` shim 同步。
- **口语陪练（买面包 → 对话的核心挂接）**：VN 事件 `objective={type:'chat', scene_id:'inp_a2_001'|'cafe'}`；前端进入事件后跳现有 chat view 并挂 pending objective；`POST /api/chat` 返回 200 后按新 `dialogue_turns` 计数校验完成（**服务端校验，不信前端**），完成后 emit effect → 成就解锁。云版 `cloudChat` 已回传 cloud_shim，计数可直接从 `dialogue_turns` 读。
- **语料库**：`texts.json` 的 `text_ref` 是最大复用点——现成 106 篇分级对话 + 逐句 `audio_url` 直接当场景内容，阅读/音频 view 已能渲染，零生成工时。
- **SM-2 生词卡**：事件 `collect_words:true` 调现有 `collect_input_words` RPC（云）/ `ai.py` 建卡（本地），沿用 `(user_id,word)` 唯一约束；复习链路不动。

**新增表**：`vn_runs(owner_id, seed, content_version, state_json, tick, status, created_at, updated_at)`；`vn_trace(run_id, tick, event_id, choice_id, prng_state)`（复现/调试，可设 TTL 或仅开发态）。事件定义**不放 DB**，走静态 JSON + 版本号。

**新增端点（本地 router + 云 api.js 路由表 + 云后端 pure shim 三处同构）**：`GET /api/vn/defs`、`POST /api/vn/start{seed}`、`POST /api/vn/step{run_id,choice_id}`、`GET /api/vn/state`、`POST /api/vn/reset`、`POST /api/vn/simulate`（dev/admin）。

**云/本地双模兼容原则**：保持同一 API 契约，两个适配器——本地 router 直接 `db.get_conn()` + 纯引擎；云端前端 `api.js` 增 `VN_*` handlers（defs 读 `STATIC_DATA`，run 读 `cloud.database.from('vn_runs')` 按 `owner_id`，写用 `insertRow/updateRows` 或新 RPC `vn_step_atomic` 做原子 + 服务端校验）。准则：**新字段必须同时进 SQLite DDL 与云数据库 schema；新端点必须同时进 router 与 cloud 路由表**；引擎核心 JS/Python 双胞胎用固定 seed golden 文件互测。

---

## 4. 第一人称交互技术实现（纯 Web）

- **场景卡**：复用现有 view-tab + panel + `styles.css`（107KB 已有大量模式），CSS transition 做卡片堆叠；低复杂度。角色立绘由视觉侧出图，卡片用「背景图 + 说话人锚定气泡」做第一人称取景，不上 Canvas/WebGL/3D。
- **对话卡**：复用 `chat.js` 气泡 + `word-popover.js`，新增「抉择 chips」组件即可；中低复杂度。
- **语音**：直接复用 `/api/asr/transcribe`（云版 in-process faster-whisper）+ `/api/tts`（edge-tts，已支持 `voice`/`rate`，可给不同攻略对象配 Denise/Henri 音色）+ 浏览器 SpeechSynthesis 兜底；中低复杂度。**不要做常驻唤醒词 / 连续监听**。
- **性能**：事件定义静态打包，运行时只同步小状态 JSON；与现有 106 篇语料同量级，无瓶颈。
- **落地**：新增 `views/life.js`（约 600–900 行）+ `vn_engine.js`（约 200 行纯函数），零新框架、零构建、零新依赖。

---

## 5. 工作量与风险

**MVP 最小技术切片（跑通「买面包任务 → 对话 → 成就」）**
1. `vn_events.json` 约 5 个事件（intro / 面包目标 / 对话成功 / 抉择 / 奖励）——内容取 `VN_CONCEPT_GDD.md` 第 4 节。
2. `vn_engine.js` 纯核心 + Python 孪生 + golden 向量。
3. `vn_runs` 表（本地 + 云）+ `start/step/state` 三端点。
4. `views/life.js`：场景卡 + 对话卡 + 抉择 chips；「去面包店」跳现有 chat 并挂 objective；chat 成功 → effect → 新成就 `first_bread` → 现有成就判定发 XP。
5. `ACHIEVEMENT_DEFS` 与云 `calculate_achievements` 同步新增 code。
6. 测试：引擎 golden（seed → trace）、JS/Python 同构、端点 A/B 响应形状、四步流程冒烟。

**估算**：熟悉本仓的工程师约 **5–8 人日**（引擎 1.5 + 视图 2 + 后端/云同构 2 + 测试 1 + buffer 1~1.5）。

**陷阱（MVP 不要碰）**
- 用 `Math.random()` / 全局 `random` 抽签（破坏复现）；
- hazard 死亡模型、172 国 × 34 字段全量规模（先用 1 城、约 10 个状态字段）；
- 前端判定成就/XP（现有契约服务端判定防伪造）；
- 引入 ORM / 框架 / 打包工具（技术栈锁定、零新依赖硬规则）；
- 常驻语音 / WebGL / 3D；
- 未做同构测试就同时改 `db.py` 公共区与云 shim（头号回归源）；
- 把答案/评分细则下发前端（`static-data.js` 已有此红线）；
- AI 生成露骨恋爱内容。

**合规与数据边界**
- 用户数据：白名单邮箱登录已在；存档/轨迹属个人数据，云表按 `owner_id` 走 RLS；`vn_trace` 仅开发态或加 TTL；语音不超出既有 ASR 流程留存。
- AI 调用：云 LLM 已代理，前端不得持 key；送 LLM 文本沿用 ≤500 字约束；AI 产出恋爱文本需过滤。
- 青少年保护：酷儿恋爱保持 PG-13 以内、无性描写、不美化自伤；终局已改为"毕业/学期结束"；建议剧情分级提示 + 恋爱线可跳过。
- 数据边界：事件定义/语料公开（`static-data.js` 模式），用户进度私有；`simulate` 实验室端点限管理员（现有 `feedback/summary` 无管理鉴权，是既有缺口，需一并提示）。

---

## 6. 待工程验证的假设清单（schema 冻结前置条件）

来源：设计侧 8 条 + 美术侧 6 条，合并如下。**优先级最高的是 1、2、3、5**：

**来自设计侧**
1. 云 LLM（`accessMode=authenticated`）能否承载角色扮演式多轮对话（人设一致/好感分支），还是需本地 `reply_pool` 兜底？延迟与成本量级？
2. chat 现取 10 轮 history，剧情线需跨天记忆 → 是否新增"剧情摘要"字段/表？上下文窗口能否扩展？
3. 新表（事件模板/好感/状态向量/剧情 flag/今日留学费）如何接入现有 24 表云 schema + RLS + shim（39 端点）？是否需新增 RPC？
4. 种子确定性抽签放前端还是服务端？跨时区留子的日期一致性如何保证？
5. "法语必须使用才能通关"判定：现 recast 纠错置信度能否可靠判定 speech_act 达成？是否需要新增规则匹配层？（设计红线，最关键）
6. 106 篇语料 `texts.json` 与场景/词卡映射是否足以支撑"剧情片段库"？topic 标签覆盖度？
7. TTS（edge-tts/浏览器语音回退）能否做 4 位角色音色差异？
8. ASR 在嘈杂/口音环境的识别率，是否影响口语任务通关判定公平性？

**来自美术侧**
9. SVG/CSS 程序化场景卡（多层渐变/滤镜）的渲染性能。
10. 微动效（光晕/滑入/六色光谱渐变）与 `prefers-reduced-motion` 的兼容。
11. 现有 bubble/卡片组件改造为"对话选择卡/好感反馈"的成本。
12. TTS/ASR 是否有实时音量/状态回调可做声波可视化。
13. 现有 CSS 变量能否支撑字号/对比度/色盲多主题切换。
14. WebP/AVIF + 懒加载在现有 PWA/sw.js 缓存策略下的集成。

> 下一步：就第 1、2、4、5 项取答复后，可产出 `vn_events.json` schema 定稿 + Story 拆分（含验收标准与测试证据路径），再进入验证驱动实现。

---
---

# 附录 R1 · 工程增量评估（2026-12-08）

> 触发：用户要求 4→7 角色 + 按文化差异的差异化边界。已回查代码事实（`cloud.js llmText`、`api.js cloudChat/CHAT_SYSTEM`、云 `tts.py`、`miccheck.js` AnalyserNode、`sw.js`、`styles.css :root`、`texts.json` 统计）。**角色命名已锁定 Léa / Manon / Margot**（见 `VN_CONCEPT_GDD.md`）。

## R1-A 角色 4→7 工作量增量（明确人日）

| 增量项 | 增量人日 | 说明 |
|---|---:|---|
| `vn_affinity.json` 配置文件 + schema + 判定口径文档 | 0.5 | 新增独立配置，不含角色文案 |
| 引擎改造：affinity 4→7 键、按角色配置阈值、`config_version` 入存档 | 0.5 | 纯函数层，golden 向量同步扩展 |
| **服务端权威 RPC `vn_step_atomic` + RLS 防伪造** | 1.5 | 7 角色 + 差异化边界后，好感绝不能由前端写，必须服务端重算——净增 |
| `slots.character` 白名单约束 + 组合量护栏 | 0.5 | 防"每模板对 7 角色全开放"导致组合爆炸 |
| UI：角色选择/关系页 4→7、7 音色映射、抉择卡扩容 | 1.0 | 复用组件，非重做 |
| 测试：7 角色 golden、伪造好感攻击、RLS 越权、组合回归 | 1.0 | 不能省 |

**增量合计 ≈ 5 人日（区间 4.5–6）；总量 5–8 → 10–14 人日。**

**MVP 有条件成立**——须守四条收敛线：①仍只做 8 个模板族，不因角色增加而加族；②结局用"共享模板 + 角色专属文案"，不做 7 套独立分支；③跨角色冲突/多角剧情后置；④新增 3 位沿用现有节点结构，不引入独占机制。**任一条破防 → 20+ 人日。**

**分批建议（设计侧已采纳）**：R1 地基（配置化 + 服务端权威判定 + 7 槽位白名单）约 2.5 人日不可延后；后续每加 1 角色边际成本 ≈0.3 人日（文案另计）。若先铺 7 角色内容再补权威判定 → 返工。

## R1-B【重点】差异化边界 → affinity 配置化

**结论：affinity L 级必须做"每角色配置化阈值 + 条件"，绝不能全局统一。** 全局统一会把文化差异压平，直接违背用户新增要求。

**配置放独立 `vn_affinity.json`，不放 `vn_events.json`**：前者是"关系规则与边界策略"（更新节奏=调尺度，涉文化敏感复核），后者是"内容模板池"（更新节奏=加事件）；混在一个文件会让敏感项无法单独审阅与回滚。两份都为公开静态（随 `static-data.js` 下发，**阈值不是秘密，判定权才是**），但**服务端必须持权威副本**，客户端那份只用于渲染。

**配置结构**（每角色一段，示例 Inès）：
```json
"ines": {
  "thresholds": {"L1": 2, "L2": 5, "L3": 9, "L4": 14},
  "cefr_gate": {"L1": "A1", "L2": "A2", "L3": "B1", "L4": "B1"},
  "register": {"L0": "vous", "L1": "vous", "L2": "vous"},
  "consent_gate": {
    "L2toL3": {"required_speech_act": "consent_request",
               "required_patterns": ["je voudrais te voir plus souvent", "ca te va"]},
    "L3toL4": {"required_speech_act": "consent_request"}
  },
  "topic_boundaries": {"L0_L2_forbid": ["family_pressure", "religion", "hijab"],
                       "L3_forbid": ["coming_out_pressure"]},
  "boundary_on_violation": {"affinity_delta": -3, "lock_days": 7}
}
```
> `tu_shift_level` / `advance_mult` / `consent_channel` 的完整七角色值见 `VN_CONCEPT_GDD.md` R1-E。设计侧须先给新增 3 位的身份/文化边界与敏感性复核结论，否则配置无从写起。

**服务端防伪造好感（关键）**：
1. 前端**永不提交 affinity 数值**，只提交 `{run_id, choice_id, dialogue_turn_ids, user_text_evidence}`。
2. 云 RLS：`vn_runs` / `vn_affinity` 对 `authenticated` 仅授 `SELECT ... WHERE owner_id = auth.uid()`；**禁止客户端 UPDATE affinity 字段**，写入只能经 `SECURITY DEFINER` 的 `vn_step_atomic(...)`，函数内校验 `owner_id = auth.uid()`。
3. `vn_step_atomic` 用服务端权威配置 + 经 `dialogue_turns` 验证的语言证据**重算** L 级与分值，写回 `state_json` 并追加 `vn_trace`。
4. 状态携带 `content_version + affinity_config_version`；版本不匹配或跳步（choice_id 不在当前 scene 合法集合）直接拒绝，防重放。
5. 本地 SQLite 版同构：router 做同样的"只收证据、不收分值"校验（本地单用户可放宽 RLS，但校验逻辑同一份）。

> 一句话：**前端可以显示好感，但不能决定好感**。写进控制清单。

## R1-C 槽位/组合量/云 schema 影响

- **`slots.character`**：扩到 7 + Sam + 7 功能 NPC，但**不要"每模板对 7 角色全开放"**——每模板显式白名单 2–4 个相关角色（面包任务对 Chloé/Anaïs/Yuna，图书馆对 Inès + Manon…），既是语料自然度要求也是组合量护栏。
- **组合量**：设计侧原估约 1,764 攻略片段 + ~200 非攻略 + 70 边界表达 ≈ **~2,000 量级**（较原案 +40%）。白名单约束后不触发"先精写 8 族"红线破防。
- **云 schema**：**affinity 存进现有 `vn_runs.state_json`（JSONB）单列，7 角色不新增表**——零 schema 变更、零 RLS 新表、零迁移。仅未来需跨角色排行/分析才规范化为 `vn_affinity` 新表（+1 人日，本轮不做）。`vn_trace` 保持原设计。
- 新增角色**不增加端点数量**，只增加配置数据与音色映射。

## R1-D 工程假设优先级变化

| 假设 | 原 | 现 | 原因 |
|---|---|---|---|
| #5 speech_act 通关判定 | 最高 | **仍第 1** | 7 角色 × 不同 register/同意句式 → 判定更复杂 |
| 服务端权威/防伪造（原 #3 衍生） | 隐含 | **升至第 2** | 差异化边界要求每角色不同阈值，前端绝不可信 |
| #1 云 LLM 角色扮演 | 最高 | **第 3（难度上调）** | 7 种人设 + vous/tu 一致性，需每角色 system prompt + reply_pool 兜底 |
| #4 seed 确定性/跨时区 | 高 | 第 4（并入权威判定） | 配置版本入存档；日期走 UTC（`db.now_iso()/today_str()`） |
| #2 跨天记忆 | 高 | 第 5（可延后） | MVP 用"状态摘要塞 prompt"，不新建摘要表 |
| #7 TTS 4→7 音色 | 低 | **中高** | edge-tts 现有路由不足以支撑 7 种可辨音色 |
| #3 新表接云 schema | 高 | 降（state_json 方案成立） | affinity 不入新表 |
| #6 语料支撑 | 中 | 中（有缺口） | 社会/文化类语料稀薄 |
| #8 ASR 公平性 | 中 | 中高（Yuna 口音角色） | 需打字输入等价通道 |
| #9–14 美术六项 | 中 | 基本不变 | 见 R1-F |

## R1-E 设计侧 8 条假设 · 工程判定

1. **云 LLM 角色扮演**：需改造（约 1 人日）。`cloud.js llmText()` 支持 system + 流式 + temperature + `conversationId`；但 `CHAT_SYSTEM` 现为"gentle French tutor 输出 JSON"，须改为每角色 system prompt + 保留 `extractJson`。成本/延迟无官方数字（首 token 约 1–3s、整段 3–8s 为经验量级，真实单价须查账单确认——**知识缺口，不臆造**）。必须保留 `reply_pool` 本地兜底。
2. **跨天记忆**：需改造（0.5 人日）。chat 现取 10 轮硬编码；MVP 不扩窗口，改用"状态摘要串"拼进 prompt，`conversationId` 承接会话内记忆。
3. **新表接云 schema**：需改造但被 R1-C 压缩。仅 `vn_runs`/`vn_trace` 两表 + RLS + `vn_step_atomic` RPC（约 2 人日，已计入 A）。
4. **种子抽签位置**：服务端权威 + 前端渲染预测（1 人日）。纯函数双胞胎；日期走 UTC 保证同日同题。
5. **speech_act 通关判定（红线）**：**现能力不可靠，必须加规则层（1.5 人日，最高优先）**。核查事实：`recast()` 只返回 `ai_text/recast_of/explanation/is_correction`，云侧 `error_tag` 是语法标签白名单；全库 `grep speech_act/required_utterance` 零命中。方案：新增纯函数 `speech_act_match(user_text, patterns, recast)`——正则/词元 + recast 双证据，服务端判定；LLM 只做温柔重述。设计侧 11 个样例的 `patterns` 结构见 GDD R1.5①（**原 8 个待补**）。
6. **106 篇语料映射**：部分可行，有缺口（0.5 人日补标签）。实测 topic：日常 42/出行 28/购物 9/健康 8/工作 6/社会 3/文化 1…；等级 A1 44/A2 21/B1 21/B2 20。MVP 8 族够用；但 Inès 线的跨文化议题、B1/B2 深聊缺"社会/文化"语料，需补标或补写，**不要靠 topic 硬凑**。
7. **TTS 4→7 音色**：需改造（0.5 人日）。云 `tts.py synth_edge_tts(text, voice)` 已支持 voice，但 `GET /api/tts` 路由只收 `text`，须加 `?voice=` 参数 + 每角色映射。诚实边界：edge-tts 的 fr-FR 女声有限，7 位无法做到 7 种截然不同音色；建议"2–3 种女声 + rate/pitch 微调 + 视觉标志色/剪影辅助辨识"。
8. **ASR 口音/嘈杂公平性**：需缓解不可根除（0.5 人日）。现用 tiny 模型 + beam_size=5 + 法语 initial_prompt 偏置。Yuna 带口音，识别率必降。**通关判定不能只走 ASR**：必须保留打字输入等价通道（现有 chat 已支持），"温习"路径放宽 pattern 匹配。

## R1-F 美术侧 6 条判定（方案 C 维持）

9. **SVG/CSS 场景卡性能**：可行，成本极低。约束：避免多层 `backdrop-filter` + 大 `filter: blur()` 叠加；建议光晕用 `radial-gradient`，同屏动态光晕 ≤3 个。
10. **微动效 + prefers-reduced-motion**：需改造，成本极低（0.2 人日）。核查：全库 `grep prefers-reduced-motion` 零命中，当前无降级机制。补全局 `@media` 关闭 + 应用内开关写 localStorage。
11. **bubble/卡片→对话选择卡/好感反馈**：可行（0.5 人日）。`.card`/`.scn` 已有 18px 圆角，`.bubble` 已有。好感须可被 aria 朗读。
12. **TTS/ASR 声波可视化**：录音侧可行，播放侧需改造（0.3 人日）。`miccheck.js` 已有 `getUserMedia + AnalyserNode + getByteTimeDomainData` 实时电平条，直接复用做录音声波；MVP 用"录音声波复用 + 播放静态图标"。
13. **CSS 变量多主题**：需改造，成本中（0.8 人日）。核查：`:root` 仅 12 个基础色变量，无 data-theme/font-scale/colorblind 机制。建议三层：原子色板 `--c-*` → 语义 token `--bg/--ink/--brand/--affection-1..7` → 主题覆盖 `[data-theme=high-contrast]` 等。
14. **WebP/AVIF + 懒加载 + sw.js**：可行，需改造（0.3 人日）。`sw.js` 版本键 `yaya-cache-v5`；新格式上线必须升 CACHE 版本或加 `?v=`。首屏关键视觉放 `SHELL_CORE` 预缓存，其余运行时按需缓存。

## R1-G 新增阻塞项

1. 新增 3 位的身份/文化边界与敏感性复核结论须先由设计侧给出——R1.5 已给（见 GDD），Inès 仍待用户复核。
2. **#5 patterns 与 #1 角色 system prompt 是 schema 冻结硬前置**：11 个样例中 3 个已转 patterns，原 8 个待补（见 GDD 待确认项 6）。
3. 云 LLM 真实单价/延迟需查账单确认（知识缺口）。
4. 美术侧 R1.5 新增 1 项待确认：对话选择卡"语气图标三态（含蓄/直率/俏皮）+ 文字标签 + aria-label + 主场角色弱提示"的实现成本。

拿到 1–4 后可产出：配置化 schema 定稿（`vn_events.json` + `vn_affinity.json`）+ `vn_step_atomic` 契约 + Story 拆分（含验收标准/测试证据路径）。
