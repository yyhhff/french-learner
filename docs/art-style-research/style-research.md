# 「呀呀法语」剧情模式美术风格调研（TASK-0142）

| 项目 | 内容 |
|---|---|
| 任务 | TASK-0142（优先级：高）· 美术风格调研，非实现 |
| 执行 | 林绘澄（art-director）／鹏城信息AI专家游戏开发工作室 |
| 日期 | 2026-12-11 |
| 用途 | 供用户拍板「剧情模式」（视觉小说式分支剧情，7 名可攻略角色）的美术方向 |
| 重要声明 | **本轮不使用 AI 生图，不下载样图入项目，不修改任何产品代码。** 所有 URL 仅作公开风格参考，不构成素材授权，不得作为产品资产落地。 |

---

## 0. 调研方法与可信度说明

1. **广泛检索**：通过 WebSearch 检索视觉小说、二次元角色游戏、叙事冒险、手绘绘本游戏、扁平图形叙事、像素叙事游戏的代表作品与公开素材来源。
2. **来源收敛**：样图优先取三类公开来源——① Steam 商店官方截图/主视觉（CDN 直链，来自商店页登记资源）；② Wikimedia Commons（附带明确 CC 授权与作者元数据）；③ 开发者/发行商官网。
3. **逐条核验**：本文列出的 **15 个样图 URL 于 2026-12-11 逐条 curl 校验，响应均为 `200` 且 `Content-Type` 为 `image/jpeg` 或 `image/png`**。核验仅读取 HTTP 头/丢弃响应体，未在项目中保存任何图片。
4. **风险提示**：Steam CDN 直链在极少数地区/时段可能受网络策略影响；文末为每个来源给出商店页回退地址。若用户后续需要正式采买素材，须另行取得书面授权。

---

## 1. 五种流派总览

| 编号 | 流派 | 专业简称 | 代表游戏 | 一句话视觉印象 |
|---|---|---|---|---|
| A | 日系赛璐璐 / 线稿平涂 | Cel-shaded Anime VN | 《Summer Pockets》《CLANNAD》《Doki Doki Literature Club!》 | 清晰线稿 + 分层平涂，立绘表情可量产，最像"游戏" |
| B | 厚涂概念插画 | Painterly Concept Art | 《Hades》《Bastion》《Transistor》 | 笔触与光影塑造体积，视觉冲击强，气质偏成熟 |
| C | 欧陆手绘水彩绘本 | European Watercolour Storybook | 《GRIS》《Dordogne》《Child of Light》 | 水彩晕染、柔边、低饱和，温柔叙事感极强 |
| D | 扁平矢量 / 图形拼贴 | Flat Vector & Graphic Collage | 《Reigns》《Kentucky Route Zero》 | 几何剪影、无渐变或极少渐变，UI 与画面高度一体 |
| E | 像素叙事 | Pixel Narrative | 《VA-11 Hall-A》《Celeste》《Undertale》 | 低分辨率色块，符号化角色，复古游戏语汇明确 |

---

## 2. 逐流派专业拆解

### A. 日系赛璐璐 / 线稿平涂（Cel-shaded Anime VN）

**代表游戏**：《Summer Pockets》（VisualArts/Key）、《CLANNAD》（VisualArts/Key）、《Doki Doki Literature Club!》（Team Salvato）

#### 公开样图

| # | 样图 URL | 来源 | 版权 / 使用声明 |
|---|---|---|---|
| A1 | https://cdn.cloudflare.steamstatic.com/steam/apps/897220/ss_fe132f9d90df8fdfa85092565b71f9e5cde2220f.1920x1080.jpg | Steam 商店官方截图（Summer Pockets） | © VISUAL ARTS/Key。版权所有，**仅作风格参考，不得复用**。回退：https://store.steampowered.com/app/897220/Summer_Pockets/ |
| A2 | https://cdn.cloudflare.steamstatic.com/steam/apps/897220/ss_9ef478c0c92da6690a007c22404a2729650496c7.1920x1080.jpg | Steam 商店官方截图（Summer Pockets，事件 CG 风格） | 同上。 |
| A3 | https://cdn.cloudflare.steamstatic.com/steam/apps/698780/ss_34bca0d2db214a00dc0d02d006ae7f86506e3157.1920x1080.jpg | Steam 商店官方截图（DDLC） | © Team Salvato。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/698780/ |

#### 专业维度拆解

| 维度 | 分析 |
|---|---|
| 线条语言 | 明确线稿为主，主轮廓线粗细有变化（头发/衣褶重线，五官细线）；线稿闭合、便于分层上色。 |
| 上色方式 | 赛璐璐平涂：2–3 阶色块 + 少量高光；阴影形状经过设计而非物理写实。事件 CG 会局部加入柔和渐变。 |
| 光影处理 | 装饰性光影，服务情绪而非物理准确；逆光、夕阳、窗光是常用情绪开关。 |
| 色彩体系 | 高识别度角色专属色（发色/瞳色/服装主色各一），背景与角色明度分离保证可读性。 |
| 角色设计语言 | 6–7 头身，五官大而符号化；靠发型轮廓、头饰、制服细节、配色区分角色；表情包（喜/羞/怒/惊/低落）是产业标准交付件。 |
| 背景与景深 | 背景为精细绘制的独立图层，常见"背景虚化 + 立绘锐利"的浅景深处理；立绘与背景分层使对话构图稳定。 |
| UI 融合度 | 对话框与角色层分离，UI 不侵入画面；优点是可读性高，缺点是 UI 容易显得"贴上去"，需专门做框体美术语言。 |

**优势**：类型语法最成熟，7 名角色差异化成本最低（轮廓/配色/表情即可区分）；玩家一看即识别为"视觉小说/恋爱剧情"。
**短板**：若直接照搬日系萌系符号，容易与"法语学习、温柔进步"的品牌调性错位；表情件数量随角色线性膨胀。

---

### B. 厚涂概念插画（Painterly Concept Art）

**代表游戏**：《Hades》《Bastion》《Transistor》（Supergiant Games）

#### 公开样图

| # | 样图 URL | 来源 | 版权 / 使用声明 |
|---|---|---|---|
| B1 | https://cdn.cloudflare.steamstatic.com/steam/apps/1145360/header.jpg | Steam 商店官方主视觉（Hades） | © Supergiant Games。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/1145360/Hades/ |
| B2 | https://cdn.cloudflare.steamstatic.com/steam/apps/107100/ss_d158b1b4ece3a362c7d8acc6168ad14de00e64ba.1920x1080.jpg | Steam 商店官方截图（Bastion） | © Supergiant Games。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/107100/ |
| B3 | https://cdn.cloudflare.steamstatic.com/steam/apps/237930/header.jpg | Steam 商店官方主视觉（Transistor） | © Supergiant Games。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/237930/ |

#### 专业维度拆解

| 维度 | 分析 |
|---|---|
| 线条语言 | 弱线稿或无线稿，形体靠色块边界与笔触收边；轮廓常被环境光打断。 |
| 上色方式 | 厚涂：多层叠色、保留笔触肌理，皮肤/布料/金属分层明显。 |
| 光影处理 | 强戏剧性主光（火光、霓虹、逆光），明暗对比大，体积感强。 |
| 色彩体系 | 局部高饱和撞色 + 大面积暗部压色，色彩承担情绪叙事（如 Hades 的红/金/紫）。 |
| 角色设计语言 | 偏成人比例（7–8 头身），五官写实化、轮廓夸张；角色靠剪影和材质识别，表情幅度不如赛璐璐丰富。 |
| 背景与景深 | 背景与角色同为厚涂绘制，空气透视与光雾统一，景深靠明暗与笔触疏密拉开。 |
| UI 融合度 | 常把 UI 做成画面内的"道具/铭牌"，融合度高但需要专门美术设计，复用性差。 |

**优势**：首屏冲击力最强，适合做商店页主视觉与宣传图。
**短板**：立绘表情/姿势的边际绘制成本最高；高对比暗调与"温柔学习"冲突；7 角色保持一致画风高度依赖单一画师。

---

### C. 欧陆手绘水彩绘本（European Watercolour Storybook）

**代表游戏**：《GRIS》（Nomada Studio）、《Dordogne》（Umanimation / Focus）、《Child of Light》（Ubisoft Montréal）

#### 公开样图

| # | 样图 URL | 来源 | 版权 / 使用声明 |
|---|---|---|---|
| C1 | https://cdn.cloudflare.steamstatic.com/steam/apps/683320/ss_62883bfa8a341db3f9c5c03768f5c14f938fe8fc.1920x1080.jpg | Steam 商店官方截图（GRIS） | © 2018 Nomada Studio, All Rights Reserved。**仅作风格参考**。回退：https://store.steampowered.com/app/683320/ |
| C2 | https://cdn.cloudflare.steamstatic.com/steam/apps/1272840/ss_0d2bac05234a73ac1cc9dbcbee31e6774e8846df.1920x1080.jpg | Steam 商店官方截图（Dordogne） | © 2022 Umanimation / Focus Entertainment。**仅作风格参考**。回退：https://store.steampowered.com/app/1272840/ |
| C3 | https://cdn.cloudflare.steamstatic.com/steam/apps/256290/header.jpg | Steam 商店官方主视觉（Child of Light） | © 2014 Ubisoft Entertainment。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/256290/ |

#### 专业维度拆解

| 维度 | 分析 |
|---|---|
| 线条语言 | 墨线/铅笔线若隐若现，大量柔边与纸纹；轮廓不追求闭合。 |
| 上色方式 | 水彩晕染 + 叠色，颜料堆积、水痕与纸纹是风格本体；几乎不用赛璐璐硬边。 |
| 光影处理 | 漫射光为主，阴影是"颜色的温度差"而非硬边投影；高光靠留白。 |
| 色彩体系 | 低饱和、邻近色主导；常以单一主色贯穿章节，用色彩变化叙事（GRIS 的灰→蓝→金）。 |
| 角色设计语言 | 角色常被当作"画中人物"：剪影优雅、五官简化，表情精度低于日系立绘；服装与姿态承载性格。 |
| 背景与景深 | 背景是主角，景深柔和、空气感强；角色与背景容易"融在一起"，对话构图需额外压暗/描边处理。 |
| UI 融合度 | UI 若做成纸页/手账/水彩标签可高度融合；若用标准白底卡片会严重割裂。 |

**优势**：与"法语学习 + 温柔进步"调性天然契合；《Dordogne》本身就是法国乡土题材，文化亲近度极高。
**短板**：角色表情与动作幅度受限，7 人差异化难靠面部完成；全水彩立绘量产与维护成本高，且容易"美但不像游戏"。

---

### D. 扁平矢量 / 图形拼贴（Flat Vector & Graphic Collage）

**代表游戏**：《Reigns》（Nerial）、《Kentucky Route Zero》（Cardboard Computer）

#### 公开样图

| # | 样图 URL | 来源 | 版权 / 使用声明 |
|---|---|---|---|
| D1 | https://cdn.cloudflare.steamstatic.com/steam/apps/474750/ss_2134bcd41d8e5464b93ba867d9c024d553e6ebe2.1920x1080.jpg | Steam 商店官方截图（Reigns） | © Nerial / Devolver Digital。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/474750/ |
| D2 | https://cdn.cloudflare.steamstatic.com/steam/apps/474750/header.jpg | Steam 商店官方主视觉（Reigns） | 同上。 |
| D3 | https://upload.wikimedia.org/wikipedia/commons/9/92/KentuckyRouteZero_Screen05_Map.png | Wikimedia Commons 官方提供截图（Kentucky Route Zero） | 作者 Cardboard Computer（Tamas Kemenczy, Jake Elliott, Ben Babbitt），**CC BY-SA 4.0**。文件页：https://commons.wikimedia.org/wiki/File:KentuckyRouteZero_Screen05_Map.png ，转载须署名并以同协议分享；本调研不复用。 |

#### 专业维度拆解

| 维度 | 分析 |
|---|---|
| 线条语言 | 无线稿或极简轮廓，形状靠路径与剪影定义；边缘干净。 |
| 上色方式 | 纯色/有限色板平涂，渐变克制；常用 1 个强调色建立层级。 |
| 光影处理 | 几乎取消真实光影，用色块面积与前后遮挡表达层次。 |
| 色彩体系 | 强平面构成感：大面积底色 + 高对比符号色；色彩本身即信息编码。 |
| 角色设计语言 | 几何化剪影、五官点到为止；角色识别靠轮廓/头饰/色块，表情维度很弱。 |
| 背景与景深 | 场景图形化、近似海报；景深靠缩放和遮挡，几乎无空气透视。 |
| UI 融合度 | **最强**：UI 即画面，卡牌/选项卡本身就是美术主体，非常适合 web/PWA 轻量化。 |

**优势**：资产最轻、最易维护，跨分辨率与深色模式友好，合规风险最低。
**短板**：难以承载"7 名性格细腻的可攻略角色"的情感表演，游戏感偏"互动绘本/卡牌"而非角色驱动视觉小说。

---

### E. 像素叙事（Pixel Narrative）

**代表游戏**：《VA-11 Hall-A》《Celeste》《Undertale》

#### 公开样图

| # | 样图 URL | 来源 | 版权 / 使用声明 |
|---|---|---|---|
| E1 | https://cdn.cloudflare.steamstatic.com/steam/apps/447530/ss_2e423af338f78a728112aefc4dbada0050715ae2.1920x1080.jpg | Steam 商店官方截图（VA-11 Hall-A） | © Sukeban Games。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/447530/ |
| E2 | https://upload.wikimedia.org/wikipedia/commons/5/54/Celeste_screenshot_00.png | Wikimedia Commons 官方授权截图（Celeste） | 作者 Maddy Makes Games；由 Noel Berry 提供，**CC BY-SA 4.0**。文件页：https://commons.wikimedia.org/wiki/File:Celeste_screenshot_00.png ，转载须署名并同协议分享；本调研不复用。 |
| E3 | https://cdn.cloudflare.steamstatic.com/steam/apps/391540/ss_edab41f7c9fa287b0d90ebfa3b9219fec6e1b3ed.1920x1080.jpg | Steam 商店官方截图（Undertale） | © Toby Fox。版权所有，**仅作风格参考**。回退：https://store.steampowered.com/app/391540/ |

#### 专业维度拆解

| 维度 | 分析 |
|---|---|
| 线条语言 | 无线稿，以像素网格为最小单位；轮廓靠色块边界与有限抗锯齿处理。 |
| 上色方式 | 受限色板 + 手工抖动（dithering）；颜色数量本身就是风格约束。 |
| 光影处理 | 程序化/手绘的少量色阶，夜景霓虹与有限高光是情绪手段。 |
| 色彩体系 | 高饱和霓虹或复古低饱和二选一；角色用极少数标志性色点识别。 |
| 角色设计语言 | 2–4 头身或 Q 版；五官符号化，表情靠眉眼像素位移，细微情绪表达受限。 |
| 背景与景深 | 场景 tileset 拼接，景深靠层次滚动/亮度差；场景氛围依赖光效而非笔触。 |
| UI 融合度 | 高：像素字体/框体天然与画面同语汇，但对中文/法语长文本排版不友好。 |

**优势**：游戏感直给，资源体积与运行时开销最低。
**短板**：像素字体对法语重音字符（é/è/ç）与中文混排支持差；7 名角色的细腻性格差异难以靠表情呈现；与"温柔进步"调性存在气质距离。

---

## 3. 对比矩阵（1–5 分，越高越好）

权重：游戏感/视觉冲击 25%、品牌调性契合 25%、7 角色差异化潜力 20%、资产成本与可维护性 20%、版权与合规风险 10%。

| 流派 | 游戏感/冲击 (25%) | 品牌契合 (25%) | 7角色差异化 (20%) | 成本/维护 (20%) | 版权合规 (10%) | 加权总分 |
|---|---:|---:|---:|---:|---:|---:|
| A 日系赛璐璐 | **5** | 4 | **5** | 3 | 4 | **4.25** |
| B 厚涂概念插画 | 5 | 3 | 4 | 2 | 3 | 3.50 |
| C 欧陆水彩绘本 | 3 | **5** | 3 | 3 | 4 | 3.60 |
| D 扁平矢量拼贴 | 2 | 4 | 2 | **5** | **5** | 3.40 |
| E 像素叙事 | 4 | 3 | 3 | 4 | 4 | 3.55 |

### 逐项打分理由

- **A 赛璐璐**
  - 游戏感 5：立绘 + 背景 + 对话框是视觉小说的"行业默认语言"，用户一眼认得出。
  - 品牌 4：柔和粉彩色板即可贴合"温柔进步"，但原生萌系语汇需主动降糖。
  - 差异化 5：发型轮廓/瞳色/服装色/表情件可让 Chloé ↔ Manon 等 7 人一眼可分，且 Manon 的"文字通道/最慢热"可用表情克制与眼神细节表达。
  - 成本 3：7 人 × 多表情 × 多背景是实打实的人工绘制量；但分层模块化后可增量交付。
  - 版权 4：只参考流派语法、不描摹具体角色与构图，风险可控。
- **B 厚涂**
  - 游戏感 5：主视觉冲击力全场最高。
  - 品牌 3：暗部与戏剧光更像冒险/神话叙事，与"温柔陪伴"相冲。
  - 差异化 4：面部体积感强，但表情切换幅度小，慢热型角色（Inès/Manon）难出细腻层次。
  - 成本 2：笔触一致性高度依赖单一画师，7 人 × 表情 × 姿势几乎不可规模化。
  - 版权 3：笔触与个人风格辨识度高，"参考"极易滑向"模仿"。
- **C 水彩绘本**
  - 游戏感 3：更像绘本/艺术游戏，用户对"游戏感"的批评未必能解决。
  - 品牌 5：最贴"温柔进步"；《Dordogne》本身是法国乡土水彩，与法语学习题材有天然文化亲和。
  - 差异化 3：柔边水彩五官容易趋同，7 人只能靠服装/道具/配色区分。
  - 成本 3：背景美但昂贵；表情/姿势交付链不如赛璐璐标准化。
  - 版权 4：风格语句较抽象，规避具体构图即可。
- **D 扁平矢量**
  - 游戏感 2：偏工具/卡牌观感，难以撑起"第一卖点"的剧情沉浸。
  - 品牌 4：清爽、亲和、易做无障碍，但情感温度弱于水彩。
  - 差异化 2：几何剪影承载不了"playful 外壳 / 慢热真心"这类性格反差。
  - 成本 5：SVG/矢量可程序化派生尺寸与配色，维护最轻。
  - 版权 5：几何语言抽象，几乎无风格侵权面。
- **E 像素**
  - 游戏感 4：复古游戏辨识度强。
  - 品牌 3：与"温柔学习"有气质距离，霓虹/赛博联想偏强。
  - 差异化 3：像素表情粒度粗，7 人性格反差难传达。
  - 成本 4：单张资源小，但优秀像素画师稀缺；中英法多语言字体适配额外成本。
  - 版权 4：风格公共领域化程度高，但具体 tileset/角色不可抄。

---

## 4. 专业推荐

### 首选（明确拍板建议）：**A 日系赛璐璐 / 线稿平涂，作为 7 名角色立绘的主流派；背景吸收 C 的水彩绘本语言**

**一句话理由**：赛璐璐是唯一同时满足"一眼像游戏"与"7 人表情可模块化量产"的流派，用水彩背景补上温柔调性，正好同时解决用户批评的两个痛点。

具体执行边界（供拍板时确认，非本轮实现）：

- **角色层**：线稿闭合、2–3 阶硬边平涂；每人 1 张基础立绘 + 6 档常用表情（中性/微笑/惊讶/羞赧/困扰/低落），Margot、Yuna 这类"外壳/真心"反差角色额外加 1 张"卸下防备"表情。
- **背景层**：低饱和水彩/柔边笔触，法国生活场景（咖啡馆、塞纳河岸、公寓、教室）优先；角色与背景保持明度差 ≥ 2 阶，避免"美但看不清"。
- **色彩治理**：7 人各定 1 个主色 + 1 个辅色，禁止用颜色单独编码性格（无障碍要求）；整体降糖——控制荧光粉/高饱和萌系配色比例。
- **可访问性底线**（UX 规格须引用）：文本层与美术层分离，正文对比度 ≥ 4.5:1；表情情绪必须由对白冗余表达，不能只靠画面；提供"减少动效"与"高对比文本背景"开关；文本可缩放 100%–150% 不破版。

**必须规避的风险**：

1. **版权**：只借"流派语法"（线稿分层、表情档位、赛璐璐上色逻辑），不得描摹参考游戏的角色、构图、服装纹样；所有角色为原创设计并留过程稿作为权属证据。
2. **风格漂移**：日系萌化过度会伤害学习工具的信任感，建议在拍板稿里同时给出"降糖版"和"常规版"两档让用户选。
3. **资产膨胀**：表情数量不做无上限扩展，先按 7×7 件封顶，超出走"通用情绪模板 + 局部替换"。
4. **画风统一**：背景水彩与角色赛璐璐是两种工艺，必须指定同一美术负责人统一色温与边缘处理，否则会看起来像两套素材拼贴。

### 备选 1：**C 欧陆手绘水彩绘本（全水彩方向）**

若用户把"温柔进步、法式气质"置于"游戏感"之上，且愿意接受角色表演力下降，这是最有品牌记忆点的方向；代价是用户"不像游戏"的批评可能只解决一半。适合作为首选方案的背景层已被吸收，不必整体切换。

### 备选 2：**D 扁平矢量 / 图形拼贴**

若预算或工期被硬压缩（例如要求纯前端可交付、无外部画师），这是唯一能稳定落地的方向；代价是 7 名角色的性格反差基本只能靠文案承载，不建议作为"第一卖点"的主视觉。

### 不推荐

- **B 厚涂概念插画**：冲击力强但成本不可规模化，且气质偏成熟戏剧化。
- **E 像素叙事**：多语言字体与细腻情绪表达双重受限，与法语学习场景匹配度低。

---

## 5. 待用户拍板项

1. 是否确认 **"赛璐璐角色 + 水彩背景"** 为主线（而非全水彩或全扁平）？
2. 是否接受 **7 人 ×（1 基础 + 6 表情 + 1 反差表情）** 的资产上限，超出部分用通用模板替代？
3. 角色调性选择：**降糖版（低饱和、轻萌）** 还是 **常规日系版（高辨识度、偏萌）**？

---

## 附录：样图 URL 核验与回退来源

**核验结果**：本文 15 个样图 URL 于 2026-12-11 全部返回 `200` 且内容类型为图片。Steam CDN 直链为商店页登记资源，可能因网络策略在某些地区不稳定；下表给出回退来源页。

| 流派 | 样图对应的回退来源页 |
|---|---|
| A | https://store.steampowered.com/app/897220/Summer_Pockets/ ；https://store.steampowered.com/app/698780/ ；CLANNAD 官网 https://key.visualarts.gr.jp/product/clannad/ |
| B | https://store.steampowered.com/app/1145360/Hades/ ；https://store.steampowered.com/app/107100/ ；https://store.steampowered.com/app/237930/ |
| C | https://store.steampowered.com/app/683320/ ；https://store.steampowered.com/app/1272840/ ；https://store.steampowered.com/app/256290/ |
| D | https://store.steampowered.com/app/474750/ ；https://commons.wikimedia.org/wiki/File:KentuckyRouteZero_Screen05_Map.png |
| E | https://store.steampowered.com/app/447530/ ；https://commons.wikimedia.org/wiki/File:Celeste_screenshot_00.png ；https://store.steampowered.com/app/391540/ |

**统一版权声明**：Steam 商店截图与主视觉版权归各自开发者/发行商所有（见各表标注），属公开宣传物料；Wikimedia Commons 两张截图分别由 Maddy Makes Games、Cardboard Computer 以 **CC BY-SA 4.0** 提供，若未来确需公开转载须署名并同协议分享。本调研中所有样图 **仅作风格对比参考，未下载、未嵌入项目、不构成任何形式的产品资产授权**。若后续确定美术方向并需使用任何具体图像，须另行取得版权方书面许可。
