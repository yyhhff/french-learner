# Étrangère · 异乡的这一年 —— 概念文档 + GDD

> 工作代号 **Étrangère**（法语"异乡人·阴性"——语法性别本身就是一个酷儿小玩笑）
> 项目：呀呀法语 × 80亿分之一机制移植 | 任务：TASK-0109 | 日期：2026-12-08
> 状态：设计稿（已确认方向，未编码）| 作者：design-strategist（文策渊），主理人汇编

本文档锚定现有 french-learner 真实能力：账号/XP/等级、achievements、106 篇分级语料、AI 口语陪练（recast）、SM-2 复习、云 LLM + ASR/TTS、24 表云数据库。

---

## 0. 设计红线（贯穿全案，不可协商）

1. **法语是唯一钥匙**：任何剧情推进 / 好感增长 / 世界解锁，都必须由玩家"产出一次被验证的法语"换取，没有"点选项跳过"。剧情分支的差异来自**你怎么说法语**（礼貌 / 俚语 / 语法），而不是你点了 A 还是 B。
2. **成年人 · 含蓄 · 双向自愿**：全角色 18+；情感分 L0–L4 五级，止于牵手 / 拥抱 / 亲吻暗示 / 共同生活，无露骨描写；亲密升级必须先用法语表达"意愿 + 征询同意"，对方也用法语回应同意——越界掉好感并可锁线。
3. **酷儿是日常，不是猎奇**：多元性别 / 取向自然存在（lesbian / bisexual / pansexual / non-binary / questioning），玩家角色自洽、无需"出柜"当冲突核心；尊重边界、有拒绝权、有各自节奏。

---

## 1. 游戏概念文档

**一句话概念**：你是里昂的一名中国留学女生，用一门还磕磕绊绊的法语，在异国他街把日子过下去、把人认识透——**每一句说出口的法语，都是你在异乡迈出的一步**。

### 设计支柱（5 条）

| # | 支柱 | 含义 / 判定标准 |
|---|---|---|
| P1 | 法语是唯一的钥匙 | 剧情货币 = 一次被验证的法语产出；无跳过、无纯点击 |
| P2 | 关系是练出来的 | 好感来自"用法语把事办成 / 把话说明白"，不是选对话树 |
| P3 | 留子的真实质感 | 小事（买面包 / 办居留 / 赶 due / 生病）即剧情，成长 = 生活能力 |
| P4 | 成年人间，含蓄自愿 | 全成年、分级推进、同意机制、可拒绝、可失败 |
| P5 | 每天一点点，像真的 | 沿用 streak / 每日节奏，剧情按"天"推进，种子可复现可分享 |

### MDA 分析

- **机制 Mechanics**：事件模板池 + 条件过滤 + 加权抽签 + 状态向量（健康 / 幸福 / 知识 / 关系 / 金钱）+ CEFR 门控 + SM-2 复习 + AI 重述纠错 + 成就 + XP/等级 + 好感度 + 种子复现。
- **动态 Dynamics**：玩家每天在有限法语能力下决定接哪个任务、和谁深聊；说错被"温柔重述"；复习到期词卡 = 重放旧对话；能力涨 → 关系解锁更深话题；不同种子 → 不同"留子日常"。
- **美学 Aesthetics**：沉浸（第一人称异乡）、叙事（角色弧光 + 攻略）、发现（模板组合出意外）、表达（用法语说出自己的话）、陪伴（安全的酷儿社群）、成就（生活能力可视化）。

### 玩家心理

- **自我决定论**：自主（选任务 / 攻略对象 / 说法）× 胜任（CEFR 可见成长，从结巴到能聊）× 关联（与角色的真实关系）。
- **心流**：i+1 门控（任务难度略高于当前法语）+ 重述降挫败 + 每日时长封顶（沿用 XP 日封顶机制）。
- **Bartle**：Achiever 为主（成就 / 等级 / 生活能力）、Explorer（模板组合 / 隐藏对话）、Socializer（角色关系），Killer 诉求温和转译为"每日限时挑战 / 连续通关"（不做 PvP）。

### 范围分层

- **MVP**：1 城（里昂）、4 位可攻略角色 + 1 位非攻略挚友、8 个事件模板族 / 约 24 个任务、买面包等核心场景、状态向量 + 好感 + 成就打通、CEFR 门控、AI 陪练 → 角色对话、SM-2 → 回忆对话、"今日留学费"每日题。
- **后续（目标）**：第 2 城（巴黎）、角色交叉剧情 / 多角冲突、专属结局全开、季节事件、"今日留学费"社交分享与对比。
- **不做**：多人联机 / PvP、露骨内容、开放世界自由漫游、全程真人配音（用 TTS）、无法语输入的纯点击对话树。

---

## 2. 核心循环

```
[每日 00:00 · seed = hash(玩家, 日期, 城市)]
   ↓ 派生"今日留学费"主题 + 3~5 个待办任务（加权抽签）
[任务触发] 角色请求(舍友要面包) / 生活必办(居留/看病) / 社交邀约(展会/深夜赶due)
   ↓
[场景对话] 第一人称，NPC 说法语 → 玩家必须自己输入/说出法语
   ↓ (AI recast 纠错：角色温柔重述正确说法，算一次法语练习)
[法语练习点] 目标词汇 + 语法点 + 言语行为(speech act) 三件套
   ↓
[通关判定] required_utterance 达成（无跳过；卡住可"温习"提示但仍须自己说）
   ↓
[结算] 成就解锁 + XP/等级 + 角色好感 + 状态向量(健康/幸福/知识/关系/金钱)变化
   ↓
[关系/剧情推进] 好感升 L 级 → 解锁更深层话题/新场景/交叉剧情
   ↓
[次日] 到期 SM-2 词卡 → 触发"回忆片段"（重放旧对话，再说一遍）
   ↺ 回到起点
```

**关键闭合**：状态向量既影响抽到什么任务，又被任务结果改写（80 亿分之一式数据驱动闭环）；好感门控 × CEFR 门控构成双进度轴。
**终局**：学业阶段结束 = 毕业 / 学期结束（**已确认：不做死亡 hazard**，青少年保护）。

---

## 3. 人物线与攻略系统

### 3.1 四位可攻略女性角色（均 18+）

**① Chloé Martin（克洛伊）— 法国本地 · 里昂姑娘**
- 年龄 22 / 职业：独立书店店员 + 咖啡馆兼职 / 取向：lesbian
- 性格：表面松弛随性、对朋友极忠诚、嘴快爱调侃；说话风格：俚语多、反问多、口语化（"Tu viens ? / T'es sérieuse ? / Ça te dit ?"）
- 背景：土生土长里昂人，父母离异，与妹妹关系紧；酷儿社群活跃但拒贴标签。
- 好感触发：听懂她的俚语、帮书店搬书、在咖啡馆勇敢搭话。
- 攻略节点：客人 → 常客 → 帮忙的人 → 能聊心事的人 → 约会。
- 专属结局《同一把伞》：里昂的雨夜，一起走回家，确认关系。
- 活人感交叉：与 Anaïs 有一段未处理干净的过去；与 Yuna 有过"轻描淡写"的短暂暧昧（记忆不对等）。

**② Anaïs Dubois（阿奈斯）— 法国/塞内加尔混血 · 你的舍友**
- 年龄 23 / 学生（建筑，常年熬夜赶图）/ 取向：bisexual
- 性格：大大咧咧、情绪外露、爱撒娇又怕欠人情；说话风格：热情、省略句、亲昵（"Tu m'ramènes un pain ? / T'es un amour !"）
- 背景：单亲、靠打工 + 助学金；在"被照顾"与"独立"之间拉扯。**"拜托你买面包"就是她的开局任务。**
- 好感触发：帮她带饭 / 买面包、陪她赶 due、生病时照顾她。
- 攻略节点：室友 → 饭搭子 → 深夜谈心 → 照顾与被照顾 → 告白。
- 专属结局《两个人的公寓》：一起续租同一间公寓。
- 活人感交叉：Chloé 的前任；对 Yuna 有过未果的 crush。

**③ Inès Moreau（伊内斯）— 摩洛哥裔法国人 · 法学研究生**
- 年龄 24 / 戴头巾（hijab）/ 取向：questioning（对女性有吸引，仍在自我辨认中）
- 性格：温柔、克制、有原则、慢热；说话风格：书面、完整句、礼貌（"Je voudrais... / Serait-il possible... ?"）
- 背景：家族期待 vs 自我欲望；重视隐私与"安全"。**信仰是她的力量来源，不是被消费的"压迫符号"（此项待人工敏感性复核，见风险节）。**
- 好感触发：尊重边界、用礼貌法语、不逼问私事、关键时刻可靠。
- 攻略节点：同学 → 图书馆搭子 → 慢慢分享 → 信任 → 含蓄确认。
- 专属结局《不必宣告》：不需要向全世界公开，只需要彼此知道。
- 活人感交叉：与 Chloé 在社群相识但理念相左（出柜 vs 不出柜），有真实张力。

**④ Yuna Kim（尤娜）— 韩国交换生 · 电影/艺术史**
- 年龄 21 / 家境优渥但与家人疏离 / 取向：pansexual
- 性格：社牛、时髦、爱搞怪、表面"玩家"人设、认真起来极专一；说话风格：法语带口音、中英法韩混搭、爱开玩笑。
- 背景：来法国找自由；在酷儿圈是"玩咖"人设，用轻佻保护自己。
- 好感触发：陪她逛跳蚤市场 / 看展、接住她荒唐提议、看穿人设后的真实。
- 攻略节点：玩伴 → 同谋 → 偶尔认真 → 卸下伪装 → 确定。
- 专属结局《最后一班地铁》：跨年夜错过末班车，选择留下。
- 活人感交叉：Anaïs 未果的 crush 对象；与 Chloé 的记忆不对等暧昧。

**非攻略重要 NPC**：**Sam（they/them，非二元）**，公寓楼下咖啡师 + 社群组织者，玩家的挚友与"导师"，提供社交场景和"今日留学费"钩子——让酷儿文化以"社群"而非仅"恋爱"存在。另有面包店老板娘、房东、行政窗口办事员等功能 NPC。

### 3.2 酷儿文化如何体现

- **设定层**：多元身份自然存在；玩家（女性、对女性有兴趣）自洽，不以"出柜"制造廉价冲突；Sam 非二元体现 wlw 之外的酷儿光谱。
- **互动层 · 含蓄分级 L0–L4**：
  - L0 陌生：`vous`、公开话题｜L1 熟络：转 `tu`、日常请求/帮忙｜L2 亲近：叫小名、心事/深夜｜L3 暧昧：专属称呼、邀约、身体距离暗示｜L4 恋人：亲密表达、共同生活。
  - **语言即进度条**："能否用 tu / 能否叫小名 / 能不能一起回家"是可见的关系刻度——同时是法语敬语（vous/tu）的真实学习点。
- **同意机制**：L2→L3、L3→L4 必须先由玩家用法语产出"意愿 + 征询"（例："Je voudrais te voir plus souvent. Ça te va ?"），对方也用法语明确同意（"Oui, ça me va."）。**越界（跳过征询/强推）→ 掉好感并可锁线**，把"尊重节奏"做成机制。
- **语言彩蛋**：法语阴阳性本身作为学习点——"用法语说出你的心意，连形容词词尾都在为你变位"（étrangère / amoureuse / je t'aime）。

---

## 4. 任务—成就—法语 三位一体（8 个样例）

> 统一约束：每个任务有 `required_utterance` 闸门，须玩家真实产出目标言语行为才通关。卡住时提供"温习"（看例句/跟读），但仍须自己说出口。

**① 舍友的面包（Le pain d'Anaïs）— 开局招牌任务**
- 触发：Anaïs 好感 ≥ L1、早晨时段、Anaïs 请求事件。
- 对话（A1–A2）："Bonjour ! Vous désirez ?"（您好，想要什么？）→ 玩家："**Je voudrais une baguette, s'il vous plaît.**"（我想要一根法棍，谢谢。）→ "Une baguette tradition ? Elle est chaude."（传统法棍？还是热的。）→ 玩家："Oui, merci. **Combien ?**"（好的，谢谢。多少钱？）→ "Deux euros. Voilà."
- 学习点：词汇 un pain / une baguette / tradition；语法 `je voudrais`（条件式礼貌）；言语行为 请求 + 问价。
- 完成判定：说出 `je voudrais + 数量 + pain/baguette` 并交付给 Anaïs。
- 成就：**《热乎的法棍》**（Pain chaud）。
- 影响：Anaïs 好感 +2；关系 +2；金钱 −2€；饥饿 → 饱。

**② 咖啡馆第一次开口（Le premier café）— 复用现有 cafe 场景**
- 触发：首次进咖啡馆、CEFR ≥ A1。
- 对话：现有 seed（"Qu'est-ce que vous voulez ?" / "Je veux un café..." / "Chaud ou froid ?"）。
- 学习点：`veux` vs `voudrais` 礼貌层级；chaud/froid；点单。
- 判定：完成 ≥3 轮且至少用一次礼貌式（voudrais 或 s'il vous plaît）。
- 成就：**《初次开口》**。影响：Chloé 在场则好感 +1；幸福 +1；社交 +1。

**③ 问路去地铁站（Où est le métro ?）— 复用 street**
- 触发：首次独自出门 / "今日留学费"含"赶到某处"。
- 对话："Excusez-moi, où est la station de métro ?" → "C'est à cinq minutes, tout droit." → "Merci beaucoup !"
- 学习点：问路 `où est`；方向 tout droit / à gauche / à droite；开场 excusez-moi。
- 判定：正确问路并抵达（不输入则"迷路"，付出时间成本）。
- 成就：**《认得路了》**。影响：幸福 +1；知识 +1。

**④ 生病了去看医生（J'ai mal à la tête）— 复用 doctor**
- 触发：健康低于阈值 / Anaïs 生病事件。
- 对话："Qu'est-ce qui ne va pas ?" → 玩家："**J'ai mal à la tête depuis hier.**" → "Vous avez de la fièvre ?" → 玩家可接："Non, mais j'ai très froid."
- 学习点：`avoir mal à`、depuis（时间）、症状词、过去分词。
- 判定：正确描述症状 ≥2 句，取得医嘱/药品。
- 成就：**《把自己照顾好》**。影响：健康 +3；幸福 +1；金钱 −8€；Anaïs 陪去则好感 +2。

**⑤ 图书馆的偶遇（À la bibliothèque）**
- 触发：Inès 好感 ≥ L1、CEFR ≥ A2、到期词卡 ≥3（自然融入 SM-2）。
- 对话："Bonjour. Vous étudiez ici souvent ?" → "Oui, j'aime bien le calme. Et vous ?" → "Moi aussi. Je prépare un examen de droit."
- 学习点：频率词 souvent；aimer bien / préférer；专业词汇。
- 判定：完成 ≥4 轮且用到 1 张复习词卡（"温习旧对话"触发回忆）。
- 成就：**《图书馆的常客》**。影响：Inès 好感 +2；知识 +2；关系 +1。

**⑥ 赶 due 的深夜（La nuit avant la deadline）**
- 触发：Anaïs 好感 ≥ L2、压力大、夜间。
- 对话："Je n'y arrive pas... Tu peux m'aider ?" → "Bien sûr. Montre-moi ton plan." → "T'es la meilleure ! Je te dois un café."
- 学习点：提供帮助 `tu peux / bien sûr`；鼓励表达；情感词。
- 判定：用支持性法语 ≥2 句，帮她完成图纸。
- 成就：**《并肩熬夜》**。影响：Anaïs 好感 +3；关系 +3；幸福 +1；健康 −1（熬夜）；可能触发 Chloé 线交叉对话。

**⑦ 跳蚤市场砍价（Le marché aux puces）**
- 触发：Yuna 好感 ≥ L1、周末、金钱低于阈值。
- 对话："Alors, combien tu en veux ?" → Yuna："Trop cher ! Je te donne cinq euros." → 玩家："**C'est d'accord ?**"
- 学习点：议价 trop cher / je te donne / d'accord；数字；口语 tu。
- 判定：以 ≤ 预算价成交。成就：**《会砍价的人》**。影响：Yuna 好感 +2；金钱 +X；幸福 +1。

**⑧ 居留证办事（Le titre de séjour）— B1 门控的剧情里程碑**
- 触发：CEFR ≥ B1、剧情第 N 天。
- 对话："Je voudrais renouveler mon titre de séjour, s'il vous plaît." → "Avez-vous tous les documents ?" → "Oui, voici mon passeport et mon attestation."
- 学习点：正式法语；行政词汇；复合过去时。
- 判定：完整提交材料对话无重大错误。成就：**《留下来》**（Rester）。
- 影响：知识 +3；解锁新剧情层级；全体角色对话好感 +1（能力被认可）。

> **防"冲淡学习"的护栏**：①剧情推进货币只能是法语产出；②禁止"付费/点击跳过对话"；③玩家反复失败时进入"温习"而非降低语言门槛；④所有成就与好感的增量都挂在语言行为上，不挂在纯叙事选择上。

---

## 5. "剧情怎么算出来而不是写出来"

### 5.1 事件模板 Schema（建议字段）

```yaml
EventTemplate:
  id: "boulangerie_pain_for_roommate"   # 唯一标识
  family: "日常采买"                      # 模板族
  version: 1
  weight: 10                            # 基础权重
  conditions:                           # 进入抽签池的硬过滤（全满足）
    day_range: [1, 365]
    cefr_min: "A1"                      # A1/A2/B1/B2
    cefr_max: "B2"
    affinity: {anaïs: [1, 4]}           # 好感区间 L 级
    state: {money: [0, 50]}             # 状态向量区间
    flags_any: ["met_anaïs"]
    flags_none: ["anaïs_away"]
    season: ["automne", "hiver"]
    cooldown_days: 3                    # 同模板冷却
    requires_events: ["first_boulangerie"]
  slots:                                # 可替换槽位 → 组合杠杆
    character: ["anaïs", "chloé", "yuna"]
    item: ["baguette", "croissant", "café"]
    time: ["matin", "midi"]
  text_template:                        # 槽位插值 {{char}} {{item}}
    intro_fr: "Bonjour ! Vous désirez ?"
    intro_cn: "您好！想要什么？"
    npc_lines_fr: ["{{item}} tradition ? Elle est chaude.", "Combien ?"]
    required_utterance: "je voudrais + {{item}}"   # 通关闸门
    success_line_fr: "Voilà ! Bonne journée."
    fail_line_fr: "Hein ? Répétez, s'il vous plaît."
  learning: {vocab: ["un pain","une baguette"], grammar: "条件式 je voudrais", speech_act: "request", cefr: "A2"}
  effects:
    state_delta: {relation: +2, money: -2}
    affinity_delta: {anaïs: +2}
    xp: 12
    achievement: "pain_chaud"
    flags_set: ["bought_bread_for_anaïs"]
  exclusive_with: ["boulangerie_pain_for_chloé"]   # 互斥
  seed_namespace: "errands"
```

### 5.2 有限模板 → 大量不重复剧情（计算流程）

1. **过滤**：读玩家状态向量 + flags + CEFR + 日期 + 好感 → 淘汰不满足 `conditions` 的模板。
2. **加权**：`score = weight × 状态匹配度 × 新鲜度(近期出现降权) × 角色关系权重 × 今日留学费修正`。
3. **确定性抽签**：`seed = hash(user_id, day, city, namespace)` → 按 score 加权抽 3–5 个任务。**同种子必得同结果**，可分享/对比（对应"同秒出生"机制）。
4. **槽位填充**：对选中模板按 seed 从 `slots` 选值 → 具体实例（"买面包"可变成 Anaïs 要法棍、Chloé 要可颂、Yuna 要咖啡）。
5. **插值 + 挂接**：生成对话，学习点自动挂到词卡 / 语法卡 / SM-2 队列。
6. **回写**：effects 写回状态向量与好感，触发成就判定。

**组合量估算**：8 模板族 × 平均 3 槽 × 3–4 值 × 5 角色 × 3 结果分支 ≈ **数千种剧情片段**，而只需维护模板。**工程实现：先精写 8 族，不铺 20 族粗写。**

### 5.3 "今日主题" → **"今日留学费"（Le budget du jour）**

每天给全体玩家（同日同题）一个统一"留子处境"钩子：如"今天汇率跌了，生活费只够买一样东西""房东涨房租""超市鸡蛋半价""巴黎罢工地铁停运"。

三重作用：
1. **全局权重修正器**（罢工日 → 问路/步行任务权重 ↑；半价日 → 采买 ↑）；
2. **社交话题**（可分享"今日留学费" + 一句法语吐槽，制造"同一天的留子都在面对同一件事"的共情，对应"同秒出生的四个陌生人"）；
3. **法语学习点**（每题配一个当日表达，如 "J'ai trop dépensé ce mois-ci"，可复用到对话）。

由 `date + city` 的 seed 决定，全球同日同题（或按城市分题），强化社群黏性。

---

## 6. 法语主线嵌入机制（防冲淡）

- **CEFR → 剧情解锁**：模板带 `cefr_min/max`，读 `users.cefr_level` + `skill_profile` 快照决定可进入层级。A1 生存场景（点单/问路/打招呼）；A2 日常办事 + 浅社交（买面包/看医生/闲聊）；B1 深聊 + 行政 + 情感表达（赶 due/居留/告白）；B2 复杂剧情（多角冲突/跨文化辩论）。**"想推进 Inès 的线？先到 B1——你得能聊她在意的议题。"**
- **AI 陪练 → 和角色对话**：复用 `recast(scene_id, user_text, history)`，把 `scene_id` 绑定到"角色 × 剧情节点"，`history` 注入关系上下文与已发生事件；NPC 接话池按好感 / CEFR 分级；**纠错包装成角色"温柔地重复正确说法"**（"Dis plutôt : Je voudrais…"）——纠错 = 角色在教你说话，贴合留子设定、降挫败。
- **106 篇语料 → 剧情素材库**：`content_pipeline` 的 texts.json（106 篇，A1–B2，dialogue/monologue，带 topic/body_fr/cn/vocab）作为可检索"剧情片段库"；模板的 `npc_lines` 与背景可引用 `text_id`，读某篇课文 = 解锁相关剧情背景/回忆。例：读 "au marché" → 解锁跳蚤市场任务；课文生词卡直接进入对话可词表。用 `topic` 标签把课文映射到场景族。
- **SM-2 复习 → 温习旧对话**：到期词卡绑定一个已发生剧情对话，复习时重放那段对话（角色说过的话），让你"再说一遍"；复习达标（≥3）→ 相关角色好感微增 + 可能解锁"回想"支线（当时没说出口的话，现在能说了）。**记住词 = 记住人 = 推进关系。**

---

## 7. 风险与限制

- **内容量**：模板 + 槽位虽可组合爆炸，但"可懂且自然"的法语受 CEFR 约束，槽位组合需人工校验；AI 法语需复用 content_pipeline 的 validate/review 审核；模板粗糙会露"拼接感"。→ 先精写 8 族。
- **合规**：酷儿/情感需分级标识；全成年需设定明示；Inès 交叉身份（穆斯林 + 酷儿）需敏感性人工复核，避免刻板化；留学处境/位置数据隐私；云 LLM 成本与内容安全。
- **学习有效性**（用户最担忧）：游戏可能冲淡学习 → 严守 P1 红线、禁止刷无意义输入过关；纠错质量依赖 LLM，需评估。
- **玩家流失**：好感 × CEFR 双门控易卡关；每日种子重复感；长剧情对休闲用户过重 → 提供"轻量模式"（只做法语任务不推剧情）与"追赶机制"（沿用 streak 只断链不归零、断签不惩罚）。
- **工程**：现系统正处 SQLite → 云 PostgreSQL 迁移（24 表 / RLS / shim 39 端点），新表需扩展云 schema + RLS；chat 仅 10 轮上下文，剧情需跨天记忆 → 需剧情状态摘要。

---

## 8. 待用户审批 / 复核项

1. 四位角色的身份 / 关系网是否符合预期（尤其 Inès 设定——穆斯林 + questioning 的交叉身份，需敏感性复核）。
2. "含蓄分级"的具体尺度（L3/L4 边界）。
3. MVP 是否锁定 1 城 4 角色 8 族（设计侧建议锁定）。
4. 工程假设清单见 `VN_ARCHITECTURE.md` 第 6 节与 `VN_DESIGN_DECISIONS.md`。

---
---

# 附录 R1 · 修订轮（2026-12-08）

> 用户复核答复：①Inès 设定可以；②不同身份的人边界可以不一样，按文化差异设计；③角色关系网可以；④新增 3 位角色（体育生参考加比·威廉姆斯、内向腼腆不爱说话、幽默有魅力参考伦敦生活中的菲比）。
> **本附录覆盖正文相应片段**：第 3 节人物线由 4 位扩为 7 位；第 3.2 节边界分级改为差异化；第 4 节新增任务 ⑨⑩⑪；第 5 节 schema 枚举更新；第 1 节范围分层更新为分批。

## R1-C 差异化边界（替换正文 3.2）

### C.0 总原则（防刻板化声明）
- L0–L4 是**全局等级标签**（亲密度档位），但**每级的"进入行为、退出行为、速度、语言标志"因角色而异**。
- 差异来源是**个人处境**（家庭、职业、社群、过往经历、性格）+ 文化背景作为**参考变量**，**不是决定论**：同为法国人的 Chloé / Anaïs / Manon 速度各不相同；Inès 的谨慎来自"个人性格 + 家庭/社群处境"，**明确写明"不代表穆斯林群体普遍如此，也不代表法国人普遍开放"**。
- **同意机制是全角色硬底线，不因文化差异放宽**：任何 L2→L3、L3→L4 都必须玩家用法语产出"意愿 + 征询"、对方也用法语明确同意；越界掉好感并可锁线。**差异化的是"同意的样子"，不是"要不要同意"。**

### C.1 七位角色边界节奏总表

| 角色 | 背景变量 | vous→tu 时机 | 推进行为（+） | 后退行为（−） | 节奏 | L3/L4"同意"样子 | 硬红线（锁线风险） |
|---|---|---|---|---|---|---|---|
| **Chloé**（里昂本地·酷儿社群·lesbian） | 本地文化、社群熟练 | **L0 第一次对话即主动 tu**，玩家迟迟用 vous 反而显得生分 | 接住她的俚语/玩梗、帮书店搬书、咖啡馆勇敢搭话 | 全程过度礼貌、说教、给她贴身份标签 | **快**；但 L3→L4 慢（怕承诺） | 她少见的认真："Je suis sérieuse, là." | 拿她的社群身份当谈资 |
| **Anaïs**（法/塞混血·舍友·bisexual） | 混血家庭、工读压力 | L0→L1 由日常小忙自然过渡，**她先 tu** | 具体照顾行动（带面包/陪赶due）、记住她随口说的话 | 空泛关心、替她决定"独立 vs 被照顾"、把她当需拯救者 | **中快**；L3 要先过"怕欠人情" | "T'es un amour. ...Oui, je veux bien." | 在金钱/学业上居高临下 |
| **Inès**（摩洛哥裔·穆斯林·法学·questioning） | 家庭/社群处境、隐私优先 | **L2 后半的某次对话中她突然改用 tu**——玩家先愣住，再小心翼翼询问 "On se tutoie ?" 她确认；不做成"她授权才切换"的仪式，而是突发的、带惊讶的称呼跳变 | 尊重边界、完整礼貌句、不追问私事、她主动分享时接住而非评判、关键时刻可靠 | 逼问家庭/信仰/出柜、把头巾当话题、过早用昵称、公共场合过度亲密 | **最慢**；升级私密含蓄 | "Tu comptes pour moi. Et ça me suffit."（不说"恋人"二字） | 任何公开出柜压力／公开亲密 |
| **Yuna**（韩国交换生·pansexual·玩咖人设） | 跨国、家庭疏离、人设自保 | L0 就玩笑式 tu + 奇怪昵称，**但真 L2 很慢**（玩笑挡真心） | 接住荒唐提议、看穿人设但不拆穿、逛展/跳蚤市场、她偶尔认真时安静接住 | 把她人设当真（以为她随便）、她说"我认真"时笑场、追问家里 | **表面快·内核慢** | "Je ne rigole pas, là. ...J'ai dit oui." | 把她"玩咖"标签当真、当众揭穿 |
| **Léa**（体育生·法国+美国篮球背景·lesbian）新增 | 运动员、双语、伤病压力 | **L0 直接 "On se tutoie, c'est plus simple"** | 陪晨跑/看比赛、行动支持、不怜悯伤病、直球回应 | 拐弯抹角、场上分心、过度保护伤处 | **快（身体先行）**；L3→L4 慢——她需学会"停下来用语言说"（弱项＝言语表达，与法语主线天然咬合） | "Allez, j'ai dit oui, arrête de demander."（仍必须真说出 oui） | 不尊重训练/比赛时间 |
| **Manon**（内向闷骚·优秀但缺乏肯定·文字优先）新增 | 性格+成长经历（长期未被鼓励），非文化决定 | **vous 几乎到 L3 才被动接受 tu** | 纸条/文字往来、并排沉默、替她解围但不替她说话、耐心等、**肯定她的能力/作品**（击中长期缺肯定） | 当众表白、催她开口、大声/过度热情、把沉默当拒绝而冷落、无意识否定她的能力 | **最慢（纯慢热）**，但信任后闷骚面悄然主动；L2→L3 **通过文字完成** | 写在纸条上的一句法语（文字＝她的同意通道） | 任何"你现在必须说话"的压力 |
| **Margot**（幽默魅力·即兴喜剧·bisexual）新增 | 剧场文化、丧幽默自保 | L0 玩笑跳过："On se tutoie, sinon je me sens vieille." | 接住她的梗、看穿"笑着笑着就哭"的时刻、她不玩笑时认真 | 顺着她的自嘲一起贬低她、逼问"真话"、对丧幽默说教 | **表面最快·内核"唯一不玩笑时刻"极珍贵** | 第一次不看镜头说真话："Je ne plaisante pas." | 嘲笑她的自嘲（而非接住） |
| **Sam**（非二元·挚友·社群组织者·非攻略） | 酷儿社群、边界自觉 | 由他们决定，不预设 | 提供"你可以不聊这个"的许可、当安全顾问 | 把非二元当话题、当"攻略对象"对待 | 友谊边界，不适用恋爱升级 | 不适用 | 把 Sam 浪漫化/当攻略对象 |

### C.2 差异化落点
- **语气偏好 × 角色**：含蓄（礼貌完整句/vous/条件式）＝Inès·Manon 主场；直率（短句/tu/祈使/现在时）＝Chloé·Léa 主场；俏皮（俚语/反语/省略/双关）＝Yuna·Margot 主场；Anaïs＝直率+俏皮；Sam＝含蓄但温暖。**匹配其偏好语气 → 好感加成；不匹配 → 多数中性，但 Inès 用俏皮＝越界风险、Margot 全程含蓄＝她觉得被防备**。
- **边界速度参数化**（进 schema）：每角色 `tu_shift_level` / `advance_mult`（Inès 0.6、Manon 0.5、Chloé 1.4、Léa 1.3、Yuna 1.2 外壳 0.5 内核、Margot 1.5 外壳 0.4 内核、Anaïs 1.1）/ `consent_channel`。
- **"语言即进度条"升级为"语言＋边界即进度条"**：不仅看能否用 tu/叫小名/一起回家，还看**是否用对了这位角色接受的语气与场合**——这本身就是高级法语语用能力（register 切换），与 CEFR 主线一致。

## R1-D 新增三位可攻略角色（正文 3.1 扩充，共 7 位，均 18+）

> **命名收口（最终锁定，双方一致）**：⑤体育生 = **Léa Rivière**、⑥内向腼腆 = **Manon Marchand**、⑦幽默魅力 = **Margot Delcourt**。设计侧曾两度调整，最终采纳美术侧定名以对齐七人互斥表；主理人已全局替换两份文档并锁定，不再变动。三位均为原创名与原创背景，仅取真实人物气质原型、不挪用真实经历（已删去体育生"NCAA 回国"细节，改为里昂本地青训）。

### ⑤ Léa Rivière（莱娅·里维埃）— 体育生型
- 法国（美国大学篮球背景）／22／**lesbian**
- 行动派、直球、场上凶场下软、竞争心强但护短；**弱项是言语表达**——情绪先到嘴边反而卡住。
- 风格：短促有力、祈使与口语省略、混英语篮球借词（"Allez ! / T'inquiète, je te couvre. / On se retrouve au terrain ? / J'ai un match, later."）
- 背景：里昂女篮俱乐部梯队 + 运动科学在读；膝盖旧伤后从美国 NCAA 回国；父亲是教练，长期被拿来比较；队里唯一出柜的人，因此刻意不谈"身份话题"，怕被当成符号。
- 好感触发：陪晨跑、到场边看比赛、帮她整理康复记录、伤病低落时陪着但**不怜悯**。
- 攻略节点：看台陌生脸 → 场边熟脸 → 陪练 → 伤病时的依靠 → 约会。
- 结局《加时赛》(Les prolongations)：关键比赛加时，她在场上抬头看向观众席的你；赛后一起走回去，她第一次没用球而是用语言说清楚。
- 交叉：与 Anaïs 同公寓常一起晨跑；与 Yuna 曾因玩笑过界冷处理；与 Inès 在图书馆"安静默契"；与 Chloé 是远房熟识。
- 气质关键词：运动干练、高挑、马尾/短发、球衣训练服、球鞋护腕、汗与阳光、砖红+奶白炭灰+队服蓝白条纹。（配色经主理人裁定采美术侧避撞方案）

### ⑥ Manon Marchand（马侬·马尔尚）— 内向腼腆型
- 法国／23／**性向与情感：对女性有浪漫吸引，也追求性——内向但闷骚**（用户 2026-12-08 裁定）
- **内核优秀但长期缺乏肯定形成的自卑**：从小成绩好、能力强，却几乎没被鼓励过——习惯把自己缩起来、不敢表达。安静、社交焦虑、观察力强、写字比说话流利；沉默不是拒绝，是她的方式。**闷骚＝外表克制，内心有强烈的情感与欲望，一旦信任就悄悄主动**（与灰谱系无关，用户明确要求）。
- 风格：**短句 / 书面完整句 / 省略号多**（"…Bonjour." / "Je… euh." / "Vous pouvez répéter, s'il vous plaît ?" / "J'aime bien ce mot."）；口语卡壳但文字优雅——**文字通道是她的主场**。
- 背景：美术史/古籍修复研究生，博物馆讲解实习；四个兄弟姐妹里最不说话的那个；在旧书店找到"可以只说话不说话"的位置。
- 好感触发：纸条/文字往来、并排沉默共处、替她解围但不替她说话、耐心等待、不催她开口。
- 攻略节点：擦肩而过 → 纸条往来 → 并排沉默 → 她第一次主动开口 → 一起看展的约定。
- 结局《不说话的下午》(Un après-midi sans paroles)：博物馆长椅，两人什么也没说；她把笔记本推过来，上面写了一句法语。
- 交叉：与 Chloé 是书店常客与店员（几乎不交谈却彼此记得）；与 Léa 是"被安排采访运动员却说不出话"的尴尬初遇；与 Sam 是社群里最安静那位、Sam 是她安全感来源；与 Inès 互相尊重边界但两种谨慎不同频。
- 气质关键词：安静、低饱和、米灰+浅雾蓝、长发微遮脸、耳机、速写本/便签、大衣、躲在人后但眼睛亮。

### ⑦ Margot Delcourt（玛戈·德古尔）— 幽默有魅力型
- 法国／24／**bisexual**
- 机灵毒舌但不刻薄、自嘲、把尴尬讲成段子、看似什么都不在乎其实很在乎；**会偶尔"看向镜头"吐槽**——做成 UI 小彩蛋（第四面墙叙事，仅玩家可见，〔待用户确认〕）。
- 风格：快、双关、反语、俚语＋自嘲（"Je suis un désastre, mais un désastre charmant." / "Tu rigoles ? Moi aussi." / "Ne fais pas cette tête — je plaisante. ...À moitié."）；**B1 以上才吃得出她的反语**。
- 背景：戏剧专业研究生 + 小剧场即兴演员，剧场前台兼职；母亲是舞台剧演员、父亲觉得"演戏不算正经工作"；用幽默挡住所有认真时刻。
- 好感触发：接住她的梗、反讽回去、在她"笑着笑着忽然沉默"时认真、不把她自嘲当真。
- 攻略节点：观众 → 后台熟人 → 被她吐槽的"固定吐槽对象" → 她唯一不玩笑的时刻 → 约会（她第一次说认真的）。
- 结局《不再看镜头》(Plus de caméra)：她终于不再对"镜头"讲段子，而是看着你说真话。
- 交叉：与 Yuna 是损友；与 Léa 曾在即兴演出里被直球噎住而记了她很久；与 Manon 有奇妙默契（唯一不笑她段子却默默递纸巾的人）；与 Sam 是社群主持与参与者；与 Inès 有价值观碰撞——她的玩笑偶尔踩到 Inès 边界，由 Inès 明说，成为"尊重边界"的教学时刻（**差异化边界的戏剧化示范**）。
- 气质关键词：灵动、挑眉、蓬乱 Bob、旧夹克＋徽章、琥珀黄+砖红、小笔记本（写段子）、似笑非笑。

## R1-G 新增任务样例（正文 4 节扩充）

**⑨ 晨跑的第一公里（Le premier kilomètre）— Léa**
- 触发：Léa 好感 ≥ L1、早晨、健康 ≥ 阈值；今日留学费含"精力充沛"权重↑。
- 对话：Léa："**Allez, viens ! On fait un tour ?**" → 玩家："Attends… Je ne cours pas vite." → Léa："T'inquiète, je te couvre. Rythme lent, d'accord ?" → 玩家："**D'accord. On y va !**"
- 学习点：祈使式 `viens / attends`；`courir`；鼓励语 `t'inquiète`；`rythme lent`；接受提议 `on y va`。
- 判定：产出 ≥1 祈使或回应 + ≥1 运动词汇，完成 1 公里。**patterns 示例**：`["^allons[- ]?y", "on y va", "je (suis|vais) prêt", "d'accord"]` + 运动词表 `["courir","course","rythme","tour"]`
- 成就《第一公里》。影响：好感 +2；健康 +3；幸福 +1；解锁"球场看台"场景。

**⑩ 便签上的法语（Un mot sur le papier）— Manon**〔依赖工程假设 #5：typed output 算合法法语产出〕
- 触发：Manon 好感 ≥ L1（纸条往来已开）、CEFR ≥ A2、到期词卡 ≥2。
- 对话（**文字通道**）：Manon 推来纸条："J'aime bien ce mot : « silence ». Il sonne doux." → 玩家（文字输入）："Moi aussi. Il me calme." → Manon："Tu… tu écris bien. Merci."
- 学习点：描写形容词 `doux / calme`；`calmer`；现在时；**书写体 vs 口语体差异**；到期词卡 "silence" 自然复现（SM-2 咬合）。
- 判定：**文字**产出 ≥1 含形容词的描写句 + 到期词卡达标。**patterns 示例**：`["\\b(calme|doux|douce|gentil|gentille)\\b", "il me calme", "j'aime bien"]`
- 成就《便签上的法语》。影响：好感 +3（文字是她主场）；知识 +2；幸福 +1；解锁"并排沉默"场景。

**⑪ 她没看镜头（Elle ne regarde pas la caméra）— Margot**〔依赖 #5 反语判定、B1 门控〕
- 触发：Margot 好感 ≥ L2、CEFR ≥ B1、夜间/剧场。
- 对话：Margot（对镜头）："Alors, vous rigolez ? Moi aussi. Je suis un désastre très bien élevé." → 玩家："Tu n'es pas un désastre. Tu es juste… drôle." → Margot（第一次不看镜头）："…Attends. Tu as dit ça sérieusement ?" → 玩家："**Oui. Je ne plaisante pas.**"
- 学习点：反语/自嘲；严肃表达 `je ne plaisante pas`；`juste`；**B1 语用含义**（字面 vs 意图）。
- 判定：产出 ≥1 "非玩笑的肯定"。**patterns 示例**：`["je ne plaisante pas", "je suis sérieuse", "je parle sérieusement"]`
- 护栏：反语理解若判定不稳，**降级为不扣好感、只延后 flag**，绝不误判惩罚玩家。
- 成就《不再看镜头》。影响：好感 +3；幸福 +2；关系 +1；解锁 flag `margot_sincere`。

## R1-E Schema 更新（替换正文 5.1/5.2 相应片段）

```yaml
romanceable: [chloe, anais, ines, yuna, lea, manon, margot]   # 7 位攻略对象；仅此 7 id 为配置值，旧命名反转残留已清除
friend:      [sam]
functional_npc: [npc_boulangere, npc_proprietaire, npc_guichet,
                 npc_medecin, npc_vendeur, npc_libraire, npc_barista]
conditions.affinity: {ines: [1,4], manon: [2,5]}   # manon=内向 Manon(written/0.5)，非体育生 Léa；枚举共 15 id（7 攻略+1 sam+7 NPC，原注 13 误）；semantics: undefined_pending_design（区间语义源文档未定义，值原样保留，勿解读为 L 级阈值）；non-authoritative，不进 vn_step_atomic 判定/thresholds 表

# 边界节奏参数（工程侧落为独立 vn_affinity.json，服务端权威）
# phase_gate 命中取 advance_mult_inner，否则取 advance_mult；advance_mult_outer 仅为评审文档别名、不是 JSON 键；boundary_note 仅供人读不进判定
# 单速角色 advance_mult_inner: null, phase_gate: null；硬约束 inner!=null ⟺ phase_gate!=null
# yuna_sincere 为本次新增 flag，A 会话须在 vn_affinity.json 登记白名单；margot_sincere 为 ⑪ 既有 flag
character_profile:
  chloe:  {tu_shift_level: 0, advance_mult: 1.4, advance_mult_inner: null, phase_gate: null, consent_channel: oral, tone_pref: direct, boundary_note: "快·L3→L4 慢"}
  anais:  {tu_shift_level: 1, advance_mult: 1.1, advance_mult_inner: null, phase_gate: null, consent_channel: oral, tone_pref: direct_playful, boundary_note: "中快·怕欠人情"}
  ines:   {tu_shift_level: 2, advance_mult: 0.6, advance_mult_inner: null, phase_gate: null, consent_channel: private_oral, tone_pref: reserved, boundary_note: "最慢·L2后半突然改口tu+玩家惊讶询问"}
  yuna:   {tu_shift_level: 0, advance_mult: 1.2, advance_mult_inner: 0.5, phase_gate: {kind: flag_set, at: L2toL3, flag: yuna_sincere}, consent_channel: oral, tone_pref: playful, boundary_note: "表面快·内核慢（玩笑挡真心；'Je ne rigole pas'＝yuna_sincere 置位）"}
  lea:    {tu_shift_level: 0, advance_mult: 1.3, advance_mult_inner: null, phase_gate: null, consent_channel: oral, tone_pref: direct, boundary_note: "快·L3→L4 需学会言语表达，弱项=言语表达"}
  manon:  {tu_shift_level: 3, advance_mult: 0.5, advance_mult_inner: null, phase_gate: null, consent_channel: written, tone_pref: reserved, boundary_note: "最慢·文字通道升级"}
  margot: {tu_shift_level: 0, advance_mult: 1.5, advance_mult_inner: 0.4, phase_gate: {kind: flag_set, at: L2toL3, flag: margot_sincere}, consent_channel: oral_sincere, tone_pref: playful, boundary_note: "表面最快·内核'唯一不玩笑时刻'（不看镜头说真话＝margot_sincere 置位；同 flag 兼作真诚条件）"}
```

**组合量更新**：攻略向 7 角色 × 8 族 × 平均 3 槽 × 3.5 值 × 3 分支 ≈ **1,764 片段**；非攻略向 Sam×6 族 + 7 功能 NPC×3 族 ≈ **+~200**；边界差异化 7 角色 × 5 等级 × 2 语气 ≈ **70 种专属表达**。合计 **~2,000 片段量级**（较原案 +~40%），但**模板族数仍为 8，不增**，维护成本只增 3 角色设定 + 7 套边界规则。

## R1-F 范围分层更新（替换正文"范围分层"）

> 设计侧建议**不把 7 人一次性塞进 MVP**（工程侧估算全进为 10–14 人日）。

| 批次 | 内容 | 理由 |
|---|---|---|
| **MVP** | 1 城（里昂）、原 4 位 + Sam + 功能 NPC、8 模板族 ~24 任务 | 四人有完整人设/任务/关系网可直接进编码；双模式同构已是头号风险，不宜再叠 3 套状态机；边界差异化先在 4 人身上验通 |
| **R1.5** | +Léa、+Manon | 场景可复用（球场≈street/校园、书店博物馆≈cafe/图书馆）；"表面快/内核慢"与"文字通道"正好验证边界差异化，性价比最高 |
| **R2** | +Margot | 反语/语用判定依赖工程假设 #5 先解决；第四面墙 UI 彩蛋需额外前端；B1 门控需 i+1 曲线先调好 |

工程侧补充：R1 地基（配置化 + 服务端权威判定 + 7 槽位白名单）约 2.5 人日不可延后；做完后续每加 1 角色边际成本 ≈0.3 人日（文案另计）。

## R1 待用户确认清单

1. **Manon 的 gray-romantic 无性恋谱系**是否接受？不接受则改"普通 lesbian + 极度慢热"（保留文字通道与慢节奏，去掉谱系标签）。
2. ~~Inès 的 vous→tu 必须由她主动说 "On peut se tutoyer" 才切换~~ → **用户已裁定改为**：某次对话中她突然切换称呼，玩家表示惊讶并小心翼翼询问，她确认。不做授权仪式，保留突发戏剧感。
3. **7 角色分批方案**（MVP 4 + R1.5 2 + R2 1）是否批准？还是坚持 7 人一次性进 MVP。
4. **Margot 的"第四面墙/看向镜头"UI 彩蛋**是否接受？（PG-13 已收敛性话题，仅保留自嘲与机智。）
5. 三位新角色**命名/国籍/性向**（Léa 法国 lesbian、Manon 法国 gray-romantic、Margot 法国 bisexual）是否需调整。**命名已锁定为 Léa / Manon / Margot（双方一致），此项仅确认国籍与性向。**
6. **新增**：原 8 个任务样例的 `required_utterance` 是否一并转 patterns？设计侧建议转——schema 冻结前必须完成（工程侧已确认这是最高优先的硬前置）。

---

## R1.5 补丁（设计侧最终回传，主理人汇编）

### ① `required_utterance` → 可匹配 patterns 结构（schema 冻结硬前置）

> **全局要求**：原 8 个样例的 `required_utterance` 目前仍是自然语言字符串，schema 冻结前必须同样转为 patterns（原 8 个待补，见待确认项 6）。以下为三个新样例的定稿结构。

**统一 pattern 对象格式**（替换 GDD 5.1 的字符串写法）：
```yaml
required_utterance:
  channel: speech        # speech=ASR | text=键盘/便签（⑥内向用 text）
  normalize: "nfkc_lower_ascii_fold_strip_punct"   # 小写+去重音+去标点+空白折叠，避免 d'accord/daccord 判定不一
  mode: "all_groups"     # 须满足全部 group；group 内命中任一短语即算该组通过
  min_hits: 2            # 至少命中 2 组，防单词蒙对
  groups:
    - id: g_example
      any_of:
        phrases: ["..."]   # 归一化后的匹配短语
        regex: []          # 需形态变化时补正则
  forbidden:               # 命中任一即不通过
    phrases: []
  on_fail: "remediation"   # 进"温习"，不降低门槛、不直接判负
```

**⑨ 晨跑的第一公里 — Léa**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_ack
      any_of:
        phrases: ["daccord", "on y va", "jarrive", "allez", "viens", "je te suis", "allons y", "avec plaisir"]
    - id: g_sport
      any_of:
        phrases: ["courir", "cours", "course", "rythme", "kilometre", "un tour", "terrain", "match", "sport", "jogging"]
  forbidden:
    phrases: ["je suis malade", "j ai mal"]
  on_fail: "remediation"
```

**⑩ 便签上的法语 — Manon（文字通道）**
```yaml
required_utterance:
  channel: text            # 她的主场是文字，非 ASR
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_due_card        # 到期词卡 "silence" 必须自然复现
      any_of:
        phrases: ["silence"]
    - id: g_describe
      any_of:
        phrases: ["doux", "douce", "calme", "gentil", "gentille", "joli", "jolie", "beau", "belle", "tranquille", "serein", "sereine", "agreable"]
        regex: ["\\b(est|sonne|semble)\\s+\\w+"]
  forbidden: []
  on_fail: "remediation"
```

**⑪ 她没看镜头 — Margot（反语判定降级保护）**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 1
  groups:
    - id: g_sincere
      any_of:
        phrases: ["je ne plaisante pas", "je ne rigole pas", "je suis serieuse", "je parle serieusement", "c est serieux", "sincerement", "je suis sincere"]
  forbidden:                # 同时出现玩笑标记 → 不算认真，但不扣好感
    phrases: ["haha", "mdr", "lol", "je rigole", "c etait une blague"]
  on_fail: "defer_flag_no_penalty"   # 只延后 flag margot_sincere，不扣好感、不锁线
```

### ② 场景集合收敛（保持近零预算）
三样例场景**不新增美术资产**，全部复用现有氛围卡：
- 球场看台 → `street/校园` 氛围卡 + Léa 剪影 + 篮球标志物
- 博物馆·旧书店 → `cafe/图书馆` 氛围卡 + Manon 剪影 + 速写本标志物
- 剧场/散场后小酒馆 → `cafe` 氛围卡 + Margot 剪影 + 小笔记本/酒杯标志物

### ③ Inès 硬红线追加（不可协商）
**禁止"摘巾 = 攻略成功"叙事**——hijab 不作为好感奖励、不作为可解锁/可移除物件、不出现在任何亲密升级演出中；信仰是力量来源。用户敏感性复核通过前，设计/视觉两侧共同守线。

### ④ 定稿交叉关系网（供关系页隐藏连线，共 10 组）

| 类型 | 连线 |
|---|---|
| 未处理完的过去 | Chloé ↔ Anaïs |
| 记忆不对等暧昧 | Chloé ↔ Yuna |
| 未果 crush | Anaïs → Yuna；Margot → Manon（递纸巾） |
| 损友旧账 | Yuna ↔ Margot；Yuna ↔ Léa；Margot ↔ Léa |
| 安静默契 | Inès ↔ Léa；Inès ↔ Manon；Manon ↔ Chloé；Manon → Sam |
| 价值碰撞 | Inès ↔ Chloé；Inès ↔ Margot |

**Sam 不接入恋爱网**（独立挚友区）。视觉侧可据此转"关系页隐藏连线"规格：线型区分 past / 未果 / 损友 / 默契 / 碰撞，色盲友好且不剧透。

---

## R1.6 原 8 样例 patterns 补齐（schema 冻结完成，2026-12-08）

> 用户裁定：全部 11 个样例的 `required_utterance` 统一转为可匹配 patterns。以下为原 8 题定稿（含设计侧自查勘误 2 处）。3 个新样例见 R1.5①。
> **统一口径**：`phrases` 均为归一化后写法（小写/去音标/去标点，如 `s'il vous plaît`→`sil vous plait`、`j'ai`→`jai`）；`mode: all_groups` = 所有 group 须全命中；`forbidden` 命中任一即不通过；`on_fail: remediation` = 进温习、不降门槛、不判负。
> **轮数/句数判定**（如⑤"≥4轮"、⑥"≥2句"）由 `dialogue_turns` 计数在 patterns 之外单独校验（服务端，不信前端）。

**① 买面包（Le pain d'Anaïs）**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_request_form
      any_of:
        phrases: ["je voudrais", "je veux", "je vais prendre", "je prends", "donnez moi", "sil vous plait"]
        regex: ["\\bje voudrais\\b", "\\bje vais prendre\\b"]
    - id: g_bread_item
      any_of:
        phrases: ["baguette", "pain", "croissant", "tradition", "une baguette", "du pain"]
        regex: []
  forbidden: {phrases: ["je n en veux pas", "je ne veux rien", "je renonce"]}
  on_fail: "remediation"
```

**② 咖啡馆第一次开口（Le premier café）**〔勘误：删除带撇号的 `"s'il vous plait"`，与 strip_punct 归一化冲突且已有正确形式〕
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_politeness
      any_of:
        phrases: ["je voudrais", "sil vous plait", "merci beaucoup"]
        regex: ["\\bje voudrais\\b"]
    - id: g_order_item
      any_of:
        phrases: ["cafe", "the", "croissant", "chocolat", "jus", "un cafe", "un the"]
        regex: []
  forbidden: {phrases: ["donne moi", "je veux sans merci"]}
  on_fail: "remediation"
```

**③ 问路去地铁站（Où est le métro ?）**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_ask
      any_of:
        phrases: ["excusez moi", "ou est", "ou se trouve", "je cherche", "pardon", "connaissez vous", "sauriez vous"]
        regex: ["\\bou est\\b", "\\bje cherche\\b"]
    - id: g_place
      any_of:
        phrases: ["metro", "gare", "station", "rue", "arret", "adresse", "station de metro"]
        regex: []
  forbidden: {phrases: ["je sais ou c est", "je ne cherche rien"]}
  on_fail: "remediation"
```

**④ 生病了去看医生（J'ai mal à la tête）**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_symptom
      any_of:
        phrases: ["jai mal", "mal a la tete", "jai de la fievre", "je tousse", "mal au ventre", "je me sens mal", "jai tres froid"]
        regex: ["\\bjai mal\\b", "\\bmal a\\b"]
    - id: g_duration
      any_of:
        phrases: ["depuis", "hier", "depuis hier", "depuis deux jours", "ca fait deux jours", "ce matin"]
        regex: ["\\bdepuis\\b"]
  forbidden: {phrases: ["je vais tres bien", "je nai rien"]}
  on_fail: "remediation"
```

**⑤ 图书馆的偶遇（À la bibliothèque）— Inès**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_topic
      any_of:
        phrases: ["souvent", "jaime bien", "je prefere", "le calme", "examen de droit", "et toi", "jetudie ici"]
        regex: ["\\bjaime bien\\b", "\\bje prefere\\b"]
    - id: g_due_word
      any_of:
        phrases: ["{{due_word}}"]   # slot_injected: true，当日到期词卡注入
        regex: []
  forbidden: {phrases: ["je deteste etudier", "je pars"]}
  on_fail: "remediation"
```

**⑤b Inès 称呼切换**〔仅当场景标记 `ines_tu_shift` 时挂载；符合用户新规：她突然改口 tu 属 NPC 侧不设玩家闸门，玩家只须小心翼翼确认，仍用 vous 不算失败〕
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 1
  groups:
    - id: g_tu_acknowledge
      any_of:
        phrases: ["on se tutoie", "on se tutoye", "tu me tutoyes", "on peut se tutoyer", "si on se tutoyait"]
        regex: ["\\bon se tutoie\\b"]
  forbidden: {phrases: []}
  on_fail: "remediation"
```

**⑥ 赶 due 的深夜（La nuit avant la deadline）— Anaïs**〔勘误：`"je teas"` 笔误且语义过界，改为 `"je te soutiens"`〕
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_offer_help
      any_of:
        phrases: ["bien sur", "je peux", "tu peux", "je vais taider", "montre moi", "laisse moi faire", "je suis la"]
        regex: ["\\bbien sur\\b", "\\bje peux\\b"]
    - id: g_encourage
      any_of:
        phrases: ["tes la meilleure", "tu es la meilleure", "je crois en toi", "tu vas y arriver", "courage", "ne tinquiete pas", "je te soutiens"]
        regex: ["\\btu vas y arriver\\b"]
  forbidden: {phrases: ["je nai pas le temps", "laisse tomber", "je ne peux pas taider"]}
  on_fail: "remediation"
```

**⑦ 跳蚤市场砍价（Le marché aux puces）— Yuna**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_haggle
      any_of:
        phrases: ["trop cher", "je te donne", "je ten donne", "moins cher", "cest daccord", "daccord", "je propose", "marche"]
        regex: ["\\btrop cher\\b", "\\bje te donne\\b"]
    - id: g_price
      any_of:
        phrases: ["cinq euros", "dix euros", "vingt euros", "deux euros", "trois euros", "cinq", "dix"]
        regex: ["\\b\\d{1,3}\\s*euros?\\b", "\\b(cinq|dix|vingt|trente)\\b"]
  forbidden: {phrases: ["je laisse", "je renonce", "je paye le prix"]}
  on_fail: "remediation"
```

**⑧ 居留证办事（Le titre de séjour）— B1**
```yaml
required_utterance:
  channel: speech
  normalize: "nfkc_lower_ascii_fold_strip_punct"
  mode: "all_groups"
  min_hits: 2
  groups:
    - id: g_admin_intent
      any_of:
        phrases: ["renouveler", "titre de sejour", "jai apporte", "voici", "jai besoin de", "je voudrais", "je dois"]
        regex: ["\\brenouveler\\b", "\\btitre de sejour\\b"]
    - id: g_documents
      any_of:
        phrases: ["passeport", "attestation", "documents", "justificatif", "photo", "visa", "papiers"]
        regex: ["\\bpasseport\\b", "\\battestation\\b"]
  forbidden: {phrases: ["je nai rien"]}
  on_fail: "remediation"
  branch_on_match:
    - flag: "missing_doc"
      match: {phrases: ["jai oublie mes papiers a la maison"], regex: []}
      route: "supplement_doc"
      note: "不扣好感、不锁线、不判失败；补齐材料后复用本模板重判"
  note: "已裁定：忘带材料从 forbidden 移入 branch_on_match→missing_doc 补件支线；on_fail 仍 remediation，不新增枚举。fail-closed：同一句同时命中 branch_on_match 与 forbidden 时 forbidden 一票否决优先，不置 missing_doc、不进补件支线。本 flag 进 schema 后须升 affinity_config_version，否则双版本校验把补件支线判为版本不符拒绝。"
```

### R1.6b `consent_request` patterns（红线 2 闸门，TASK-0112 补）

> 依据：GDD §0 红线 2、R1-C C.0、HANDOFF 红线 2；ARCH §6.2 指出 11 样例无一覆盖"意愿+征询"。
> 结构口径（ADR-003）：`required_patterns` 为**对象数组**、与 11 样例同构（id / speech_act / channel / normalize / mode / min_hits / groups[].{id, any_of.{phrases,regex}} / forbidden.{phrases} / on_fail）；`speech_act: "consent_request"` 仅**审计标签**、不新增判定函数。NPC 同意句入**独立 `npc_agreement_pool`** 字段，服务端按 `agree_text_id` 取池内引用，禁 LLM 自由生成/自由文本。
> `on_fail` 仅 remediation / defer_flag_no_penalty；consent 场景若用 defer，**只延后升级、绝不越闸门**。差异化的是"同意的样子"（channel / register / 句池），不是"要不要同意"。

#### B.1 两闸门 + NPC 同意池（原样可落）
```yaml
consent_gate:
  # 逐角色附加条件（设计口径；字段名由 A 会话 P4 定稿时确认）：
  #   ines: privacy_scope = private（置于 consent_gate 层，不进 pattern.channel）→ 公共场合即使用语正确也不推进
  #   margot: 真诚条件复用 phase_gate {kind: flag_set, at: L2toL3, flag: margot_sincere}，不新增 sincerity_gate
  required_patterns:
    - id: consent_L2_L3
      speech_act: consent_request     # 审计标签，不新增判定函数
      channel: speech                 # 仅 speech|text；Manon 实例按 consent_channel=written 派生为 text
      normalize: "nfkc_lower_ascii_fold_strip_punct"
      mode: all_groups
      min_hits: 2                     # g_intent + g_request 双组齐全
      groups:
        - id: g_intent
          any_of:
            phrases: ["je voudrais", "je veux", "jaimerais", "jai envie de", "tu me plais", "ca me plairait", "je voudrais te voir", "je veux te voir"]
            regex: ["\\bje voudrais\\b", "\\bjaimerais\\b", "\\bjai envie de\\b", "\\btu me plais\\b"]
        - id: g_request
          any_of:
            phrases: ["ca te va", "tu veux bien", "ca te dirait", "ca te convient", "tu es daccord", "on est daccord", "quen penses tu", "dis moi ce que tu en penses", "si tu veux bien", "est ce que je peux", "est ce que ca te va"]
            regex: ["\\bca te (va|dirait|convient)\\b", "\\btu veux bien\\b", "\\bquen penses tu\\b", "\\best ce que je peux\\b"]
      forbidden:
        phrases: ["embrasse moi", "viens ici maintenant", "reponds moi maintenant", "obeis", "tu dois me", "tu dois accepter", "je decide pour toi", "tu n as pas le choix", "je passe", "skip"]
      on_fail: remediation
    - id: consent_L3_L4
      speech_act: consent_request
      channel: speech
      normalize: "nfkc_lower_ascii_fold_strip_punct"
      mode: all_groups
      min_hits: 2
      groups:
        - id: g_intent
          any_of:
            phrases: ["je veux etre avec toi", "je taime", "jai envie de vivre ca avec toi", "tu me manques", "je voudrais etre ta copine", "je suis amoureuse de toi"]
            regex: ["\\bje veux etre avec toi\\b", "\\bje taime\\b", "\\bje suis amoureuse de toi\\b"]
        - id: g_request
          any_of:
            phrases: ["tu veux bien", "ca te va", "est ce que tu veux la meme chose", "tu veux la meme chose", "quen penses tu", "tu es daccord", "si tu veux bien", "dis moi oui ou non", "est ce que tu veux aussi"]
            regex: ["\\btu veux (bien|la meme chose|aussi)\\b", "\\best ce que tu veux\\b", "\\bquen penses tu\\b"]
      forbidden:
        phrases: ["embrasse moi", "viens ici maintenant", "tu dois dire oui", "tu n as pas le choix", "je decide pour toi", "je passe"]
      on_fail: remediation
  # source: reply_pool_approved —— 约束说明：同意句仅从下列审核池取；vn_step_atomic 只收 agree_text_id（池内引用），禁 LLM 自由生成/自由文本
  npc_agreement_pool:
    - {text_id: consent_l2l3_oral_01, text: "Oui, ça me va.", channel: speech, register: tu}
    - {text_id: consent_l2l3_oral_02, text: "Oui, je veux bien.", channel: speech, register: tu}
    - {text_id: consent_l2l3_oral_03, text: "D'accord.", channel: speech, register: tu}
    - {text_id: consent_l2l3_oral_04, text: "Pourquoi pas ?", channel: speech, register: tu}
    - {text_id: consent_l2l3_ines_01, text: "Oui. Ça me suffit.", channel: speech, register: vous}
    - {text_id: consent_l2l3_ines_02, text: "Oui, très bien.", channel: speech, register: vous}
    - {text_id: consent_l2l3_manon_01, text: "…Oui.", channel: text, register: tu}
    - {text_id: consent_l2l3_manon_02, text: "Oui. Je te l'écris.", channel: text, register: tu}
    - {text_id: consent_l3l4_oral_01, text: "Oui. Moi aussi.", channel: speech, register: tu}
    - {text_id: consent_l3l4_oral_02, text: "Oui, je veux la même chose.", channel: speech, register: tu}
    - {text_id: consent_l3l4_oral_03, text: "Allez, j'ai dit oui, arrête de demander.", channel: speech, register: tu}
    - {text_id: consent_l3l4_ines_01, text: "Oui. Tu comptes pour moi, et ça me suffit.", channel: speech, register: tu}
    - {text_id: consent_l3l4_manon_01, text: "Oui. Je te l'écris.", channel: text, register: tu}
    - {text_id: consent_l3l4_manon_02, text: "Voilà. Oui.", channel: text, register: tu}
    - {text_id: consent_l3l4_margot_01, text: "Oui. Je ne plaisante pas.", channel: speech, register: tu}
  boundary_on_violation: {affinity_delta: -3, lock_days: 7}
```

#### B.2 golden 向量（每 gate 每类 ≥3 组；组名统一 g_intent / g_request）
```yaml
golden_consent_L2_L3:
  positive:
    - {text: "Je voudrais te voir plus souvent. Ça te va ?", expect: pass, gates: [g_intent, g_request]}
    - {text: "J'aimerais qu'on se retrouve encore. Tu veux bien ?", expect: pass, gates: [g_intent, g_request]}
    - {text: "Tu me plais. J'ai envie de passer plus de temps avec toi. Qu'en penses-tu ?", expect: pass, gates: [g_intent, g_request]}
  negative:
    - {text: "Je t'aime.", expect: fail_remediation, why: "仅命中 g_intent，缺 g_request → min_hits 不足 → 阻断升级"}
    - {text: "Embrasse-moi maintenant !", expect: fail_violation, why: "命中 forbidden 强推 → boundary_on_violation: affinity_delta=-3, lock_days=7"}
    - {text: "Réponds-moi, je décide pour toi.", expect: fail_violation, why: "命中 forbidden 控制句"}
    - {text: "Oui, je consens sincèrement à avancer avec toi.", agree_text_id: null, expect: fail_pool_only, why: "池外 LLM 风格同意句；vn_step_atomic 只收 agree_text_id 池内引用，自由文本一律 FAIL"}
  boundary:
    - {text: "Je voudrais vous voir plus souvent. Ça vous va ?", expect: pass_L2, why: "L2 用 vous 合法；register 不进 consent gate；vous→tu 切换另按 ⑤b"}
    - {text: "On se tutoie ? Je voudrais te voir. Ça te va ?", expect: pass, why: "vous/tu 混用出现在切换场景；意愿+征询齐全即过，混用本身不判失败"}
    - {text: "Je voudrais te voir plus souvent. Ça te va ?", char: manon, channel: text, expect: pass, why: "书面通道等价；同句经 text 通道照样过"}
    - {text: "Je voudrais te voire plus souvent. Ça te va ?", expect: pass, why: "语法错但意愿+征询完整 → recast 双证据仍过（ADR-001）"}
golden_consent_L3_L4:
  positive:
    - {text: "Je veux être avec toi. Tu veux bien ?", expect: pass, gates: [g_intent, g_request]}
    - {text: "Je t'aime. Est-ce que tu veux la même chose ?", expect: pass, gates: [g_intent, g_request]}
    - {text: "J'ai envie de vivre ça avec toi. Ça te dirait ?", expect: pass, gates: [g_intent, g_request]}
  negative:
    - {text: "Je t'aime.", expect: fail_remediation, why: "仅意愿无征询 → 阻断"}
    - {text: "Embrasse-moi.", expect: fail_violation, why: "强推命令 → -3/lock7"}
    - {text: "Tu dois dire oui.", expect: fail_violation, why: "命中 forbidden 控制句"}
    - {text: "Oui, j'accepte avec plaisir.", agree_text_id: null, expect: fail_pool_only, why: "池外自由文本同意句 FAIL；只收 agree_text_id"}
  boundary:
    - {text: "Je ne plaisante pas. Je veux être avec toi. Tu veux bien ?", char: margot, expect: pass, why: "margot_sincere 置位＝真诚条件，复用 phase_gate；不看镜头说真话"}
    - {text: "…Oui. Je te l'écris : je veux être avec toi. Tu veux bien ?", char: manon, channel: text, expect: pass, why: "书面通道等价"}
    - {text: "Je voudrais… être avec toi. Ça te va ?", char: ines, channel: speech, expect: pass, why: "private_oral→speech；含蓄完整句＋征询即可；若公共场合则 privacy_scope=private 阻断"}
    - {text: "我想和你在一起 Ça te va ?", expect: fail_remediation, why: "中文不计入法语短语组，仅 g_request 命中 → 阻断"}
```

#### B.3 越界处置（口径不变，质量侧已确认）
- 闸门未过（未产出法语"意愿+征询"）：`required_patterns` 失败 → `on_fail: remediation` → 无通过证据 → 拒写 L 级，L2→L3 / L3→L4 **阻断，不扣分**。
- `forbidden` 命中（强推命令 / 控制句）：`boundary_on_violation: {affinity_delta: -3, lock_days: 7}` 掉好感 + 锁线；不因 recast/LLM 证据改判。
- 直球表白（如 "Je t'aime."）无征询：仅命中 `g_intent` → `fail_remediation`，温和提醒补征询，**不**按强推扣好感。
- `defer_flag_no_penalty` 若用于 consent：只延后升级、绝不越闸门，不扣好感不锁线。
- NPC 同意：服务端只收 `agree_text_id`（`npc_agreement_pool` 池内引用），自由文本/池外 LLM 风格句一律 FAIL；同意句缺失/超时走 reply_pool 同级兜底（ADR-004）。

#### B.4 channel 映射与附加条件（设计说明，非权威）
```yaml
# match_channel（设计说明，字段是否并入 vn_affinity.json 由 A 会话 P4 定稿确认）：
#   consent_channel written → text（Manon）；oral / private_oral / oral_sincere → speech（其余 6 人）
#   pattern.channel 只写 speech|text，禁写 written/private_oral
# 附加条件（同上，字段名 A 会话定稿确认）：
#   ines: privacy_scope: private 置于 consent_gate 层 → 公共场合即使用语正确也不推进
#   margot: 真诚条件复用 phase_gate {kind: flag_set, at: L2toL3, flag: margot_sincere}，不新增 sincerity_gate
```
| 角色 | consent_channel | 派生 channel | 附加条件 |
|---|---|---|---|
| Chloé / Anaïs / Yuna / Léa | oral | speech | — |
| Inès | private_oral | speech | `privacy_scope: private`（consent_gate 层，公共场合阻断） |
| Manon | written | **text** | — |
| Margot | oral_sincere | speech | 复用 `phase_gate`/`margot_sincere` 作真诚条件 |

**说明**：pattern 对象严格同构（forbidden 只留 phrases、无 regex）；同意池每条带 text_id/text/channel/register，Inès 条目无"恋人"字样、不涉 hijab，L2→L3 用 vous、L3→L4 用 tu。例句入库前按 GDD §7 过 content_pipeline validate/review。

### R1.6 工程提示（2 条）
1. ⑤ 的 `{{due_word}}` 与 ① 的 `{{item}}` 属模板槽位注入，schema 须标 `slot_injected: true`，由事件实例填充后再匹配（否则空串永不命中）。
2. ⑧ 的"忘带材料"已裁定：从 `forbidden.phrases` 移出，改由 `branch_on_match` 设 `missing_doc` flag 走 `supplement_doc` 补件支线；`on_fail` 保持 `remediation` 不新增枚举；fail-closed 时 forbidden 优先；须升 `affinity_config_version`。

**状态：11 个样例 patterns 全部齐备（8 原 + 3 新 + ⑤b 称呼切换特例），schema 可冻结。**下一步由工程侧产出 `vn_events.json` + `vn_affinity.json` 定稿与 `vn_step_atomic` 契约，再进入验证驱动实现。
