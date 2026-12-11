-- 公开语料灌入脚本 · 由 scripts/gen_corpus_sql.py 自动生成，请勿手工编辑
-- 真相源：deploy_workbuddy/data/input/texts.json（texts.json，106 篇）
-- 字段规则：deploy_workbuddy/backend/seed_input.py（_validate_text / _upsert_one）
-- 固定时间戳：2026-12-11T00:00:00Z（created_at / updated_at，重复执行幂等）
-- 生成结果：input_texts 106 行 / input_lines 536 行 / input_words 686 行
-- 跳过：语料 0 篇、生词 0 条
-- audio_url 全部 NULL：云端无本地音频缓存，前端回退在线 TTS / audio_text||body_fr
-- 全部 INSERT ... ON CONFLICT DO NOTHING：可重复整段执行，不覆盖 collect_input_words 已回填的 word_card_id
-- 依赖：需先执行 docs/generated/cloud_missing_tables_functions.sql（§1 建表）

SET standard_conforming_strings = on;

-- ============================================================ §1 input_texts
INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('inp_a2_001', '在面包店', 'dialogue', 'A2', '日常', 'Bonjour ! Je voudrais une baguette, s''il vous plaît.
Bien sûr ! Vous la voulez chaude ?
Oui, chaude, s''il vous plaît. Et un croissant aussi.
D''accord. Ça fait quatre euros cinquante.
Voilà. Vous acceptez la carte ?
Oui, sans problème. Merci et bonne journée !', '你好！我想要一根法棍，谢谢。
当然！您要热的吗？
是的，要热的。再来一个牛角包。
好的。一共四欧元五十。
给您。您接受刷卡吗？
是的，没问题。谢谢，祝您愉快！', NULL, 'Bonjour ! Je voudrais une baguette, s''il vous plaît.
Bien sûr ! Vous la voulez chaude ?
Oui, chaude, s''il vous plaît. Et un croissant aussi.
D''accord. Ça fait quatre euros cinquante.
Voilà. Vous acceptez la carte ?
Oui, sans problème. Merci et bonne journée !', 44, 1, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a2_002', '问路', 'dialogue', 'A2', '出行', 'Excusez-moi, où est la gare, s''il vous plaît ?
La gare ? C''est tout droit, puis à gauche.
C''est loin d''ici ?
Non, à peu près cinq minutes à pied.
Merci beaucoup, monsieur.
De rien. Bon chemin !', '打扰一下，请问火车站在哪里？
火车站？一直往前走，然后左转。
离这里远吗？
不远，大约步行五分钟。
非常感谢，先生。
不客气。一路顺风！', NULL, 'Excusez-moi, où est la gare, s''il vous plaît ?
La gare ? C''est tout droit, puis à gauche.
C''est loin d''ici ?
Non, à peu près cinq minutes à pied.
Merci beaucoup, monsieur.
De rien. Bon chemin !', 39, 2, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a2_003', '在餐厅点餐', 'dialogue', 'A2', '日常', 'Bonsoir, une table pour deux, s''il vous plaît.
Bonsoir ! Suivez-moi, s''il vous plaît.
Je vais prendre un steak frites et une salade.
Très bien. Et comme boisson ?
Un verre d''eau, s''il vous plaît.
D''accord, je vous apporte ça tout de suite.', '晚上好，两人位，谢谢。
晚上好！请跟我来。
我要一份牛排薯条和一份沙拉。
好的。喝点什么？
一杯水，谢谢。
好的，我马上给您端上来。', NULL, 'Bonsoir, une table pour deux, s''il vous plaît.
Bonsoir ! Suivez-moi, s''il vous plaît.
Je vais prendre un steak frites et une salade.
Très bien. Et comme boisson ?
Un verre d''eau, s''il vous plaît.
D''accord, je vous apporte ça tout de suite.', 47, 3, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a2_004', '自我介绍', 'monologue', 'A2', '日常', 'Je m''appelle Marie et j''ai vingt-cinq ans.
Je viens de Chine, mais j''habite à Paris maintenant.
Je travaille dans un petit bureau près de la gare.
J''aime lire, cuisiner et faire du sport.
Je parle chinois et un peu de français.
Ravi de vous rencontrer !', '我叫玛丽，今年二十五岁。
我来自中国，但现在住在巴黎。
我在火车站附近的一个小办公室工作。
我喜欢读书、做饭和运动。
我说中文和一点法语。
很高兴认识您！', NULL, 'Je m''appelle Marie et j''ai vingt-cinq ans.
Je viens de Chine, mais j''habite à Paris maintenant.
Je travaille dans un petit bureau près de la gare.
J''aime lire, cuisiner et faire du sport.
Je parle chinois et un peu de français.
Ravi de vous rencontrer !', 50, 4, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a2_005', '天气', 'monologue', 'A2', '日常', 'Aujourd''hui, il fait beau à Paris.
Le ciel est bleu et il y a du soleil.
Mais il fait un peu froid ce matin.
Je porte un manteau et une écharpe.
Demain, il va pleuvoir, je crois.
Alors, je vais prendre mon parapluie.', '今天巴黎天气很好。
天空是蓝色的，阳光明媚。
但是今天早上有点冷。
我穿着外套和围巾。
我想明天要下雨。
所以我会带上我的雨伞。', NULL, 'Aujourd''hui, il fait beau à Paris.
Le ciel est bleu et il y a du soleil.
Mais il fait un peu froid ce matin.
Je porte un manteau et une écharpe.
Demain, il va pleuvoir, je crois.
Alors, je vais prendre mon parapluie.', 44, 5, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a2_006', '购物', 'dialogue', 'A2', '购物', 'Bonjour, je cherche un cadeau pour mon ami.
Qu''est-ce que vous aimez ? On a de jolis livres.
Hum, je préfère quelque chose de petit et pas cher.
Regardez ces stylos, ils sont très bien et pas chers.
Je vais en prendre deux, merci.
Voilà, cinq euros. Merci et au revoir !', '你好，我在给我朋友找一份礼物。
您喜欢什么？我们有漂亮的书。
嗯，我更喜欢小巧又不贵的东西。
看看这些钢笔，很好而且不贵。
我买两支吧，谢谢。
给您，五欧元。谢谢，再见！', NULL, 'Bonjour, je cherche un cadeau pour mon ami.
Qu''est-ce que vous aimez ? On a de jolis livres.
Hum, je préfère quelque chose de petit et pas cher.
Regardez ces stylos, ils sont très bien et pas chers.
Je vais en prendre deux, merci.
Voilà, cinq euros. Merci et au revoir !', 52, 6, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a2_007', '在咖啡馆', 'dialogue', 'A2', '日常', 'Bonjour, je voudrais un café, s''il vous plaît.
Bonjour ! Un café noir ou un café au lait ?
Un café au lait, s''il vous plaît.
Vous le voulez avec du sucre ?
Non, merci. Sans sucre.
Très bien. Ça fait trois euros.', '你好，我想要一杯咖啡。
您好！黑咖啡还是牛奶咖啡？
牛奶咖啡，谢谢。
您要加糖吗？
不用，谢谢。不加糖。
好的。一共三欧元。', NULL, 'Bonjour, je voudrais un café, s''il vous plaît.
Bonjour ! Un café noir ou un café au lait ?
Un café au lait, s''il vous plaît.
Vous le voulez avec du sucre ?
Non, merci. Sans sucre.
Très bien. Ça fait trois euros.', 42, 7, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b1_001', '租房', 'dialogue', 'B1', '生活', 'Bonjour, j''appelle au sujet de l''appartement à louer.
Oui, bonjour. Il est encore disponible.
Pourriez-vous me dire le montant du loyer ?
Bien sûr. C''est six cents euros par mois, charges comprises.
Est-ce que les animaux sont acceptés ?
Non, désolé, mais il y a un parc juste à côté.', '您好，我打电话是想问租房的事。
是的，您好。房子还空着。
您能告诉我租金是多少吗？
当然。每月六百欧元，含杂费。
可以养宠物吗？
抱歉，不行，不过旁边就有个公园。', NULL, 'Bonjour, j''appelle au sujet de l''appartement à louer.
Oui, bonjour. Il est encore disponible.
Pourriez-vous me dire le montant du loyer ?
Bien sûr. C''est six cents euros par mois, charges comprises.
Est-ce que les animaux sont acceptés ?
Non, désolé, mais il y a un parc juste à côté.', 53, 1, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('inp_b1_002', '看病', 'dialogue', 'B1', '健康', 'Bonjour docteur, je ne me sens pas très bien.
Bonjour. Depuis quand avez-vous mal à la tête ?
Depuis deux jours, et j''ai aussi un peu de fièvre.
Avez-vous pris des médicaments ?
Non, pas encore. Je voulais vous voir d''abord.
D''accord. Je vais vous faire une ordonnance.', '医生您好，我感觉不太舒服。
您好。您头疼多久了？
两天了，还有点发烧。
您吃药了吗？
还没有。我想先来看看。
好的。我给您开个处方。', NULL, 'Bonjour docteur, je ne me sens pas très bien.
Bonjour. Depuis quand avez-vous mal à la tête ?
Depuis deux jours, et j''ai aussi un peu de fièvre.
Avez-vous pris des médicaments ?
Non, pas encore. Je voulais vous voir d''abord.
D''accord. Je vais vous faire une ordonnance.', 51, 2, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b1_003', '工作闲聊', 'dialogue', 'B1', '工作', 'Salut Paul, comment s''est passée ta semaine ?
Assez bien, mais j''ai été très occupé au bureau.
Moi aussi, j''ai eu beaucoup de réunions.
Tu as raison, on travaille trop ces temps-ci.
Oui. Heureusement, le week-end arrive bientôt.
On devrait aller prendre un verre vendredi soir !', '嗨保罗，你这周过得怎么样？
还不错，不过我在办公室很忙。
我也是，我开了很多会。
你说得对，我们最近工作太多了。
是啊。好在周末快到了。
我们周五晚上该去喝一杯！', NULL, 'Salut Paul, comment s''est passée ta semaine ?
Assez bien, mais j''ai été très occupé au bureau.
Moi aussi, j''ai eu beaucoup de réunions.
Tu as raison, on travaille trop ces temps-ci.
Oui. Heureusement, le week-end arrive bientôt.
On devrait aller prendre un verre vendredi soir !', 50, 3, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b1_004', '坐火车出行', 'monologue', 'B1', '出行', 'Hier, j''ai pris le train pour aller à Lyon.
Le départ était à huit heures, mais le train a eu du retard.
J''attendais sur le quai avec une dame âgée.
Heureusement, nous avons trouvé des places assises.
Pendant le voyage, j''ai lu un magazine et j''ai écouté de la musique.
Nous sommes arrivés enfin à midi.', '昨天我坐火车去了里昂。
八点出发，但火车晚点了。
我和一位老太太在站台上等车。
幸运的是，我们找到了座位。
旅途中我读了杂志，听了音乐。
我们终于在中午到达了。', NULL, 'Hier, j''ai pris le train pour aller à Lyon.
Le départ était à huit heures, mais le train a eu du retard.
J''attendais sur le quai avec une dame âgée.
Heureusement, nous avons trouvé des places assises.
Pendant le voyage, j''ai lu un magazine et j''ai écouté de la musique.
Nous sommes arrivés enfin à midi.', 60, 4, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b1_005', '约会邀请', 'dialogue', 'B1', '日常', 'Tu es libre samedi soir ? Je voudrais t''inviter au restaurant.
Oui, avec plaisir ! À quelle heure ?
Vers dix-neuf heures, ça te va ?
Oui, très bien. On se retrouve où ?
Devant le cinéma, près de la place centrale.
Parfait. Je t''attendrai là. À samedi !', '周六晚上你有空吗？我想请你去餐厅。
好啊，很乐意！几点？
七点左右，你方便吗？
好的。我们在哪儿见？
电影院门口，中央广场附近。
完美。我在那儿等你。周六见！', NULL, 'Tu es libre samedi soir ? Je voudrais t''inviter au restaurant.
Oui, avec plaisir ! À quelle heure ?
Vers dix-neuf heures, ça te va ?
Oui, très bien. On se retrouve où ?
Devant le cinéma, près de la place centrale.
Parfait. Je t''attendrai là. À samedi !', 46, 5, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b1_006', '打电话', 'monologue', 'B1', '日常', 'Ce matin, j''ai téléphoné à mon frère qui habite à Marseille.
Malheureusement, il n''a pas répondu du premier coup.
J''ai laissé un message sur son répondeur.
Deux heures plus tard, il m''a rappelé.
Nous avons parlé de nos parents et de nos projets.
La communication a duré presque une heure.', '今天早上我给住在马赛的哥哥打了电话。
不幸的是，他第一次没接。
我在他的答录机上留了言。
两小时后，他回了电话。
我们聊了父母和我们的计划。
通话持续了将近一个小时。', NULL, 'Ce matin, j''ai téléphoné à mon frère qui habite à Marseille.
Malheureusement, il n''a pas répondu du premier coup.
J''ai laissé un message sur son répondeur.
Deux heures plus tard, il m''a rappelé.
Nous avons parlé de nos parents et de nos projets.
La communication a duré presque une heure.', 54, 6, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b1_007', '在邮局寄包裹', 'dialogue', 'B1', '生活', 'Bonjour, je voudrais envoyer ce paquet en Chine.
Bonjour. Vous voulez l''envoyer par avion ou par bateau ?
Par avion, s''il vous plaît. Combien de temps ça prend ?
À peu près dix jours. Ça coûte vingt euros.
D''accord. Je vais aussi acheter des timbres.
Très bien, voici votre reçu et vos timbres.', '您好，我想把这个包裹寄到中国。
您好。您想空运还是海运？
空运吧。要多久？
大约十天。费用是二十欧元。
好的。我还要买些邮票。
好的，这是您的收据和邮票。', NULL, 'Bonjour, je voudrais envoyer ce paquet en Chine.
Bonjour. Vous voulez l''envoyer par avion ou par bateau ?
Par avion, s''il vous plaît. Combien de temps ça prend ?
À peu près dix jours. Ça coûte vingt euros.
D''accord. Je vais aussi acheter des timbres.
Très bien, voici votre reçu et vos timbres.', 54, 7, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b2_001', '环境保护', 'monologue', 'B2', '社会', 'Ces dernières années, la question de l''environnement est devenue centrale.
Beaucoup de villes cherchent à réduire leurs déchets et leur consommation d''énergie.
Le tri sélectif, par exemple, est maintenant courant dans les foyers français.
Pourtant, les habitudes individuelles ne suffisent pas à elles seules.
Il faut aussi que les entreprises prennent leurs responsabilités.
À mon avis, seule une action collective peut réellement changer la situation.', '近年来，环境问题已成为核心议题。
许多城市试图减少垃圾和能源消耗。
例如垃圾分类如今在法国家庭很普遍。
然而，仅靠个人习惯是不够的。
企业也必须承担起责任。
在我看来，只有集体行动才能真正改变现状。', NULL, 'Ces dernières années, la question de l''environnement est devenue centrale.
Beaucoup de villes cherchent à réduire leurs déchets et leur consommation d''énergie.
Le tri sélectif, par exemple, est maintenant courant dans les foyers français.
Pourtant, les habitudes individuelles ne suffisent pas à elles seules.
Il faut aussi que les entreprises prennent leurs responsabilités.
À mon avis, seule une action collective peut réellement changer la situation.', 67, 1, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b2_002', '工作讨论', 'dialogue', 'B2', '工作', 'Je pense que notre projet prend trop de retard.
Je suis d''accord, mais il nous manque des ressources.
Faut-il demander de l''aide à une autre équipe ?
Ce serait utile, à condition de clarifier les rôles.
Alors, je propose qu''on se réunisse dès lundi.
Bonne idée. J''enverrai l''ordre du jour cet après-midi.', '我觉得我们的项目拖延太久了。
我同意，但我们缺少资源。
要不要向另一个团队求助？
这会有用，前提是明确分工。
那我建议我们周一就开会。
好主意。我今天下午发议程。', NULL, 'Je pense que notre projet prend trop de retard.
Je suis d''accord, mais il nous manque des ressources.
Faut-il demander de l''aide à une autre équipe ?
Ce serait utile, à condition de clarifier les rôles.
Alors, je propose qu''on se réunisse dès lundi.
Bonne idée. J''enverrai l''ordre du jour cet après-midi.', 58, 2, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('inp_b2_003', '文化差异', 'dialogue', 'B2', '文化', 'Tu as remarqué une différence entre la culture chinoise et la culture française ?
Oui, par exemple, les Français attachent beaucoup d''importance aux repas.
C''est vrai, un repas peut durer plusieurs heures ici.
En Chine, on partage souvent les plats au milieu de la table.
C''est une belle coutume, mais je ne m''y suis pas encore habitué.
Ça vient avec le temps. L''important est de rester curieux.', '你注意到中国文化和法国文化的差异了吗？
是的，比如法国人非常重视用餐。
确实，这里一顿饭能吃好几个小时。
在中国，大家常常分享桌中间的菜。
这是很好的习俗，但我还没习惯。
慢慢来。重要的是保持好奇。', NULL, 'Tu as remarqué une différence entre la culture chinoise et la culture française ?
Oui, par exemple, les Français attachent beaucoup d''importance aux repas.
C''est vrai, un repas peut durer plusieurs heures ici.
En Chine, on partage souvent les plats au milieu de la table.
C''est une belle coutume, mais je ne m''y suis pas encore habitué.
Ça vient avec le temps. L''important est de rester curieux.', 71, 3, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b2_004', '媒体报道', 'monologue', 'B2', '媒体', 'De nos jours, les médias sociaux occupent une place prépondérante dans notre vie.
L''information circule plus vite que jamais, mais sa fiabilité reste incertaine.
Il est donc essentiel de développer un esprit critique.
Avant de croire une nouvelle, je vérifie toujours plusieurs sources.
Les journalistes ont aussi un rôle important à jouer.
Leur responsabilité est de distinguer les faits des opinions.', '如今，社交媒体在我们的生活中占据主导地位。
信息传播比以往更快，但可靠性仍不确定。
因此培养批判精神至关重要。
在相信一条新闻前，我总会核实多个来源。
记者也扮演着重要角色。
他们的责任是区分事实与观点。', NULL, 'De nos jours, les médias sociaux occupent une place prépondérante dans notre vie.
L''information circule plus vite que jamais, mais sa fiabilité reste incertaine.
Il est donc essentiel de développer un esprit critique.
Avant de croire une nouvelle, je vérifie toujours plusieurs sources.
Les journalistes ont aussi un rôle important à jouer.
Leur responsabilité est de distinguer les faits des opinions.', 62, 4, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b2_005', '远程办公之辩', 'dialogue', 'B2', '社会', 'Le télétravail a complètement changé notre manière de travailler.
Oui, mais je crois qu''il a aussi ses limites.
Par exemple ?
On perd le contact humain et la séparation entre vie privée et travail.
C''est vrai, mais on gagne beaucoup de temps en transport.
Peut-être que la solution est un modèle hybride, à mi-chemin.', '远程办公彻底改变了我们的工作方式。
是的，但我认为它也有局限。
比如呢？
我们失去了人际接触，也模糊了私生活与工作的界限。
确实，但我们在通勤上省了很多时间。
也许解决方案是折中的混合模式。', NULL, 'Le télétravail a complètement changé notre manière de travailler.
Oui, mais je crois qu''il a aussi ses limites.
Par exemple ?
On perd le contact humain et la séparation entre vie privée et travail.
C''est vrai, mais on gagne beaucoup de temps en transport.
Peut-être que la solution est un modèle hybride, à mi-chemin.', 57, 5, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b2_006', '求职面试', 'dialogue', 'B2', '工作', 'Bonjour, merci de me recevoir. Je m''intéresse beaucoup à ce poste.
Bonjour. Pouvez-vous vous présenter en quelques mots ?
J''ai cinq ans d''expérience dans le marketing digital.
Quelles sont vos principales qualités, selon vous ?
Je suis organisé et je m''adapte facilement au changement.
Très bien. Nous vous contacterons la semaine prochaine.', '您好，感谢接待。我对这个职位很感兴趣。
您好。您能简单介绍一下自己吗？
我有五年数字营销经验。
您觉得自己最大的优点是什么？
我有条理，而且能轻松适应变化。
很好。我们下周会联系您。', NULL, 'Bonjour, merci de me recevoir. Je m''intéresse beaucoup à ce poste.
Bonjour. Pouvez-vous vous présenter en quelques mots ?
J''ai cinq ans d''expérience dans le marketing digital.
Quelles sont vos principales qualités, selon vous ?
Je suis organisé et je m''adapte facilement au changement.
Très bien. Nous vous contacterons la semaine prochaine.', 55, 6, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_b2_007', '大城市生活的权衡', 'monologue', 'B2', '社会', 'Vivre en grande ville présente des avantages indéniables.
On y trouve une variété de services et de cultures exceptionnelle.
Mais le coût de la vie y est souvent élevé.
Le bruit et la pollution pèsent aussi sur le quotidien.
Malgré tout, beaucoup de jeunes choisissent de s''y installer.
C''est un choix qui reflète nos aspirations et nos priorités.', '住在大城市有不可否认的优势。
这里能找到格外丰富的服务和文化。
但生活成本往往很高。
噪音和污染也影响着日常生活。
尽管如此，许多年轻人还是选择在此定居。
这个选择反映了我们的抱负与优先事项。', NULL, 'Vivre en grande ville présente des avantages indéniables.
On y trouve une variété de services et de cultures exceptionnelle.
Mais le coût de la vie y est souvent élevé.
Le bruit et la pollution pèsent aussi sur le quotidien.
Malgré tout, beaucoup de jeunes choisissent de s''y installer.
C''est un choix qui reflète nos aspirations et nos priorités.', 60, 7, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_001', '你好，我叫蕾阿', 'monologue', 'A1', '问候', 'Bonjour ! Je m’appelle Léa.
Je suis française.
J’ai vingt ans.
J’habite à Lyon.
Je parle français et un peu de chinois.
Enchantée !', '你好！我叫蕾阿。
我是法国人。
我二十岁。
我住在里昂。
我说法语和一点中文。
很高兴认识你！', NULL, 'Bonjour ! Je m’appelle Léa.
Je suis française.
J’ai vingt ans.
J’habite à Lyon.
Je parle français et un peu de chinois.
Enchantée !', 25, 1, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_002', '我有一只猫', 'monologue', 'A1', '家庭', 'J’ai un chat.
Il s’appelle Mimi.
J’ai aussi un vélo.
Je n’ai pas de voiture.
Tu as un chien ?
Non, je n’ai pas de chien.', '我有一只猫。
它叫咪咪。
我还有一辆自行车。
我没有汽车。
你有狗吗？
不，我没有狗。', NULL, 'J’ai un chat.
Il s’appelle Mimi.
J’ai aussi un vélo.
Je n’ai pas de voiture.
Tu as un chien ?
Non, je n’ai pas de chien.', 30, 2, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_003', '时间和数字', 'monologue', 'A1', '日常', 'Il est huit heures.
Je me lève à sept heures.
J’ai deux frères.
Une baguette, s’il vous plaît.
Ça fait trois euros.
Merci beaucoup !', '现在八点。
我七点起床。
我有两个兄弟。
请给我一根法棍。
一共三欧元。
非常感谢！', NULL, 'Il est huit heures.
Je me lève à sept heures.
J’ai deux frères.
Une baguette, s’il vous plaît.
Ça fait trois euros.
Merci beaucoup !', 26, 3, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('inp_a1_004', '我的家人', 'monologue', 'A1', '家庭', 'Voici ma mère.
Elle est institutrice.
Voici mon père.
Il est médecin.
J’ai une sœur.
Nous habitons à Paris.', '这是我妈妈。
她是小学老师。
这是我爸爸。
他是医生。
我有一个姐姐。
我们住在巴黎。', NULL, 'Voici ma mère.
Elle est institutrice.
Voici mon père.
Il est médecin.
J’ai une sœur.
Nous habitons à Paris.', 21, 4, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_005', '我喜欢的颜色', 'monologue', 'A1', '日常', 'J’aime le bleu.
Le ciel est bleu.
Ma chemise est blanche.
J’ai une voiture rouge.
Tu aimes le noir ?
Oui, j’aime beaucoup le noir.', '我喜欢蓝色。
天空是蓝色的。
我的衬衫是白色的。
我有一辆红色的车。
你喜欢黑色吗？
是的，我很喜欢黑色。', NULL, 'J’aime le bleu.
Le ciel est bleu.
Ma chemise est blanche.
J’ai une voiture rouge.
Tu aimes le noir ?
Oui, j’aime beaucoup le noir.', 27, 5, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_006', '我的一天', 'monologue', 'A1', '日常', 'Je mange du pain le matin.
Je bois du café.
Je vais au travail à pied.
Le soir, je lis un livre.
Je regarde la télé.
Je dors à dix heures.', '我早上吃面包。
我喝咖啡。
我步行去上班。
晚上我读书。
我看电视。
我十点睡觉。', NULL, 'Je mange du pain le matin.
Je bois du café.
Je vais au travail à pied.
Le soir, je lis un livre.
Je regarde la télé.
Je dors à dix heures.', 31, 6, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_007', '问一问', 'monologue', 'A1', '疑问', 'Qui es-tu ?
Comment t’appelles-tu ?
Où habites-tu ?
Quel âge as-tu ?
Qu’est-ce que tu fais ?
Pourquoi ?', '你是谁？
你叫什么名字？
你住在哪里？
你多大？
你是做什么的？
为什么？', NULL, 'Qui es-tu ?
Comment t’appelles-tu ?
Où habites-tu ?
Quel âge as-tu ?
Qu’est-ce que tu fais ?
Pourquoi ?', 21, 7, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_008', '说不', 'monologue', 'A1', '否定', 'Je ne suis pas malade.
Je n’ai pas faim.
Je ne bois pas d’alcool.
Je ne travaille pas le dimanche.
Ce n’est pas vrai.
Désolé !', '我没有生病。
我不饿。
我不喝酒。
我周日不工作。
这不是真的。
对不起！', NULL, 'Je ne suis pas malade.
Je n’ai pas faim.
Je ne bois pas d’alcool.
Je ne travaille pas le dimanche.
Ce n’est pas vrai.
Désolé !', 28, 8, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_009', '在咖啡馆', 'dialogue', 'A1', '日常', 'Bonjour, un café, s’il vous plaît.
Un café, monsieur ?
Oui, merci.
Voilà. Ça fait deux euros.
Voici deux euros.
Merci, bonne journée !', '你好，请给我一杯咖啡。
一杯咖啡，先生？
是的，谢谢。
给您。两欧元。
给您两欧元。
谢谢，祝您愉快！', NULL, 'Bonjour, un café, s’il vous plaît.
Un café, monsieur ?
Oui, merci.
Voilà. Ça fait deux euros.
Voici deux euros.
Merci, bonne journée !', 23, 9, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('inp_a1_010', '认识新朋友', 'dialogue', 'A1', '问候', 'Salut ! Je m’appelle Paul.
Bonjour Paul, moi c’est Sophie.
Tu es française ?
Non, je suis belge. Et toi ?
Je suis chinois.
Enchantée, Sophie !', '嗨！我叫保罗。
你好保罗，我是索菲。
你是法国人吗？
不，我是比利时人。你呢？
我是中国人。
很高兴认识你，索菲！', NULL, 'Salut ! Je m’appelle Paul.
Bonjour Paul, moi c’est Sophie.
Tu es française ?
Non, je suis belge. Et toi ?
Je suis chinois.
Enchantée, Sophie !', 25, 10, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_001', '早晨起床', 'dialogue', 'A1', '日常', 'Bonjour !
Comment ça va ?
Je me lève à 7 heures.', '你好！
你好吗？
我七点钟起床。', NULL, 'Bonjour !
Comment ça va ?
Je me lève à 7 heures.', 9, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a1_003', '在面包店', 'dialogue', 'A1', '日常', 'Bonjour, pouvez-vous me donner un pain ?
Oui, bien sûr, madame. Vous avez le pain complet ou le pain de mie ?
Je prends le pain complet, s''il vous plaît.', '你好，你能给我一块面包吗？
当然可以，女士。您要全麦面包还是白面包？
我想要全麦面包。', NULL, 'Bonjour, pouvez-vous me donner un pain ?
Oui, bien sûr, madame. Vous avez le pain complet ou le pain de mie ?
Je prends le pain complet, s''il vous plaît.', 30, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_005', '周末计划', 'dialogue', 'A1', '日常', 'Je vais à la plage ce week-end.
Tu vas aussi ?
Oui, je vais au parc avec mes amis.', '这个周末我要去海滩。
你也要去吗？
是的，我要和朋友们去公园。', NULL, 'Je vais à la plage ce week-end.
Tu vas aussi ?
Oui, je vais au parc avec mes amis.', 19, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_007', '借东西', 'dialogue', 'A1', '日常', 'Tu peux me prêter ton livre ?
Oui, bien sûr. C''est là-bas.
Merci beaucoup.', '你能把你的书借给我吗？
当然可以。在那边。
非常感谢。', NULL, 'Tu peux me prêter ton livre ?
Oui, bien sûr. C''est là-bas.
Merci beaucoup.', 15, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_008', '预约理发', 'monologue', 'A1', '日常', 'Bonjour, je voudrais prendre un rendez-vous pour une coupe de cheveux.
Je suis disponible le mardi après-midi.
Merci.', '你好，我想预约剪头发。
我周二下午有空。
谢谢。', NULL, 'Bonjour, je voudrais prendre un rendez-vous pour une coupe de cheveux.
Je suis disponible le mardi après-midi.
Merci.', 20, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_011', '买火车票', 'dialogue', 'A1', '出行', 'Bonjour, pouvez-vous m''aider à acheter un billet de train?
Oui, bien sûr. Vous avez besoin d''un billet aller simple ou retour?
Je veux un billet aller simple, s''il vous plaît.', '你好，你能帮我买张火车票吗？
当然可以。您需要单程票还是往返票？
我想要一张单程票，谢谢。', NULL, 'Bonjour, pouvez-vous m''aider à acheter un billet de train?
Oui, bien sûr. Vous avez besoin d''un billet aller simple ou retour?
Je veux un billet aller simple, s''il vous plaît.', 34, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_013', '打车出行', 'dialogue', 'A1', '出行', 'Bonjour, je voudrais un taxi.
Oui, bien sûr. Où voulez-vous aller ?
Je vais à l''aéroport.
Merci.', '你好，我想要一辆出租车。
好的，当然。您要去哪里？
我要去机场。
谢谢。', NULL, 'Bonjour, je voudrais un taxi.
Oui, bien sûr. Où voulez-vous aller ?
Je vais à l''aéroport.
Merci.', 18, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_015', '公交换乘', 'dialogue', 'A1', '出行', 'Bonjour, je vais au centre-ville. Pouvez-vous me dire comment je peux y aller en bus ?
Oui, c''est simple. Prenez le bus 3 et descendez à la station ''Centre-ville''.
Merci, c''est très gentil.', '你好，我要去市中心。你能告诉我怎么坐公交去吗？
是的，很简单。坐3路公交，在市中心站下车。
谢谢，太好了。', NULL, 'Bonjour, je vais au centre-ville. Pouvez-vous me dire comment je peux y aller en bus ?
Oui, c''est simple. Prenez le bus 3 et descendez à la station ''Centre-ville''.
Merci, c''est très gentil.', 36, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_016', '询问时刻表', 'monologue', 'A1', '出行', 'Bonjour, pouvez-vous me dire quand est-ce que le prochain train pour Paris part ?
Je voudrais savoir l''heure du prochain bus pour la gare.
Merci.', '你好，你能告诉我下一班去巴黎的火车什么时候出发吗？
我想知道下一班去火车站的公交车是什么时候。
谢谢。', NULL, 'Bonjour, pouvez-vous me dire quand est-ce que le prochain train pour Paris part ?
Je voudrais savoir l''heure du prochain bus pour la gare.
Merci.', 27, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a1_017', '试衣服', 'dialogue', 'A1', '购物', 'Bonjour, est-ce que je peux essayer cette robe?
Oui, bien sûr. Allez-y, c''est dans la cabine.
C''est très joli. Je l''essaie.', '你好，我可以试穿这件裙子吗？
当然可以。请进，换衣间在那边。
很好看。我试试。', NULL, 'Bonjour, est-ce que je peux essayer cette robe?
Oui, bien sûr. Allez-y, c''est dans la cabine.
C''est très joli. Je l''essaie.', 26, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_019', '在菜市场上', 'dialogue', 'A1', '购物', 'Bonjour, je cherche du poivre.
Dis-moi, où est le poivre ?
Merci, voici le poivre.', '你好，我想找些胡椒。
请问胡椒在哪里？
谢谢，这就是胡椒。', NULL, 'Bonjour, je cherche du poivre.
Dis-moi, où est le poivre ?
Merci, voici le poivre.', 15, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_022', '网上购物', 'monologue', 'A1', '购物', 'Bonjour, je vais faire des achats en ligne aujourd''hui.
Je vais chercher des vêtements pour la saison d''automne.
Je vais aussi commander des livres pour lire pendant les vacances.', '你好，我今天要网上购物。
我要找一些秋天的衣服。
我还要订购一些书，假期的时候读。', NULL, 'Bonjour, je vais faire des achats en ligne aujourd''hui.
Je vais chercher des vêtements pour la saison d''automne.
Je vais aussi commander des livres pour lire pendant les vacances.', 31, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_002', '超市购物', 'monologue', 'A1', '日常', 'Je vais faire mes courses au supermarché.
Je prends une bannière pour me souvenir des produits que je dois acheter.
Je suis dans le rayon des fruits et légumes.
Les tomates sont rouges et les pommes sont jaunes.', '我要去超市购物。
我拿了一面旗帜来记住我需要买的产品。
我在水果和蔬菜区。
西红柿是红色的，苹果是黄色的。', NULL, 'Je vais faire mes courses au supermarché.
Je prends une bannière pour me souvenir des produits que je dois acheter.
Je suis dans le rayon des fruits et légumes.
Les tomates sont rouges et les pommes sont jaunes.', 38, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_010', '乘坐地铁', 'monologue', 'A1', '出行', 'Je vais au travail en métro tous les jours.
Le métro est rapide et confortable.
J''aime le métro parce qu''il est pratique et il y a toujours des gens.', '我每天乘坐地铁去上班。
地铁又快又舒适。
我喜欢地铁因为它很方便，而且总有人。', NULL, 'Je vais au travail en métro tous les jours.
Le métro est rapide et confortable.
J''aime le métro parce qu''il est pratique et il y a toujours des gens.', 31, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_018', '退换货的经历', 'monologue', 'A1', '购物', 'Hier, j''ai acheté un pull. Mais aujourd''hui, je suis allé(e) au magasin pour le changer. Le pull était trop grand.
Le vendeur m''a demandé mon billet de caisse. Après l''avoir vérifié, il m''a dit que je pouvais le changer.
J''ai pris un autre pull de la bonne taille et je suis sorti(e) content(e).', '昨天，我买了一件毛衣。但今天，我去商店换了一件。毛衣太大了。
售货员问我要收据。检查过后，他告诉我我可以换。
我拿了一件合适尺寸的毛衣，很高兴地走了出来。', NULL, 'Hier, j''ai acheté un pull. Mais aujourd''hui, je suis allé(e) au magasin pour le changer. Le pull était trop grand.
Le vendeur m''a demandé mon billet de caisse. Après l''avoir vérifié, il m''a dit que je pouvais le changer.
J''ai pris un autre pull de la bonne taille et je suis sorti(e) content(e).', 62, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_024', '找零钱', 'monologue', 'A1', '购物', 'Je suis allé(e) au magasin hier.
J''ai acheté un livre et un stylo.
Le total est de vingt euros.
La caissière m''a donné onze euros de change.', '我昨天去了商店。
我买了一本书和一支钢笔。
总共是二十欧元。
收银员给了我十一个欧元找零。', NULL, 'Je suis allé(e) au magasin hier.
J''ai acheté un livre et un stylo.
Le total est de vingt euros.
La caissière m''a donné onze euros de change.', 30, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_025', '看医生', 'dialogue', 'A1', '健康', 'Bonjour, docteur.
J''ai mal à la tête.
Je prends de la fièvre.
Merci, docteur.', '您好，医生。
我头痛。
我发烧了。
谢谢，医生。', NULL, 'Bonjour, docteur.
J''ai mal à la tête.
Je prends de la fièvre.
Merci, docteur.', 15, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a1_004', '邻里寒暄', 'monologue', 'A1', '日常', 'Bonjour voisin.
Je viens vous dire bonjour.
J''espère que vous allez bien.
Bon appétit.', '你好邻居。
我来向你问好。
我希望你一切都好。
祝你用餐愉快。', NULL, 'Bonjour voisin.
Je viens vous dire bonjour.
J''espère que vous allez bien.
Bon appétit.', 15, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_009', '问路', 'dialogue', 'A1', '出行', 'Bonjour, madame !
Où est la gare ?
Je vais prendre le train.
Merci !', '你好，女士！
火车站在哪里？
我要坐火车。
谢谢！', NULL, 'Bonjour, madame !
Où est la gare ?
Je vais prendre le train.
Merci !', 12, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_014', '租车出行', 'monologue', 'A1', '出行', 'Je veux louer une voiture pour visiter la ville.
Je vais à l''agence de location.
Je parle avec le responsable.
Il me donne les clés.
Je monte dans la voiture et je démarre.', '我想租车去参观这个城市。
我去租车行。
我和负责人交谈。
他给了我钥匙。
我上车并启动了引擎。', NULL, 'Je veux louer une voiture pour visiter la ville.
Je vais à l''agence de location.
Je parle avec le responsable.
Il me donne les clés.
Je monte dans la voiture et je démarre.', 34, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_021', '购物砍价', 'dialogue', 'A1', '购物', 'Bonjour, madame !
Cet article coûte combien ?
Peut-on faire un rabais ?', '你好，女士！
这件商品多少钱？
能打折吗？', NULL, 'Bonjour, madame !
Cet article coûte combien ?
Peut-on faire un rabais ?', 11, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_023', '购物付账方式', 'dialogue', 'A1', '购物', 'Bonjour, madame.
Je voudrais payer par carte.
D''accord, je vais vous chercher le terminal.', '你好，女士。
我想用卡支付。
好的，我去拿终端。', NULL, 'Bonjour, madame.
Je voudrais payer par carte.
D''accord, je vais vous chercher le terminal.', 15, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_026', '药店买药', 'monologue', 'A1', '健康', 'Bonjour, madame.
Je suis malade.
Je voudrais un médicament pour la toux.
Merci.', '你好，女士。
我生病了。
我想买治疗咳嗽的药。
谢谢。', NULL, 'Bonjour, madame.
Je suis malade.
Je voudrais un médicament pour la toux.
Merci.', 13, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_027', '描述症状', 'dialogue', 'A1', '健康', 'Je me sens mal.
Je ai une douleur dans le ventre.
Je suis fatigué.', '我感觉不舒服。
我肚子疼。
我感到很累。', NULL, 'Je me sens mal.
Je ai une douleur dans le ventre.
Je suis fatigué.', 14, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_028', '体检预约', 'monologue', 'A1', '健康', 'Bonjour, je vais prendre un rendez-vous pour une visite médicale.
Je vais au cabinet du docteur Martin.
Il est à 10h ce matin.
Je dois préparer mon carnet de santé.', '你好，我要预约一个体检。
我要去马丁医生的诊所。
他今天上午十点有空。
我需要准备我的健康手册。', NULL, 'Bonjour, je vais prendre un rendez-vous pour une visite médicale.
Je vais au cabinet du docteur Martin.
Il est à 10h ce matin.
Je dois préparer mon carnet de santé.', 31, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a1_029', '健身房见面', 'dialogue', 'A1', '健康', 'Bonjour !
Je vais au gym aujourd''hui.
Tu viens aussi ?', '你好！
我今天要去健身房。
你也来吗？', NULL, 'Bonjour !
Je vais au gym aujourd''hui.
Tu viens aussi ?', 10, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_030', '牙医就诊', 'monologue', 'A1', '健康', 'Bonjour, docteur.
Je viens pour une consultation dentaire.
Comment ça va, votre bouche ?
J''ai une douleur dans une de mes dents.', '你好，医生。
我来进行牙科检查。
你的嘴巴怎么样？
我的一颗牙齿疼。', NULL, 'Bonjour, docteur.
Je viens pour une consultation dentaire.
Comment ça va, votre bouche ?
J''ai une douleur dans une de mes dents.', 22, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_032', '健康饮食的重要性', 'monologue', 'A1', '健康', 'Je mange beaucoup de fruits et de légumes.
Je bois beaucoup d''eau.
Je essaie de ne pas manger trop de sucre.', '我吃很多水果和蔬菜。
我喝很多水。
我尽量不吃太多糖。', NULL, 'Je mange beaucoup de fruits et de légumes.
Je bois beaucoup d''eau.
Je essaie de ne pas manger trop de sucre.', 22, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_033', '自我介绍工作情况', 'dialogue', 'A1', '工作', 'Bonjour !
Je m''appelle Zhang San.
Je suis étudiant.
Je vais commencer à travailler après mes études.', '你好！
我叫张三。
我是学生。
我毕业后会开始工作。', NULL, 'Bonjour !
Je m''appelle Zhang San.
Je suis étudiant.
Je vais commencer à travailler après mes études.', 17, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_034', '面试经历', 'monologue', 'A1', '工作', 'Bonjour, je m''appelle Liu.
Je suis venu pour un entretien d''embauche.
Je suis très excité de cette opportunité.
J''espère que je pourrai bien travailler avec votre équipe.', '你好，我叫刘。
我来参加面试。
我对这个机会非常兴奋。
我希望能够和你们团队一起工作。', NULL, 'Bonjour, je m''appelle Liu.
Je suis venu pour un entretien d''embauche.
Je suis très excité de cette opportunité.
J''espère que je pourrai bien travailler avec votre équipe.', 30, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_035', '请假对话', 'dialogue', 'A1', '工作', 'Bonjour, madame.
Je voudrais prendre une journée de congé.
Est-ce que c''est possible ?', '你好，女士。
我想请一天假。
可以吗？', NULL, 'Bonjour, madame.
Je voudrais prendre une journée de congé.
Est-ce que c''est possible ?', 15, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_006', '天气讨论', 'monologue', 'A1', '日常', 'Il fait beau aujourd''hui.
Je vais sortir.
Je suis content.', '今天天气很好。
我要出去。
我很开心。', NULL, 'Il fait beau aujourd''hui.
Je vais sortir.
Je suis content.', 11, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a1_012', '机场值机', 'monologue', 'A1', '出行', 'Je vais à l''aéroport demain.
Je dois me présenter à la counters d''enregistrement.
Je vais vérifier mes bagages et obtenir mon billet d''avion.', '我明天要去机场。
我必须去登记柜台报到。
我要检查我的行李并获得我的机票。', NULL, 'Je vais à l''aéroport demain.
Je dois me présenter à la counters d''enregistrement.
Je vais vérifier mes bagages et obtenir mon billet d''avion.', 26, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a1_020', '书店购物', 'monologue', 'A1', '购物', 'Je vais à la librairie pour acheter un livre.
Je regarde les livres en français.
J''achète un livre que je trouve joli.
Je paye avec ma carte bleue.
Merci, monsieur!', '我去书店买一本书。
我看了一些法语书。
我买了一本我觉得很漂亮的书。
我用我的蓝卡付钱。
谢谢，先生！', NULL, 'Je vais à la librairie pour acheter un livre.
Je regarde les livres en français.
J''achète un livre que je trouve joli.
Je paye avec ma carte bleue.
Merci, monsieur!', 31, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_001', '早晨起床', 'dialogue', 'A2', '日常', 'Bonjour ! Il est déjà 7 heures.
Non, je ne veux pas me lever. Il est encore trop tôt.
Mais tu dois aller à l''école aujourd''hui.
D''accord, je me lève tout de suite.', '你好！已经7点了。
不，我不想起床。还太早了。
但你今天必须去学校。
好的，我立刻起床。', NULL, 'Bonjour ! Il est déjà 7 heures.
Non, je ne veux pas me lever. Il est encore trop tôt.
Mais tu dois aller à l''école aujourd''hui.
D''accord, je me lève tout de suite.', 34, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_002', '超市购物', 'monologue', 'A2', '日常', 'Je vais au supermarché.
Je vois beaucoup de produits.
Je prends du pain, du lait et des fruits.
Je paye avec ma carte bleue.
C''est facile.', '我去超市。
我看到很多产品。
我买了面包、牛奶和水果。
我用我的银行卡支付。
很简单。', NULL, 'Je vais au supermarché.
Je vois beaucoup de produits.
Je prends du pain, du lait et des fruits.
Je paye avec ma carte bleue.
C''est facile.', 27, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_003', '在面包店', 'dialogue', 'A2', '日常', 'Bonjour ! Je voudrais une baguette, s''il vous plaît.
Bien sûr ! Vous la voulez chaude ?
Oui, chaude, s''il vous plaît. Et un pain complet aussi.
D''accord. Ça fait trois euros cinquante.
Merci, bonne journée !', '你好！我想要一根法棍，谢谢。
当然！您要热的吗？
是的，要热的。再来一个全麦面包。
好的。一共三欧元五十。
谢谢，祝您愉快！', NULL, 'Bonjour ! Je voudrais une baguette, s''il vous plaît.
Bien sûr ! Vous la voulez chaude ?
Oui, chaude, s''il vous plaît. Et un pain complet aussi.
D''accord. Ça fait trois euros cinquante.
Merci, bonne journée !', 36, 1, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_006', '今天的天气', 'monologue', 'A2', '日常', 'Il fait beau aujourd''hui. Le ciel est bleu et le soleil brille.
Mais il fait un peu frais. Je me sens un peu froid.
Je vais mettre un manteau.
C''est une belle journée pour se promener.', '今天天气很好。天空是蓝色的，太阳在发光。
但是有点凉。我有点冷。
我要穿上一件大衣。
这是个适合散步的好天气。', NULL, 'Il fait beau aujourd''hui. Le ciel est bleu et le soleil brille.
Mais il fait un peu frais. Je me sens un peu froid.
Je vais mettre un manteau.
C''est une belle journée pour se promener.', 38, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_008', '预约理发', 'monologue', 'A2', '日常', 'Bonjour, madame. Je voudrais prendre un rendez-vous pour une coupe de cheveux.
Oui, bien sûr. Quand voulez-vous venir ?
Je pensais à demain après-midi. Est-ce possible ?
Oui, c''est possible. Vous pouvez venir à 15 h.
Parfait. Merci beaucoup.', '你好，女士。我想预约理发。
当然可以。您什么时候来？
我想明天下午来。可以吗？
可以。您可以在下午三点来。
太好了。非常感谢！', NULL, 'Bonjour, madame. Je voudrais prendre un rendez-vous pour une coupe de cheveux.
Oui, bien sûr. Quand voulez-vous venir ?
Je pensais à demain après-midi. Est-ce possible ?
Oui, c''est possible. Vous pouvez venir à 15 h.
Parfait. Merci beaucoup.', 41, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_010', '乘坐地铁', 'monologue', 'A2', '出行', 'Je vais au travail en métro tous les jours.
Le métro est rapide et pratique.
Je prends le métro pour aller au travail.
Il y a beaucoup de gens dans le métro le matin.
Je suis toujours en retard le matin.', '我每天乘坐地铁去上班。
地铁又快又方便。
我乘坐地铁去上班。
早上地铁里人很多。
我早上总是迟到。', NULL, 'Je vais au travail en métro tous les jours.
Le métro est rapide et pratique.
Je prends le métro pour aller au travail.
Il y a beaucoup de gens dans le métro le matin.
Je suis toujours en retard le matin.', 41, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_011', '买火车票', 'dialogue', 'A2', '出行', 'Bonjour, madame. J''aimerais acheter un billet de train pour Paris, s''il vous plaît.
D''accord, je vais vérifier les disponibilités. Vous partez demain ?
Oui, demain matin. Et je veux un billet aller-retour.
Parfait. Le prix est de soixante-dix euros.
Merci. Puis-je payer par carte bancaire ?', '你好，女士。我想买一张去巴黎的火车票，谢谢。
好的，我去查一下车票情况。您明天出发吗？
是的，明天早上。我要一张往返票。
太好了。票价是七十欧元。
谢谢。我能用银行卡支付吗？', NULL, 'Bonjour, madame. J''aimerais acheter un billet de train pour Paris, s''il vous plaît.
D''accord, je vais vérifier les disponibilités. Vous partez demain ?
Oui, demain matin. Et je veux un billet aller-retour.
Parfait. Le prix est de soixante-dix euros.
Merci. Puis-je payer par carte bancaire ?', 50, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a2_012', '机场值机', 'monologue', 'A2', '出行', 'Bonjour, madame. Je voudrais un billet d''avion pour Paris, s''il vous plaît.
D''accord, madame. Pour quel jour ?
Demain, le 15 août.
Parfait. Et votre nom, madame ?
Marie Dupont.
D''accord, madame Marie Dupont. Voici votre billet et votre carte d''embarquement. Bon voyage !', '你好，女士。我想要一张去巴黎的机票，谢谢。
好的，女士。哪天呢？
明天，8月15日。
太好了。您叫什么名字，女士？
玛丽·杜邦。
好的，玛丽·杜邦女士。这是您的机票和登机牌。祝您旅途愉快！', NULL, 'Bonjour, madame. Je voudrais un billet d''avion pour Paris, s''il vous plaît.
D''accord, madame. Pour quel jour ?
Demain, le 15 août.
Parfait. Et votre nom, madame ?
Marie Dupont.
D''accord, madame Marie Dupont. Voici votre billet et votre carte d''embarquement. Bon voyage !', 45, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_013', '打车出行', 'dialogue', 'A2', '出行', 'Bonjour, je voudrais une course, s''il vous plaît.
D''accord, où allez-vous ?
Je vais à l''aéroport. Pouvez-vous me conduire là-bas ?
Bien sûr, je peux vous y conduire. Combien coûte la course ?
C''est vingt euros, s''il vous plaît.
Merci, bonne route !', '你好，我想要打车，谢谢。
好的，您去哪里？
我去机场。你能带我去那里吗？
当然，我可以带你去。车费是多少？
是二十欧元，谢谢。
谢谢，祝您旅途愉快！', NULL, 'Bonjour, je voudrais une course, s''il vous plaît.
D''accord, où allez-vous ?
Je vais à l''aéroport. Pouvez-vous me conduire là-bas ?
Bien sûr, je peux vous y conduire. Combien coûte la course ?
C''est vingt euros, s''il vous plaît.
Merci, bonne route !', 47, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_001', '早晨起床', 'dialogue', 'B1', '日常', 'Bonjour, c''est bien de te voir ce matin.
Oui, je me réveille tout juste.
Tu as fait un bon sommeil ?
Oui, j''ai bien dormi.
Et toi, comment tu te sens aujourd''hui ?', '你好，今天早上看到你真好。
是的，我刚醒来。
你睡得好吗？
是的，我睡得很香。
那你呢，今天感觉怎么样？', NULL, 'Bonjour, c''est bien de te voir ce matin.
Oui, je me réveille tout juste.
Tu as fait un bon sommeil ?
Oui, j''ai bien dormi.
Et toi, comment tu te sens aujourd''hui ?', 34, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_003', '在面包店', 'dialogue', 'B1', '日常', 'Bonjour, je viens acheter du pain.
Bonjour. Que puis-je faire pour vous ?
Je voudrais une baguette et du pain complet.
Bien sûr. Je vais chercher la baguette et le pain complet.
Merci. Je vais la chercher pour vous.', '您好，我来买面包。
您好。我能为您做什么？
我想要一根法棍和全麦面包。
当然。我去找法棍和全麦面包。
谢谢。我去给您拿。', NULL, 'Bonjour, je viens acheter du pain.
Bonjour. Que puis-je faire pour vous ?
Je voudrais une baguette et du pain complet.
Bien sûr. Je vais chercher la baguette et le pain complet.
Merci. Je vais la chercher pour vous.', 39, 1, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_004', '邻里寒暄', 'monologue', 'B1', '日常', 'Bonjour, voilà un moment que je ne vous ai pas vu.
Oui, je suis allé en vacances à la campagne.
C''est bien, n''est-ce pas ?
Ah, vous avez des fleurs dans votre jardin.
Oui, c''est pour décorer ma maison.', '你好，有一段时间没见到你了。
是的，我去乡村度假了。
不错吧，不是吗？
啊，你花园里有花。
是的，为了装饰我的房子。', NULL, 'Bonjour, voilà un moment que je ne vous ai pas vu.
Oui, je suis allé en vacances à la campagne.
C''est bien, n''est-ce pas ?
Ah, vous avez des fleurs dans votre jardin.
Oui, c''est pour décorer ma maison.', 42, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_005', '周末计划', 'dialogue', 'B1', '日常', 'Bonjour, je cherche un plan pour ce week-end.
Oui, je peux t''aider. Que veux-tu faire ?
Je voudrais visiter un musée.
Bien sûr, il y a un musée d''art moderne à Paris.
Quand serais-tu libre ?
Je suis libre ce samedi après-midi.
Parfait, on va y aller ensemble.', '您好，我想找找这个周末的计划。
是的，我可以帮你。你想做什么？
我想去参观博物馆。
当然，巴黎有一个现代艺术博物馆。
你什么时候有空？
我周六下午有空。
太好了，我们一起去吧。', NULL, 'Bonjour, je cherche un plan pour ce week-end.
Oui, je peux t''aider. Que veux-tu faire ?
Je voudrais visiter un musée.
Bien sûr, il y a un musée d''art moderne à Paris.
Quand serais-tu libre ?
Je suis libre ce samedi après-midi.
Parfait, on va y aller ensemble.', 52, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_006', '今天的天气', 'monologue', 'B1', '日常', 'Aujourd''hui, le ciel est bleu et le soleil brille.
Il fait un peu frais au début, mais il va bientôt faire chaud.
Les oiseaux chantent dans les arbres et les fleurs commencent à fleurir.
C''est une belle journée pour se promener.', '今天，天空是蓝色的，阳光明媚。
起初有点凉爽，但很快就会变热。
鸟儿在树上唱歌，花儿开始绽放。
这是个适合散步的好天气。', NULL, 'Aujourd''hui, le ciel est bleu et le soleil brille.
Il fait un peu frais au début, mais il va bientôt faire chaud.
Les oiseaux chantent dans les arbres et les fleurs commencent à fleurir.
C''est une belle journée pour se promener.', 43, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_007', '借东西', 'dialogue', 'B1', '日常', 'Bonjour, je voulais emprunter ton livre.
D''accord, mais il est un peu abîmé.
Oh, désolé. Je vais le nettoyer.
Quand peux-tu me le rendre ?
Dans une semaine, si ça va.
Merci, c''est génial.', '您好，我想借你的书。
好的，但是书有点破旧了。
哦，对不起。我会把它擦干净的。
你什么时候能还给我？
一个星期后，如果可以的话。
谢谢，太好了。', NULL, 'Bonjour, je voulais emprunter ton livre.
D''accord, mais il est un peu abîmé.
Oh, désolé. Je vais le nettoyer.
Quand peux-tu me le rendre ?
Dans une semaine, si ça va.
Merci, c''est génial.', 36, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_b1_008', '预约理发', 'monologue', 'B1', '日常', 'Bonjour, je voudrais prendre un rendez-vous pour une coupe de cheveux.
Oui, bien sûr, je peux vous aider.
Quand voulez-vous venir ?
Je pensais à demain après-midi.
Parfait, je vous note pour 15h00.
Merci, c''est très gentil.
Je vous appelle pour confirmation demain matin.
D''accord, je vous attends.', '您好，我想预约剪头发。
当然可以，我可以帮您。
您想什么时候来？
我想明天下午。
太好了，我记下您15点。
谢谢，真是太好了。
我明天早上会打电话确认。
好的，我等着您。', NULL, 'Bonjour, je voudrais prendre un rendez-vous pour une coupe de cheveux.
Oui, bien sûr, je peux vous aider.
Quand voulez-vous venir ?
Je pensais à demain après-midi.
Parfait, je vous note pour 15h00.
Merci, c''est très gentil.
Je vous appelle pour confirmation demain matin.
D''accord, je vous attends.', 52, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_010', '乘坐地铁', 'monologue', 'B1', '出行', 'Je vais au travail en métro chaque matin.
J''arrive à la station et je m''attends à la ligne 1.
Je montais dans le train, mais il y avait un retard.
Je suis rentré chez moi, mais je suis allé à l''entreprise ce soir.
Le métro est pratique et rapide.', '我每天早上乘坐地铁去上班。
我到了地铁站，等待1号线。
我上了地铁，但是列车晚点了。
我回家去了，但是今晚我还是去了公司。
地铁既方便又快捷。', NULL, 'Je vais au travail en métro chaque matin.
J''arrive à la station et je m''attends à la ligne 1.
Je montais dans le train, mais il y avait un retard.
Je suis rentré chez moi, mais je suis allé à l''entreprise ce soir.
Le métro est pratique et rapide.', 51, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_011', '购买火车票', 'dialogue', 'B1', '出行', 'Bonjour, je voudrais acheter un billet de train pour demain.
D''accord, je vais vérifier les disponibilités.
Oui, il y a encore des places disponibles pour ce train.
Quelle heure est-ce que vous préférez ?
Je préfère le train à 14h00.
Très bien, je vais vous prendre un billet pour ce train à 14h00.', '您好，我想买明天去的车票。
好的，我去查一下是否有空位。
是的，这趟车还有空位。
您想坐几点的那一班？
我比较喜欢14点的车。
好的，我会帮您订14点的车票。', NULL, 'Bonjour, je voudrais acheter un billet de train pour demain.
D''accord, je vais vérifier les disponibilités.
Oui, il y a encore des places disponibles pour ce train.
Quelle heure est-ce que vous préférez ?
Je préfère le train à 14h00.
Très bien, je vais vous prendre un billet pour ce train à 14h00.', 54, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_012', '机场值机', 'monologue', 'B1', '出行', 'Bonjour, je suis ici pour enregistrer mon vol.
Oui, bien sûr. Vous devez d''abord remplir ce formulaire.
Merci. Voici mon passeport et ma carte d''identité.
D''accord, je vérifie. Votre vol est prévu pour demain à 10h.
Parfait. Je vous recommande de prendre un repas léger avant de monter à bord.', '您好，我是来办理登机的。
是的，当然。您首先需要填写这个表格。
谢谢。这是我的护照和身份证。
好的，我检查一下。您的航班定于明天10点。
太好了。我建议您登机前吃点轻食。', NULL, 'Bonjour, je suis ici pour enregistrer mon vol.
Oui, bien sûr. Vous devez d''abord remplir ce formulaire.
Merci. Voici mon passeport et ma carte d''identité.
D''accord, je vérifie. Votre vol est prévu pour demain à 10h.
Parfait. Je vous recommande de prendre un repas léger avant de monter à bord.', 53, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_003', '在面包店', 'dialogue', 'B2', '日常', 'Bonjour, madame, pouvez-vous me donner des conseils sur les pains?
Oui, bien sûr. Nous avons plusieurs types de pains, comme le pain complet et le pain de campagne.
Merci. Je voudrais essayer le pain complet. Quels sont les avantages du pain complet?
Le pain complet est riche en fibres et en nutriments. C''est bon pour la santé.
Très bien. Je vais prendre une baguette de pain complet. Combien coûte-t-elle?
La baguette de pain complet coûte 5 euros.
Merci. Je vais payer ici.
Vous êtes les bienvenus.', '你好，女士，你能给我一些建议关于面包吗？
当然可以。我们有很多种面包，比如全麦面包和乡村面包。
谢谢。我想尝试全麦面包。全麦面包有什么好处呢？
全麦面包富含纤维和营养素。对健康有益。
很好。我要买一条全麦面包。这个多少钱？
全麦面包条是5欧元。
谢谢。我在这儿付款。
欢迎光临。', NULL, 'Bonjour, madame, pouvez-vous me donner des conseils sur les pains?
Oui, bien sûr. Nous avons plusieurs types de pains, comme le pain complet et le pain de campagne.
Merci. Je voudrais essayer le pain complet. Quels sont les avantages du pain complet?
Le pain complet est riche en fibres et en nutriments. C''est bon pour la santé.
Très bien. Je vais prendre une baguette de pain complet. Combien coûte-t-elle?
La baguette de pain complet coûte 5 euros.
Merci. Je vais payer ici.
Vous êtes les bienvenus.', 89, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_006', '天气闲聊', 'monologue', 'B2', '日常', 'Hier, il faisait très beau.
Le soleil brillait et il n''y avait pas de nuages.
J''ai décidé de faire une promenade en ville.
Je suis allé au parc et j''ai vu beaucoup de gens en train de jouer.
Certains jouaient au football, d''autres au tennis.
Il y avait aussi des paresseux qui prenaient le soleil sur les bancs.
J''ai passé une journée magnifique.', '昨天天气非常好。
阳光明媚，没有云朵。
我决定去城里散步。
我去公园，看到很多人在玩。
一些人踢足球，一些人在打网球。
还有懒洋洋的人躺在长椅上晒太阳。
我度过了一个美好的日子。', NULL, 'Hier, il faisait très beau.
Le soleil brillait et il n''y avait pas de nuages.
J''ai décidé de faire une promenade en ville.
Je suis allé au parc et j''ai vu beaucoup de gens en train de jouer.
Certains jouaient au football, d''autres au tennis.
Il y avait aussi des paresseux qui prenaient le soleil sur les bancs.
J''ai passé une journée magnifique.', 68, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_008', '预约理发', 'monologue', 'B2', '日常', 'Bonjour, madame. Je voudrais prendre un rendez-vous pour une coupe de cheveux.
J''ai entendu parler de votre salon et je trouve votre travail incroyable.
Pourriez-vous me dire les horaires de votre salon?
Je travaille le matin, donc je cherche un créneau qui correspond à mon emploi du temps.
Merci beaucoup pour votre aide.
Je vous appelle bientôt pour confirmé le rendez-vous.', '您好，女士。我想预约理发。
我听说过你们的沙龙，觉得您的工作很棒。
能告诉我沙龙的营业时间吗？
我早上工作，所以我想找一个和我工作时间相符的时间段。
非常感谢您的帮助。
我马上给您打电话确认预约。', NULL, 'Bonjour, madame. Je voudrais prendre un rendez-vous pour une coupe de cheveux.
J''ai entendu parler de votre salon et je trouve votre travail incroyable.
Pourriez-vous me dire les horaires de votre salon?
Je travaille le matin, donc je cherche un créneau qui correspond à mon emploi du temps.
Merci beaucoup pour votre aide.
Je vous appelle bientôt pour confirmé le rendez-vous.', 65, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_009', '问路', 'dialogue', 'B2', '出行', 'Bonjour, excusez-moi, où se trouve la gare centrale ?
Je suis nouveau dans cette ville et j''ai besoin d''aller à la gare pour prendre le train.
Merci beaucoup, vous êtes très gentil.
Ah, la gare centrale est à deux pas de là, entre la place de la Mairie et la rue des Arts.
Oui, c''est exact, je viens de vous dire.
D''accord, je vais suivre votre indication.
Merci encore, je vous serais reconnaissant si vous pouviez me donner un conseil pour le restaurant près de la gare.', '你好，打扰一下，中央车站在哪里？
我在这座城市是新手，需要去车站坐火车。
非常感谢，你很友好。
啊，中央车站就在那里附近，在市政广场和艺术街之间。
是的，没错，我刚刚已经告诉你了。
好的，我会按照你的指示走。
再次感谢，如果你能给我一些建议，关于车站附近的餐厅，那就太感谢了。', NULL, 'Bonjour, excusez-moi, où se trouve la gare centrale ?
Je suis nouveau dans cette ville et j''ai besoin d''aller à la gare pour prendre le train.
Merci beaucoup, vous êtes très gentil.
Ah, la gare centrale est à deux pas de là, entre la place de la Mairie et la rue des Arts.
Oui, c''est exact, je viens de vous dire.
D''accord, je vais suivre votre indication.
Merci encore, je vous serais reconnaissant si vous pouviez me donner un conseil pour le restaurant près de la gare.', 91, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_b2_010', '地铁出行', 'monologue', 'B2', '出行', 'Je décide de prendre le métro pour me rendre à mon travail.
Je vérifie mon billet pour m''assurer que tout est en ordre.
Je monte dans le métro et choisis ma direction.
Les voyageurs sont nombreux, mais je trouve une place assise.
Je regarde mon téléphone pendant le voyage.
Enfin, je sors du métro à ma destination et continue à pied.', '我决定乘坐地铁去上班。
我检查了我的车票，确保一切正常。
我上了地铁，并选择了我的目的地。
乘客很多，但我找到了一个座位。
我在旅途中看着我的手机。
最后，我到达目的地并继续步行离开地铁站。', NULL, 'Je décide de prendre le métro pour me rendre à mon travail.
Je vérifie mon billet pour m''assurer que tout est en ordre.
Je monte dans le métro et choisis ma direction.
Les voyageurs sont nombreux, mais je trouve une place assise.
Je regarde mon téléphone pendant le voyage.
Enfin, je sors du métro à ma destination et continue à pied.', 62, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_011', '购买火车票', 'dialogue', 'B2', '出行', 'Bonjour, je voudrais acheter un billet de train pour Paris.
Oui, bien sûr, je peux vous aider. Vous avez une date précise en tête ?
Oui, je veux partir le 15 juillet.
Parfait, je vais vérifier les disponibilités pour ce jour-là.
Il y a des billets disponibles. Vous préférez le TGV ou le TER ?
Je pense que le TGV serait plus rapide.
Très bien, je vais réserver un billet pour le TGV du 15 juillet.
Merci, c''est tout pour aujourd''hui.', '你好，我想买一张去巴黎的火车票。
当然可以，我可以帮你。你有一个确切的日期吗？
是的，我想7月15日出发。
太好了，我会检查那天的可用性。
有票可用。你更喜欢TGV还是TER？
我觉得TGV会更快。
很好，我会为你预订7月15日的TGV票。
谢谢，今天就到这里。', NULL, 'Bonjour, je voudrais acheter un billet de train pour Paris.
Oui, bien sûr, je peux vous aider. Vous avez une date précise en tête ?
Oui, je veux partir le 15 juillet.
Parfait, je vais vérifier les disponibilités pour ce jour-là.
Il y a des billets disponibles. Vous préférez le TGV ou le TER ?
Je pense que le TGV serait plus rapide.
Très bien, je vais réserver un billet pour le TGV du 15 juillet.
Merci, c''est tout pour aujourd''hui.', 80, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_012', '机场值机', 'monologue', 'B2', '出行', 'Je suis à l''aéroport pour prendre mon vol pour Paris.
Je me suis rendu au guichet d''enregistrement et j''ai pris mon billet d''avion.
Ensuite, je suis allé à la sécurité pour passer le contrôle de bagages.
Puis, je suis monté dans l''avion sans difficulté.
Maintenant, je suis assis dans mon siège et je prépare mon vol.
Je suis impatient de voir Paris.', '我在机场准备登机去巴黎。
我到了值机柜台，取了机票。
然后我去安检处过行李检查。
之后，我顺利地上了飞机。
现在，我坐在我的座位上，准备起飞。
我迫不及待地想看看巴黎。', NULL, 'Je suis à l''aéroport pour prendre mon vol pour Paris.
Je me suis rendu au guichet d''enregistrement et j''ai pris mon billet d''avion.
Ensuite, je suis allé à la sécurité pour passer le contrôle de bagages.
Puis, je suis monté dans l''avion sans difficulté.
Maintenant, je suis assis dans mon siège et je prépare mon vol.
Je suis impatient de voir Paris.', 67, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_005', '周末计划', 'dialogue', 'A2', '日常', 'Bonjour, tu as des plans pour ce week-end ?
Oui, je vais à la plage avec mes amis.
Très bien ! Et demain, que feras-tu ?
Je vais au cinéma pour voir un film d''action.', '你好，你周末有什么计划吗？
是的，我和朋友们要去海滩。
很好！明天你打算做什么？
我打算去看一部动作片。', NULL, 'Bonjour, tu as des plans pour ce week-end ?
Oui, je vais à la plage avec mes amis.
Très bien ! Et demain, que feras-tu ?
Je vais au cinéma pour voir un film d''action.', 35, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_009', '问路', 'dialogue', 'A2', '出行', 'Bonjour, madame. Où se trouve la gare ?
Je ne sais pas, désolée.
Peut-être dans la rue principale ?
Oui, c''est dans la rue principale. Allez tout droit.
Merci, bonne route !', '你好，女士。火车站在哪里？
我不知道，很抱歉。
可能在主街上？
是的，在主街上。一直往前走。
谢谢，祝您旅途愉快！', NULL, 'Bonjour, madame. Où se trouve la gare ?
Je ne sais pas, désolée.
Peut-être dans la rue principale ?
Oui, c''est dans la rue principale. Allez tout droit.
Merci, bonne route !', 31, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_002', '超市购物', 'monologue', 'B1', '日常', 'Je suis allé à la supermarché aujourd''hui.
Je cherchais des produits alimentaires.
J''ai pris du pain, du lait, des œufs et des légumes.
Ensuite, j''ai acheté des produits d''hygiène personnelle.
J''ai payé avec ma carte bancaire.
C''était rapide et sans problème.', '我今天去了超市。
我在找食品。
我买了面包、牛奶、鸡蛋和蔬菜。
然后我买了个人卫生用品。
我用银行卡付款。
这很快速，也没有问题。', NULL, 'Je suis allé à la supermarché aujourd''hui.
Je cherchais des produits alimentaires.
J''ai pris du pain, du lait, des œufs et des légumes.
Ensuite, j''ai acheté des produits d''hygiène personnelle.
J''ai payé avec ma carte bancaire.
C''était rapide et sans problème.', 47, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_009', '问路', 'dialogue', 'B1', '出行', 'Bonjour, je cherche la gare. Pouvez-vous me dire comment y aller ?
Oui, bien sûr. Prenez le bus 12 et descendez à la station de métro.
Merci. Et où est la station de métro ?
Elle est juste à côté de l''école.
Merci encore.', '您好，我在找火车站。您能告诉我怎么去吗？
是的，当然。坐12路公交车，然后在地铁站下车。
谢谢。地铁站在哪里？
就在学校旁边。
再次谢谢。', NULL, 'Bonjour, je cherche la gare. Pouvez-vous me dire comment y aller ?
Oui, bien sûr. Prenez le bus 12 et descendez à la station de métro.
Merci. Et où est la station de métro ?
Elle est juste à côté de l''école.
Merci encore.', 43, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b1_013', '打车出行', 'dialogue', 'B1', '出行', 'Bonjour, j''aimerais un taxi pour l''aéroport.
D''accord, je viens vous chercher dans cinq minutes.
Merci. Je vais préparer mes bagages.
Quand est-ce que vous prévoyez d''arriver à l''aéroport ?
Je prévois d''arriver dans une heure environ.', '您好，我想打车去机场。
好的，我五分钟后过去接您。
谢谢。我去准备行李。
您预计什么时候到机场？
我预计一个小时左右到。', NULL, 'Bonjour, j''aimerais un taxi pour l''aéroport.
D''accord, je viens vous chercher dans cinq minutes.
Merci. Je vais préparer mes bagages.
Quand est-ce que vous prévoyez d''arriver à l''aéroport ?
Je prévois d''arriver dans une heure environ.', 42, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_b1_015', '公交换乘', 'dialogue', 'B1', '出行', 'Bonjour, je voudrais savoir comment je peux changer de ligne.
Oui, bien sûr. Vous devez descendre à la station suivante.
Quand est-ce que le prochain bus arrive ?
Il arrive dans environ cinq minutes.
Merci pour l''information.', '您好，我想知道我怎样换乘线路。
是的，当然。您需要在下一站下车。
下一班车什么时候到？
大约五分钟后到。
谢谢您提供的信息。', NULL, 'Bonjour, je voudrais savoir comment je peux changer de ligne.
Oui, bien sûr. Vous devez descendre à la station suivante.
Quand est-ce que le prochain bus arrive ?
Il arrive dans environ cinq minutes.
Merci pour l''information.', 38, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_001', '早晨起床', 'dialogue', 'B2', '日常', 'Bonjour, comment ça va ?
Je suis très fatigue, j''ai beaucoup dormi hier soir.
Oh, tu as dû avoir un sommeil léger.
Non, au contraire, j''ai bien dormi.
Tu devrais peut-être faire plus de sport.
C''est une bonne idee, je vais commencer demain.', '你好，今天怎么样？
我有点累，昨晚睡得很多。
哦，你昨晚一定睡得很轻。
不是的，恰恰相反，我睡得很好。
你可能需要多运动一下。
这是个好主意，我明天就开始。', NULL, 'Bonjour, comment ça va ?
Je suis très fatigue, j''ai beaucoup dormi hier soir.
Oh, tu as dû avoir un sommeil léger.
Non, au contraire, j''ai bien dormi.
Tu devrais peut-être faire plus de sport.
C''est une bonne idee, je vais commencer demain.', 46, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_004', '邻里寒暄', 'monologue', 'B2', '日常', 'Bonjour, madame Tanguy, comment ça va ?
Je suis très bien, merci, et vous ?
Oh, ça va bien aussi, merci. Vous avez passé un bon week-end ?
Oui, c''est vrai, j''ai passé un excellent week-end.
J''ai visité un musée avec mes enfants.
C''est toujours agréable de passer du temps en famille.
Et vous, avez-vous des projets pour ce week-end ?', '你好，唐吉女士，你好吗？
我很好，谢谢，你呢？
哦，我也很好，谢谢。你周末过得怎么样？
是的，确实，我周末过得很愉快。
我和孩子们去参观了博物馆。
和家人共度时光总是很愉快。
那你呢，这个周末有什么计划？', NULL, 'Bonjour, madame Tanguy, comment ça va ?
Je suis très bien, merci, et vous ?
Oh, ça va bien aussi, merci. Vous avez passé un bon week-end ?
Oui, c''est vrai, j''ai passé un excellent week-end.
J''ai visité un musée avec mes enfants.
C''est toujours agréable de passer du temps en famille.
Et vous, avez-vous des projets pour ce week-end ?', 65, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_007', '借东西', 'dialogue', 'B2', '日常', 'Tu peux me prêter ton livre de français, s''il te plaît ?
Non, je l''ai prêté à mon ami hier.
D''accord, je vais chercher un autre livre.
Tu as besoin de ce livre pour quel sujet ?
Pour le cours de français.
Oh, je comprends. Je vais te l''emprunter aussi demain.
D''accord, je suis content que ça soit résolu.', '你能把你的法语书借给我吗？
不，我昨天借给朋友了。
好的，我去找另一本书。
你需要这本书做什么？
为了法语课。
哦，我明白了。我明天也借你的。
好的，我很高兴问题解决了。', NULL, 'Tu peux me prêter ton livre de français, s''il te plaît ?
Non, je l''ai prêté à mon ami hier.
D''accord, je vais chercher un autre livre.
Tu as besoin de ce livre pour quel sujet ?
Pour le cours de français.
Oh, je comprends. Je vais te l''emprunter aussi demain.
D''accord, je suis content que ça soit résolu.', 62, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_015', '公交换乘', 'dialogue', 'B2', '出行', 'Bonjour, pouvez-vous me dire où est la station de métro la plus proche ?
Oui, c''est à deux stations de bus.
Merci, et où puis-je trouver la ligne 4 ?
Elle passe devant la bibliothèque.
Parfait, et que dois-je faire une fois à la station de métro ?
Vous devez prendre la ligne 4 en direction de la gare.
Merci encore, c''est très utile.', '你好，你能告诉我最近的地铁站在哪里吗？
是的，有两个公交站。
谢谢，我在哪里能找到4号线？
它经过图书馆。
太好了，一旦到了地铁站我该做什么？
您需要乘坐开往火车站的4号线。
再次感谢，非常有用。', NULL, 'Bonjour, pouvez-vous me dire où est la station de métro la plus proche ?
Oui, c''est à deux stations de bus.
Merci, et où puis-je trouver la ligne 4 ?
Elle passe devant la bibliothèque.
Parfait, et que dois-je faire une fois à la station de métro ?
Vous devez prendre la ligne 4 en direction de la gare.
Merci encore, c''est très utile.', 64, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_007', '借东西', 'dialogue', 'A2', '日常', 'Bonjour, je pourrais emprunter ton livre, s''il te plaît ?
Bien sûr, tu peux le prendre.
Merci. D''où vient ce livre ?
C''est un cadeau de ma grand-mère.
Oh, c''est sympa. Merci encore !', '你好，我能不能借你的书，拜托？
当然可以，你拿去吧。
谢谢。这本书是从哪里来的？
是我奶奶送的礼物。
哦，真不错。再次谢谢！', NULL, 'Bonjour, je pourrais emprunter ton livre, s''il te plaît ?
Bien sûr, tu peux le prendre.
Merci. D''où vient ce livre ?
C''est un cadeau de ma grand-mère.
Oh, c''est sympa. Merci encore !', 36, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_002', '超市购物', 'monologue', 'B2', '日常', 'Aujourd''hui, je vais faire mes courses au supermarché.
Je suis déjà à la caisse.
Le caissier me demande mon numéro de carte.
Je le donne et il commence à scanner mes produits.
Il y a du pain, du lait, des fruits et des légumes.
Je paye avec ma carte bancaire.
Ensuite, je vais chercher mon sac à dos et je quitte le supermarché.', '今天，我要去超市购物。
我已经站在收银台前。
收银员问我卡号。
我给了他，然后他开始扫描我的商品。
有面包、牛奶、水果和蔬菜。
我用银行卡支付。
然后我去拿我的背包，然后离开超市。', NULL, 'Aujourd''hui, je vais faire mes courses au supermarché.
Je suis déjà à la caisse.
Le caissier me demande mon numéro de carte.
Je le donne et il commence à scanner mes produits.
Il y a du pain, du lait, des fruits et des légumes.
Je paye avec ma carte bancaire.
Ensuite, je vais chercher mon sac à dos et je quitte le supermarché.', 64, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_a2_004', '邻里寒暄', 'monologue', 'A2', '日常', 'Bonjour, madame. Comment ça va ?
Très bien, merci. Et vous ?
Pas mal, merci. Je vais bientôt retourner à la maison.
Ah, c''est bien. Bonne soirée, madame.', '你好，女士。你好吗？
很好，谢谢。您呢？
还不错，谢谢。我马上就要回家了。
啊，那很好。祝您晚上好，女士。', NULL, 'Bonjour, madame. Comment ça va ?
Très bien, merci. Et vous ?
Pas mal, merci. Je vais bientôt retourner à la maison.
Ah, c''est bien. Bonne soirée, madame.', 27, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, audio_url, audio_text, word_count, sort_order, created_at, updated_at)
VALUES
  ('gen_a2_015', '公交换乘', 'dialogue', 'A2', '出行', 'Bonjour, madame. Où est le bus pour Paris ?
Je suis désolée, je ne connais pas. Essayez de demander à quelqu''un.
Merci. Je vais voir si quelqu''un peut m''aider.
Merci encore. Je vous remercie de votre aide.', '你好，女士。去巴黎的公交车在哪里？
抱歉，我不知道。你可以试着问一下别人。
谢谢。我去看看是否有人能帮到我。
再次感谢。非常感谢你的帮助。', NULL, 'Bonjour, madame. Où est le bus pour Paris ?
Je suis désolée, je ne connais pas. Essayez de demander à quelqu''un.
Merci. Je vais voir si quelqu''un peut m''aider.
Merci encore. Je vous remercie de votre aide.', 39, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'),
  ('gen_b2_013', '打车出行', 'dialogue', 'B2', '出行', 'Bonjour, je voudrais un taxi pour l''aéroport.
D''accord, je vous envoie un taxi tout de suite.
Merci. Combien coûte le trajet ?
Il coûte environ 30 euros.
Merci. Je vais payer par carte.
D''accord, je vous prépare le reçu.
Merci encore.', '你好，我想打车去机场。
好的，我马上派一辆车过去。
谢谢。车费多少钱？
大概30欧元。
谢谢。我用卡支付。
好的，我给你准备收据。
再次谢谢。', NULL, 'Bonjour, je voudrais un taxi pour l''aéroport.
D''accord, je vous envoie un taxi tout de suite.
Merci. Combien coûte le trajet ?
Il coûte environ 30 euros.
Merci. Je vais payer par carte.
D''accord, je vous prépare le reçu.
Merci encore.', 42, 0, '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

-- ============================================================ §2 input_lines
INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a2_001', 1, 'A', 'Bonjour ! Je voudrais une baguette, s''il vous plaît.', '你好！我想要一根法棍，谢谢。', NULL),
  ('inp_a2_001', 2, 'B', 'Bien sûr ! Vous la voulez chaude ?', '当然！您要热的吗？', NULL),
  ('inp_a2_001', 3, 'A', 'Oui, chaude, s''il vous plaît. Et un croissant aussi.', '是的，要热的。再来一个牛角包。', NULL),
  ('inp_a2_001', 4, 'B', 'D''accord. Ça fait quatre euros cinquante.', '好的。一共四欧元五十。', NULL),
  ('inp_a2_001', 5, 'A', 'Voilà. Vous acceptez la carte ?', '给您。您接受刷卡吗？', NULL),
  ('inp_a2_001', 6, 'B', 'Oui, sans problème. Merci et bonne journée !', '是的，没问题。谢谢，祝您愉快！', NULL),
  ('inp_a2_002', 1, 'A', 'Excusez-moi, où est la gare, s''il vous plaît ?', '打扰一下，请问火车站在哪里？', NULL),
  ('inp_a2_002', 2, 'B', 'La gare ? C''est tout droit, puis à gauche.', '火车站？一直往前走，然后左转。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a2_002', 3, 'A', 'C''est loin d''ici ?', '离这里远吗？', NULL),
  ('inp_a2_002', 4, 'B', 'Non, à peu près cinq minutes à pied.', '不远，大约步行五分钟。', NULL),
  ('inp_a2_002', 5, 'A', 'Merci beaucoup, monsieur.', '非常感谢，先生。', NULL),
  ('inp_a2_002', 6, 'B', 'De rien. Bon chemin !', '不客气。一路顺风！', NULL),
  ('inp_a2_003', 1, 'A', 'Bonsoir, une table pour deux, s''il vous plaît.', '晚上好，两人位，谢谢。', NULL),
  ('inp_a2_003', 2, 'B', 'Bonsoir ! Suivez-moi, s''il vous plaît.', '晚上好！请跟我来。', NULL),
  ('inp_a2_003', 3, 'A', 'Je vais prendre un steak frites et une salade.', '我要一份牛排薯条和一份沙拉。', NULL),
  ('inp_a2_003', 4, 'B', 'Très bien. Et comme boisson ?', '好的。喝点什么？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a2_003', 5, 'A', 'Un verre d''eau, s''il vous plaît.', '一杯水，谢谢。', NULL),
  ('inp_a2_003', 6, 'B', 'D''accord, je vous apporte ça tout de suite.', '好的，我马上给您端上来。', NULL),
  ('inp_a2_004', 1, NULL, 'Je m''appelle Marie et j''ai vingt-cinq ans.', '我叫玛丽，今年二十五岁。', NULL),
  ('inp_a2_004', 2, NULL, 'Je viens de Chine, mais j''habite à Paris maintenant.', '我来自中国，但现在住在巴黎。', NULL),
  ('inp_a2_004', 3, NULL, 'Je travaille dans un petit bureau près de la gare.', '我在火车站附近的一个小办公室工作。', NULL),
  ('inp_a2_004', 4, NULL, 'J''aime lire, cuisiner et faire du sport.', '我喜欢读书、做饭和运动。', NULL),
  ('inp_a2_004', 5, NULL, 'Je parle chinois et un peu de français.', '我说中文和一点法语。', NULL),
  ('inp_a2_004', 6, NULL, 'Ravi de vous rencontrer !', '很高兴认识您！', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a2_005', 1, NULL, 'Aujourd''hui, il fait beau à Paris.', '今天巴黎天气很好。', NULL),
  ('inp_a2_005', 2, NULL, 'Le ciel est bleu et il y a du soleil.', '天空是蓝色的，阳光明媚。', NULL),
  ('inp_a2_005', 3, NULL, 'Mais il fait un peu froid ce matin.', '但是今天早上有点冷。', NULL),
  ('inp_a2_005', 4, NULL, 'Je porte un manteau et une écharpe.', '我穿着外套和围巾。', NULL),
  ('inp_a2_005', 5, NULL, 'Demain, il va pleuvoir, je crois.', '我想明天要下雨。', NULL),
  ('inp_a2_005', 6, NULL, 'Alors, je vais prendre mon parapluie.', '所以我会带上我的雨伞。', NULL),
  ('inp_a2_006', 1, 'A', 'Bonjour, je cherche un cadeau pour mon ami.', '你好，我在给我朋友找一份礼物。', NULL),
  ('inp_a2_006', 2, 'B', 'Qu''est-ce que vous aimez ? On a de jolis livres.', '您喜欢什么？我们有漂亮的书。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a2_006', 3, 'A', 'Hum, je préfère quelque chose de petit et pas cher.', '嗯，我更喜欢小巧又不贵的东西。', NULL),
  ('inp_a2_006', 4, 'B', 'Regardez ces stylos, ils sont très bien et pas chers.', '看看这些钢笔，很好而且不贵。', NULL),
  ('inp_a2_006', 5, 'A', 'Je vais en prendre deux, merci.', '我买两支吧，谢谢。', NULL),
  ('inp_a2_006', 6, 'B', 'Voilà, cinq euros. Merci et au revoir !', '给您，五欧元。谢谢，再见！', NULL),
  ('inp_a2_007', 1, 'A', 'Bonjour, je voudrais un café, s''il vous plaît.', '你好，我想要一杯咖啡。', NULL),
  ('inp_a2_007', 2, 'B', 'Bonjour ! Un café noir ou un café au lait ?', '您好！黑咖啡还是牛奶咖啡？', NULL),
  ('inp_a2_007', 3, 'A', 'Un café au lait, s''il vous plaît.', '牛奶咖啡，谢谢。', NULL),
  ('inp_a2_007', 4, 'B', 'Vous le voulez avec du sucre ?', '您要加糖吗？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a2_007', 5, 'A', 'Non, merci. Sans sucre.', '不用，谢谢。不加糖。', NULL),
  ('inp_a2_007', 6, 'B', 'Très bien. Ça fait trois euros.', '好的。一共三欧元。', NULL),
  ('inp_b1_001', 1, 'A', 'Bonjour, j''appelle au sujet de l''appartement à louer.', '您好，我打电话是想问租房的事。', NULL),
  ('inp_b1_001', 2, 'B', 'Oui, bonjour. Il est encore disponible.', '是的，您好。房子还空着。', NULL),
  ('inp_b1_001', 3, 'A', 'Pourriez-vous me dire le montant du loyer ?', '您能告诉我租金是多少吗？', NULL),
  ('inp_b1_001', 4, 'B', 'Bien sûr. C''est six cents euros par mois, charges comprises.', '当然。每月六百欧元，含杂费。', NULL),
  ('inp_b1_001', 5, 'A', 'Est-ce que les animaux sont acceptés ?', '可以养宠物吗？', NULL),
  ('inp_b1_001', 6, 'B', 'Non, désolé, mais il y a un parc juste à côté.', '抱歉，不行，不过旁边就有个公园。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b1_002', 1, 'A', 'Bonjour docteur, je ne me sens pas très bien.', '医生您好，我感觉不太舒服。', NULL),
  ('inp_b1_002', 2, 'B', 'Bonjour. Depuis quand avez-vous mal à la tête ?', '您好。您头疼多久了？', NULL),
  ('inp_b1_002', 3, 'A', 'Depuis deux jours, et j''ai aussi un peu de fièvre.', '两天了，还有点发烧。', NULL),
  ('inp_b1_002', 4, 'B', 'Avez-vous pris des médicaments ?', '您吃药了吗？', NULL),
  ('inp_b1_002', 5, 'A', 'Non, pas encore. Je voulais vous voir d''abord.', '还没有。我想先来看看。', NULL),
  ('inp_b1_002', 6, 'B', 'D''accord. Je vais vous faire une ordonnance.', '好的。我给您开个处方。', NULL),
  ('inp_b1_003', 1, 'A', 'Salut Paul, comment s''est passée ta semaine ?', '嗨保罗，你这周过得怎么样？', NULL),
  ('inp_b1_003', 2, 'B', 'Assez bien, mais j''ai été très occupé au bureau.', '还不错，不过我在办公室很忙。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b1_003', 3, 'A', 'Moi aussi, j''ai eu beaucoup de réunions.', '我也是，我开了很多会。', NULL),
  ('inp_b1_003', 4, 'B', 'Tu as raison, on travaille trop ces temps-ci.', '你说得对，我们最近工作太多了。', NULL),
  ('inp_b1_003', 5, 'A', 'Oui. Heureusement, le week-end arrive bientôt.', '是啊。好在周末快到了。', NULL),
  ('inp_b1_003', 6, 'B', 'On devrait aller prendre un verre vendredi soir !', '我们周五晚上该去喝一杯！', NULL),
  ('inp_b1_004', 1, NULL, 'Hier, j''ai pris le train pour aller à Lyon.', '昨天我坐火车去了里昂。', NULL),
  ('inp_b1_004', 2, NULL, 'Le départ était à huit heures, mais le train a eu du retard.', '八点出发，但火车晚点了。', NULL),
  ('inp_b1_004', 3, NULL, 'J''attendais sur le quai avec une dame âgée.', '我和一位老太太在站台上等车。', NULL),
  ('inp_b1_004', 4, NULL, 'Heureusement, nous avons trouvé des places assises.', '幸运的是，我们找到了座位。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b1_004', 5, NULL, 'Pendant le voyage, j''ai lu un magazine et j''ai écouté de la musique.', '旅途中我读了杂志，听了音乐。', NULL),
  ('inp_b1_004', 6, NULL, 'Nous sommes arrivés enfin à midi.', '我们终于在中午到达了。', NULL),
  ('inp_b1_005', 1, 'A', 'Tu es libre samedi soir ? Je voudrais t''inviter au restaurant.', '周六晚上你有空吗？我想请你去餐厅。', NULL),
  ('inp_b1_005', 2, 'B', 'Oui, avec plaisir ! À quelle heure ?', '好啊，很乐意！几点？', NULL),
  ('inp_b1_005', 3, 'A', 'Vers dix-neuf heures, ça te va ?', '七点左右，你方便吗？', NULL),
  ('inp_b1_005', 4, 'B', 'Oui, très bien. On se retrouve où ?', '好的。我们在哪儿见？', NULL),
  ('inp_b1_005', 5, 'A', 'Devant le cinéma, près de la place centrale.', '电影院门口，中央广场附近。', NULL),
  ('inp_b1_005', 6, 'B', 'Parfait. Je t''attendrai là. À samedi !', '完美。我在那儿等你。周六见！', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b1_006', 1, NULL, 'Ce matin, j''ai téléphoné à mon frère qui habite à Marseille.', '今天早上我给住在马赛的哥哥打了电话。', NULL),
  ('inp_b1_006', 2, NULL, 'Malheureusement, il n''a pas répondu du premier coup.', '不幸的是，他第一次没接。', NULL),
  ('inp_b1_006', 3, NULL, 'J''ai laissé un message sur son répondeur.', '我在他的答录机上留了言。', NULL),
  ('inp_b1_006', 4, NULL, 'Deux heures plus tard, il m''a rappelé.', '两小时后，他回了电话。', NULL),
  ('inp_b1_006', 5, NULL, 'Nous avons parlé de nos parents et de nos projets.', '我们聊了父母和我们的计划。', NULL),
  ('inp_b1_006', 6, NULL, 'La communication a duré presque une heure.', '通话持续了将近一个小时。', NULL),
  ('inp_b1_007', 1, 'A', 'Bonjour, je voudrais envoyer ce paquet en Chine.', '您好，我想把这个包裹寄到中国。', NULL),
  ('inp_b1_007', 2, 'B', 'Bonjour. Vous voulez l''envoyer par avion ou par bateau ?', '您好。您想空运还是海运？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b1_007', 3, 'A', 'Par avion, s''il vous plaît. Combien de temps ça prend ?', '空运吧。要多久？', NULL),
  ('inp_b1_007', 4, 'B', 'À peu près dix jours. Ça coûte vingt euros.', '大约十天。费用是二十欧元。', NULL),
  ('inp_b1_007', 5, 'A', 'D''accord. Je vais aussi acheter des timbres.', '好的。我还要买些邮票。', NULL),
  ('inp_b1_007', 6, 'B', 'Très bien, voici votre reçu et vos timbres.', '好的，这是您的收据和邮票。', NULL),
  ('inp_b2_001', 1, NULL, 'Ces dernières années, la question de l''environnement est devenue centrale.', '近年来，环境问题已成为核心议题。', NULL),
  ('inp_b2_001', 2, NULL, 'Beaucoup de villes cherchent à réduire leurs déchets et leur consommation d''énergie.', '许多城市试图减少垃圾和能源消耗。', NULL),
  ('inp_b2_001', 3, NULL, 'Le tri sélectif, par exemple, est maintenant courant dans les foyers français.', '例如垃圾分类如今在法国家庭很普遍。', NULL),
  ('inp_b2_001', 4, NULL, 'Pourtant, les habitudes individuelles ne suffisent pas à elles seules.', '然而，仅靠个人习惯是不够的。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b2_001', 5, NULL, 'Il faut aussi que les entreprises prennent leurs responsabilités.', '企业也必须承担起责任。', NULL),
  ('inp_b2_001', 6, NULL, 'À mon avis, seule une action collective peut réellement changer la situation.', '在我看来，只有集体行动才能真正改变现状。', NULL),
  ('inp_b2_002', 1, 'A', 'Je pense que notre projet prend trop de retard.', '我觉得我们的项目拖延太久了。', NULL),
  ('inp_b2_002', 2, 'B', 'Je suis d''accord, mais il nous manque des ressources.', '我同意，但我们缺少资源。', NULL),
  ('inp_b2_002', 3, 'A', 'Faut-il demander de l''aide à une autre équipe ?', '要不要向另一个团队求助？', NULL),
  ('inp_b2_002', 4, 'B', 'Ce serait utile, à condition de clarifier les rôles.', '这会有用，前提是明确分工。', NULL),
  ('inp_b2_002', 5, 'A', 'Alors, je propose qu''on se réunisse dès lundi.', '那我建议我们周一就开会。', NULL),
  ('inp_b2_002', 6, 'B', 'Bonne idée. J''enverrai l''ordre du jour cet après-midi.', '好主意。我今天下午发议程。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b2_003', 1, 'A', 'Tu as remarqué une différence entre la culture chinoise et la culture française ?', '你注意到中国文化和法国文化的差异了吗？', NULL),
  ('inp_b2_003', 2, 'B', 'Oui, par exemple, les Français attachent beaucoup d''importance aux repas.', '是的，比如法国人非常重视用餐。', NULL),
  ('inp_b2_003', 3, 'A', 'C''est vrai, un repas peut durer plusieurs heures ici.', '确实，这里一顿饭能吃好几个小时。', NULL),
  ('inp_b2_003', 4, 'B', 'En Chine, on partage souvent les plats au milieu de la table.', '在中国，大家常常分享桌中间的菜。', NULL),
  ('inp_b2_003', 5, 'A', 'C''est une belle coutume, mais je ne m''y suis pas encore habitué.', '这是很好的习俗，但我还没习惯。', NULL),
  ('inp_b2_003', 6, 'B', 'Ça vient avec le temps. L''important est de rester curieux.', '慢慢来。重要的是保持好奇。', NULL),
  ('inp_b2_004', 1, NULL, 'De nos jours, les médias sociaux occupent une place prépondérante dans notre vie.', '如今，社交媒体在我们的生活中占据主导地位。', NULL),
  ('inp_b2_004', 2, NULL, 'L''information circule plus vite que jamais, mais sa fiabilité reste incertaine.', '信息传播比以往更快，但可靠性仍不确定。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b2_004', 3, NULL, 'Il est donc essentiel de développer un esprit critique.', '因此培养批判精神至关重要。', NULL),
  ('inp_b2_004', 4, NULL, 'Avant de croire une nouvelle, je vérifie toujours plusieurs sources.', '在相信一条新闻前，我总会核实多个来源。', NULL),
  ('inp_b2_004', 5, NULL, 'Les journalistes ont aussi un rôle important à jouer.', '记者也扮演着重要角色。', NULL),
  ('inp_b2_004', 6, NULL, 'Leur responsabilité est de distinguer les faits des opinions.', '他们的责任是区分事实与观点。', NULL),
  ('inp_b2_005', 1, 'A', 'Le télétravail a complètement changé notre manière de travailler.', '远程办公彻底改变了我们的工作方式。', NULL),
  ('inp_b2_005', 2, 'B', 'Oui, mais je crois qu''il a aussi ses limites.', '是的，但我认为它也有局限。', NULL),
  ('inp_b2_005', 3, 'A', 'Par exemple ?', '比如呢？', NULL),
  ('inp_b2_005', 4, 'B', 'On perd le contact humain et la séparation entre vie privée et travail.', '我们失去了人际接触，也模糊了私生活与工作的界限。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b2_005', 5, 'A', 'C''est vrai, mais on gagne beaucoup de temps en transport.', '确实，但我们在通勤上省了很多时间。', NULL),
  ('inp_b2_005', 6, 'B', 'Peut-être que la solution est un modèle hybride, à mi-chemin.', '也许解决方案是折中的混合模式。', NULL),
  ('inp_b2_006', 1, 'A', 'Bonjour, merci de me recevoir. Je m''intéresse beaucoup à ce poste.', '您好，感谢接待。我对这个职位很感兴趣。', NULL),
  ('inp_b2_006', 2, 'B', 'Bonjour. Pouvez-vous vous présenter en quelques mots ?', '您好。您能简单介绍一下自己吗？', NULL),
  ('inp_b2_006', 3, 'A', 'J''ai cinq ans d''expérience dans le marketing digital.', '我有五年数字营销经验。', NULL),
  ('inp_b2_006', 4, 'B', 'Quelles sont vos principales qualités, selon vous ?', '您觉得自己最大的优点是什么？', NULL),
  ('inp_b2_006', 5, 'A', 'Je suis organisé et je m''adapte facilement au changement.', '我有条理，而且能轻松适应变化。', NULL),
  ('inp_b2_006', 6, 'B', 'Très bien. Nous vous contacterons la semaine prochaine.', '很好。我们下周会联系您。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_b2_007', 1, NULL, 'Vivre en grande ville présente des avantages indéniables.', '住在大城市有不可否认的优势。', NULL),
  ('inp_b2_007', 2, NULL, 'On y trouve une variété de services et de cultures exceptionnelle.', '这里能找到格外丰富的服务和文化。', NULL),
  ('inp_b2_007', 3, NULL, 'Mais le coût de la vie y est souvent élevé.', '但生活成本往往很高。', NULL),
  ('inp_b2_007', 4, NULL, 'Le bruit et la pollution pèsent aussi sur le quotidien.', '噪音和污染也影响着日常生活。', NULL),
  ('inp_b2_007', 5, NULL, 'Malgré tout, beaucoup de jeunes choisissent de s''y installer.', '尽管如此，许多年轻人还是选择在此定居。', NULL),
  ('inp_b2_007', 6, NULL, 'C''est un choix qui reflète nos aspirations et nos priorités.', '这个选择反映了我们的抱负与优先事项。', NULL),
  ('inp_a1_001', 1, NULL, 'Bonjour ! Je m’appelle Léa.', '你好！我叫蕾阿。', NULL),
  ('inp_a1_001', 2, NULL, 'Je suis française.', '我是法国人。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_001', 3, NULL, 'J’ai vingt ans.', '我二十岁。', NULL),
  ('inp_a1_001', 4, NULL, 'J’habite à Lyon.', '我住在里昂。', NULL),
  ('inp_a1_001', 5, NULL, 'Je parle français et un peu de chinois.', '我说法语和一点中文。', NULL),
  ('inp_a1_001', 6, NULL, 'Enchantée !', '很高兴认识你！', NULL),
  ('inp_a1_002', 1, NULL, 'J’ai un chat.', '我有一只猫。', NULL),
  ('inp_a1_002', 2, NULL, 'Il s’appelle Mimi.', '它叫咪咪。', NULL),
  ('inp_a1_002', 3, NULL, 'J’ai aussi un vélo.', '我还有一辆自行车。', NULL),
  ('inp_a1_002', 4, NULL, 'Je n’ai pas de voiture.', '我没有汽车。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_002', 5, NULL, 'Tu as un chien ?', '你有狗吗？', NULL),
  ('inp_a1_002', 6, NULL, 'Non, je n’ai pas de chien.', '不，我没有狗。', NULL),
  ('inp_a1_003', 1, NULL, 'Il est huit heures.', '现在八点。', NULL),
  ('inp_a1_003', 2, NULL, 'Je me lève à sept heures.', '我七点起床。', NULL),
  ('inp_a1_003', 3, NULL, 'J’ai deux frères.', '我有两个兄弟。', NULL),
  ('inp_a1_003', 4, NULL, 'Une baguette, s’il vous plaît.', '请给我一根法棍。', NULL),
  ('inp_a1_003', 5, NULL, 'Ça fait trois euros.', '一共三欧元。', NULL),
  ('inp_a1_003', 6, NULL, 'Merci beaucoup !', '非常感谢！', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_004', 1, NULL, 'Voici ma mère.', '这是我妈妈。', NULL),
  ('inp_a1_004', 2, NULL, 'Elle est institutrice.', '她是小学老师。', NULL),
  ('inp_a1_004', 3, NULL, 'Voici mon père.', '这是我爸爸。', NULL),
  ('inp_a1_004', 4, NULL, 'Il est médecin.', '他是医生。', NULL),
  ('inp_a1_004', 5, NULL, 'J’ai une sœur.', '我有一个姐姐。', NULL),
  ('inp_a1_004', 6, NULL, 'Nous habitons à Paris.', '我们住在巴黎。', NULL),
  ('inp_a1_005', 1, NULL, 'J’aime le bleu.', '我喜欢蓝色。', NULL),
  ('inp_a1_005', 2, NULL, 'Le ciel est bleu.', '天空是蓝色的。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_005', 3, NULL, 'Ma chemise est blanche.', '我的衬衫是白色的。', NULL),
  ('inp_a1_005', 4, NULL, 'J’ai une voiture rouge.', '我有一辆红色的车。', NULL),
  ('inp_a1_005', 5, NULL, 'Tu aimes le noir ?', '你喜欢黑色吗？', NULL),
  ('inp_a1_005', 6, NULL, 'Oui, j’aime beaucoup le noir.', '是的，我很喜欢黑色。', NULL),
  ('inp_a1_006', 1, NULL, 'Je mange du pain le matin.', '我早上吃面包。', NULL),
  ('inp_a1_006', 2, NULL, 'Je bois du café.', '我喝咖啡。', NULL),
  ('inp_a1_006', 3, NULL, 'Je vais au travail à pied.', '我步行去上班。', NULL),
  ('inp_a1_006', 4, NULL, 'Le soir, je lis un livre.', '晚上我读书。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_006', 5, NULL, 'Je regarde la télé.', '我看电视。', NULL),
  ('inp_a1_006', 6, NULL, 'Je dors à dix heures.', '我十点睡觉。', NULL),
  ('inp_a1_007', 1, NULL, 'Qui es-tu ?', '你是谁？', NULL),
  ('inp_a1_007', 2, NULL, 'Comment t’appelles-tu ?', '你叫什么名字？', NULL),
  ('inp_a1_007', 3, NULL, 'Où habites-tu ?', '你住在哪里？', NULL),
  ('inp_a1_007', 4, NULL, 'Quel âge as-tu ?', '你多大？', NULL),
  ('inp_a1_007', 5, NULL, 'Qu’est-ce que tu fais ?', '你是做什么的？', NULL),
  ('inp_a1_007', 6, NULL, 'Pourquoi ?', '为什么？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_008', 1, NULL, 'Je ne suis pas malade.', '我没有生病。', NULL),
  ('inp_a1_008', 2, NULL, 'Je n’ai pas faim.', '我不饿。', NULL),
  ('inp_a1_008', 3, NULL, 'Je ne bois pas d’alcool.', '我不喝酒。', NULL),
  ('inp_a1_008', 4, NULL, 'Je ne travaille pas le dimanche.', '我周日不工作。', NULL),
  ('inp_a1_008', 5, NULL, 'Ce n’est pas vrai.', '这不是真的。', NULL),
  ('inp_a1_008', 6, NULL, 'Désolé !', '对不起！', NULL),
  ('inp_a1_009', 1, 'A', 'Bonjour, un café, s’il vous plaît.', '你好，请给我一杯咖啡。', NULL),
  ('inp_a1_009', 2, 'B', 'Un café, monsieur ?', '一杯咖啡，先生？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_009', 3, 'A', 'Oui, merci.', '是的，谢谢。', NULL),
  ('inp_a1_009', 4, 'B', 'Voilà. Ça fait deux euros.', '给您。两欧元。', NULL),
  ('inp_a1_009', 5, 'A', 'Voici deux euros.', '给您两欧元。', NULL),
  ('inp_a1_009', 6, 'B', 'Merci, bonne journée !', '谢谢，祝您愉快！', NULL),
  ('inp_a1_010', 1, 'A', 'Salut ! Je m’appelle Paul.', '嗨！我叫保罗。', NULL),
  ('inp_a1_010', 2, 'B', 'Bonjour Paul, moi c’est Sophie.', '你好保罗，我是索菲。', NULL),
  ('inp_a1_010', 3, 'A', 'Tu es française ?', '你是法国人吗？', NULL),
  ('inp_a1_010', 4, 'B', 'Non, je suis belge. Et toi ?', '不，我是比利时人。你呢？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('inp_a1_010', 5, 'A', 'Je suis chinois.', '我是中国人。', NULL),
  ('inp_a1_010', 6, 'B', 'Enchantée, Sophie !', '很高兴认识你，索菲！', NULL),
  ('gen_a1_001', 1, 'A', 'Bonjour !', '你好！', NULL),
  ('gen_a1_001', 2, 'B', 'Comment ça va ?', '你好吗？', NULL),
  ('gen_a1_001', 3, 'A', 'Je me lève à 7 heures.', '我七点钟起床。', NULL),
  ('gen_a1_003', 1, 'A', 'Bonjour, pouvez-vous me donner un pain ?', '你好，你能给我一块面包吗？', NULL),
  ('gen_a1_003', 2, 'B', 'Oui, bien sûr, madame. Vous avez le pain complet ou le pain de mie ?', '当然可以，女士。您要全麦面包还是白面包？', NULL),
  ('gen_a1_003', 3, 'A', 'Je prends le pain complet, s''il vous plaît.', '我想要全麦面包。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_005', 1, 'A', 'Je vais à la plage ce week-end.', '这个周末我要去海滩。', NULL),
  ('gen_a1_005', 2, 'B', 'Tu vas aussi ?', '你也要去吗？', NULL),
  ('gen_a1_005', 3, 'A', 'Oui, je vais au parc avec mes amis.', '是的，我要和朋友们去公园。', NULL),
  ('gen_a1_007', 1, 'A', 'Tu peux me prêter ton livre ?', '你能把你的书借给我吗？', NULL),
  ('gen_a1_007', 2, 'B', 'Oui, bien sûr. C''est là-bas.', '当然可以。在那边。', NULL),
  ('gen_a1_007', 3, 'A', 'Merci beaucoup.', '非常感谢。', NULL),
  ('gen_a1_008', 1, NULL, 'Bonjour, je voudrais prendre un rendez-vous pour une coupe de cheveux.', '你好，我想预约剪头发。', NULL),
  ('gen_a1_008', 2, NULL, 'Je suis disponible le mardi après-midi.', '我周二下午有空。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_008', 3, NULL, 'Merci.', '谢谢。', NULL),
  ('gen_a1_011', 1, 'A', 'Bonjour, pouvez-vous m''aider à acheter un billet de train?', '你好，你能帮我买张火车票吗？', NULL),
  ('gen_a1_011', 2, 'B', 'Oui, bien sûr. Vous avez besoin d''un billet aller simple ou retour?', '当然可以。您需要单程票还是往返票？', NULL),
  ('gen_a1_011', 3, 'A', 'Je veux un billet aller simple, s''il vous plaît.', '我想要一张单程票，谢谢。', NULL),
  ('gen_a1_013', 1, 'A', 'Bonjour, je voudrais un taxi.', '你好，我想要一辆出租车。', NULL),
  ('gen_a1_013', 2, 'B', 'Oui, bien sûr. Où voulez-vous aller ?', '好的，当然。您要去哪里？', NULL),
  ('gen_a1_013', 3, 'A', 'Je vais à l''aéroport.', '我要去机场。', NULL),
  ('gen_a1_013', 4, 'B', 'Merci.', '谢谢。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_015', 1, 'A', 'Bonjour, je vais au centre-ville. Pouvez-vous me dire comment je peux y aller en bus ?', '你好，我要去市中心。你能告诉我怎么坐公交去吗？', NULL),
  ('gen_a1_015', 2, 'B', 'Oui, c''est simple. Prenez le bus 3 et descendez à la station ''Centre-ville''.', '是的，很简单。坐3路公交，在市中心站下车。', NULL),
  ('gen_a1_015', 3, 'A', 'Merci, c''est très gentil.', '谢谢，太好了。', NULL),
  ('gen_a1_016', 1, NULL, 'Bonjour, pouvez-vous me dire quand est-ce que le prochain train pour Paris part ?', '你好，你能告诉我下一班去巴黎的火车什么时候出发吗？', NULL),
  ('gen_a1_016', 2, NULL, 'Je voudrais savoir l''heure du prochain bus pour la gare.', '我想知道下一班去火车站的公交车是什么时候。', NULL),
  ('gen_a1_016', 3, NULL, 'Merci.', '谢谢。', NULL),
  ('gen_a1_017', 1, 'A', 'Bonjour, est-ce que je peux essayer cette robe?', '你好，我可以试穿这件裙子吗？', NULL),
  ('gen_a1_017', 2, 'B', 'Oui, bien sûr. Allez-y, c''est dans la cabine.', '当然可以。请进，换衣间在那边。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_017', 3, 'A', 'C''est très joli. Je l''essaie.', '很好看。我试试。', NULL),
  ('gen_a1_019', 1, 'A', 'Bonjour, je cherche du poivre.', '你好，我想找些胡椒。', NULL),
  ('gen_a1_019', 2, 'B', 'Dis-moi, où est le poivre ?', '请问胡椒在哪里？', NULL),
  ('gen_a1_019', 3, 'B', 'Merci, voici le poivre.', '谢谢，这就是胡椒。', NULL),
  ('gen_a1_022', 1, NULL, 'Bonjour, je vais faire des achats en ligne aujourd''hui.', '你好，我今天要网上购物。', NULL),
  ('gen_a1_022', 2, NULL, 'Je vais chercher des vêtements pour la saison d''automne.', '我要找一些秋天的衣服。', NULL),
  ('gen_a1_022', 3, NULL, 'Je vais aussi commander des livres pour lire pendant les vacances.', '我还要订购一些书，假期的时候读。', NULL),
  ('gen_a1_002', 1, NULL, 'Je vais faire mes courses au supermarché.', '我要去超市购物。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_002', 2, NULL, 'Je prends une bannière pour me souvenir des produits que je dois acheter.', '我拿了一面旗帜来记住我需要买的产品。', NULL),
  ('gen_a1_002', 3, NULL, 'Je suis dans le rayon des fruits et légumes.', '我在水果和蔬菜区。', NULL),
  ('gen_a1_002', 4, NULL, 'Les tomates sont rouges et les pommes sont jaunes.', '西红柿是红色的，苹果是黄色的。', NULL),
  ('gen_a1_010', 1, NULL, 'Je vais au travail en métro tous les jours.', '我每天乘坐地铁去上班。', NULL),
  ('gen_a1_010', 2, NULL, 'Le métro est rapide et confortable.', '地铁又快又舒适。', NULL),
  ('gen_a1_010', 3, NULL, 'J''aime le métro parce qu''il est pratique et il y a toujours des gens.', '我喜欢地铁因为它很方便，而且总有人。', NULL),
  ('gen_a1_018', 1, NULL, 'Hier, j''ai acheté un pull. Mais aujourd''hui, je suis allé(e) au magasin pour le changer. Le pull était trop grand.', '昨天，我买了一件毛衣。但今天，我去商店换了一件。毛衣太大了。', NULL),
  ('gen_a1_018', 2, NULL, 'Le vendeur m''a demandé mon billet de caisse. Après l''avoir vérifié, il m''a dit que je pouvais le changer.', '售货员问我要收据。检查过后，他告诉我我可以换。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_018', 3, NULL, 'J''ai pris un autre pull de la bonne taille et je suis sorti(e) content(e).', '我拿了一件合适尺寸的毛衣，很高兴地走了出来。', NULL),
  ('gen_a1_024', 1, NULL, 'Je suis allé(e) au magasin hier.', '我昨天去了商店。', NULL),
  ('gen_a1_024', 2, NULL, 'J''ai acheté un livre et un stylo.', '我买了一本书和一支钢笔。', NULL),
  ('gen_a1_024', 3, NULL, 'Le total est de vingt euros.', '总共是二十欧元。', NULL),
  ('gen_a1_024', 4, NULL, 'La caissière m''a donné onze euros de change.', '收银员给了我十一个欧元找零。', NULL),
  ('gen_a1_025', 1, 'A', 'Bonjour, docteur.', '您好，医生。', NULL),
  ('gen_a1_025', 2, 'A', 'J''ai mal à la tête.', '我头痛。', NULL),
  ('gen_a1_025', 3, 'A', 'Je prends de la fièvre.', '我发烧了。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_025', 4, 'A', 'Merci, docteur.', '谢谢，医生。', NULL),
  ('gen_a1_004', 1, NULL, 'Bonjour voisin.', '你好邻居。', NULL),
  ('gen_a1_004', 2, NULL, 'Je viens vous dire bonjour.', '我来向你问好。', NULL),
  ('gen_a1_004', 3, NULL, 'J''espère que vous allez bien.', '我希望你一切都好。', NULL),
  ('gen_a1_004', 4, NULL, 'Bon appétit.', '祝你用餐愉快。', NULL),
  ('gen_a1_009', 1, 'A', 'Bonjour, madame !', '你好，女士！', NULL),
  ('gen_a1_009', 2, 'B', 'Où est la gare ?', '火车站在哪里？', NULL),
  ('gen_a1_009', 3, 'A', 'Je vais prendre le train.', '我要坐火车。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_009', 4, 'B', 'Merci !', '谢谢！', NULL),
  ('gen_a1_014', 1, NULL, 'Je veux louer une voiture pour visiter la ville.', '我想租车去参观这个城市。', NULL),
  ('gen_a1_014', 2, NULL, 'Je vais à l''agence de location.', '我去租车行。', NULL),
  ('gen_a1_014', 3, NULL, 'Je parle avec le responsable.', '我和负责人交谈。', NULL),
  ('gen_a1_014', 4, NULL, 'Il me donne les clés.', '他给了我钥匙。', NULL),
  ('gen_a1_014', 5, NULL, 'Je monte dans la voiture et je démarre.', '我上车并启动了引擎。', NULL),
  ('gen_a1_021', 1, 'A', 'Bonjour, madame !', '你好，女士！', NULL),
  ('gen_a1_021', 2, 'B', 'Cet article coûte combien ?', '这件商品多少钱？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_021', 3, 'A', 'Peut-on faire un rabais ?', '能打折吗？', NULL),
  ('gen_a1_023', 1, 'A', 'Bonjour, madame.', '你好，女士。', NULL),
  ('gen_a1_023', 2, 'B', 'Je voudrais payer par carte.', '我想用卡支付。', NULL),
  ('gen_a1_023', 3, 'A', 'D''accord, je vais vous chercher le terminal.', '好的，我去拿终端。', NULL),
  ('gen_a1_026', 1, NULL, 'Bonjour, madame.', '你好，女士。', NULL),
  ('gen_a1_026', 2, NULL, 'Je suis malade.', '我生病了。', NULL),
  ('gen_a1_026', 3, NULL, 'Je voudrais un médicament pour la toux.', '我想买治疗咳嗽的药。', NULL),
  ('gen_a1_026', 4, NULL, 'Merci.', '谢谢。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_027', 1, 'A', 'Je me sens mal.', '我感觉不舒服。', NULL),
  ('gen_a1_027', 2, 'B', 'Je ai une douleur dans le ventre.', '我肚子疼。', NULL),
  ('gen_a1_027', 3, 'A', 'Je suis fatigué.', '我感到很累。', NULL),
  ('gen_a1_028', 1, NULL, 'Bonjour, je vais prendre un rendez-vous pour une visite médicale.', '你好，我要预约一个体检。', NULL),
  ('gen_a1_028', 2, NULL, 'Je vais au cabinet du docteur Martin.', '我要去马丁医生的诊所。', NULL),
  ('gen_a1_028', 3, NULL, 'Il est à 10h ce matin.', '他今天上午十点有空。', NULL),
  ('gen_a1_028', 4, NULL, 'Je dois préparer mon carnet de santé.', '我需要准备我的健康手册。', NULL),
  ('gen_a1_029', 1, 'A', 'Bonjour !', '你好！', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_029', 2, 'A', 'Je vais au gym aujourd''hui.', '我今天要去健身房。', NULL),
  ('gen_a1_029', 3, 'B', 'Tu viens aussi ?', '你也来吗？', NULL),
  ('gen_a1_030', 1, NULL, 'Bonjour, docteur.', '你好，医生。', NULL),
  ('gen_a1_030', 2, NULL, 'Je viens pour une consultation dentaire.', '我来进行牙科检查。', NULL),
  ('gen_a1_030', 3, NULL, 'Comment ça va, votre bouche ?', '你的嘴巴怎么样？', NULL),
  ('gen_a1_030', 4, NULL, 'J''ai une douleur dans une de mes dents.', '我的一颗牙齿疼。', NULL),
  ('gen_a1_032', 1, NULL, 'Je mange beaucoup de fruits et de légumes.', '我吃很多水果和蔬菜。', NULL),
  ('gen_a1_032', 2, NULL, 'Je bois beaucoup d''eau.', '我喝很多水。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_032', 3, NULL, 'Je essaie de ne pas manger trop de sucre.', '我尽量不吃太多糖。', NULL),
  ('gen_a1_033', 1, 'A', 'Bonjour !', '你好！', NULL),
  ('gen_a1_033', 2, 'B', 'Je m''appelle Zhang San.', '我叫张三。', NULL),
  ('gen_a1_033', 3, 'A', 'Je suis étudiant.', '我是学生。', NULL),
  ('gen_a1_033', 4, 'B', 'Je vais commencer à travailler après mes études.', '我毕业后会开始工作。', NULL),
  ('gen_a1_034', 1, NULL, 'Bonjour, je m''appelle Liu.', '你好，我叫刘。', NULL),
  ('gen_a1_034', 2, NULL, 'Je suis venu pour un entretien d''embauche.', '我来参加面试。', NULL),
  ('gen_a1_034', 3, NULL, 'Je suis très excité de cette opportunité.', '我对这个机会非常兴奋。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_034', 4, NULL, 'J''espère que je pourrai bien travailler avec votre équipe.', '我希望能够和你们团队一起工作。', NULL),
  ('gen_a1_035', 1, 'A', 'Bonjour, madame.', '你好，女士。', NULL),
  ('gen_a1_035', 2, 'A', 'Je voudrais prendre une journée de congé.', '我想请一天假。', NULL),
  ('gen_a1_035', 3, 'B', 'Est-ce que c''est possible ?', '可以吗？', NULL),
  ('gen_a1_006', 1, NULL, 'Il fait beau aujourd''hui.', '今天天气很好。', NULL),
  ('gen_a1_006', 2, NULL, 'Je vais sortir.', '我要出去。', NULL),
  ('gen_a1_006', 3, NULL, 'Je suis content.', '我很开心。', NULL),
  ('gen_a1_012', 1, NULL, 'Je vais à l''aéroport demain.', '我明天要去机场。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a1_012', 2, NULL, 'Je dois me présenter à la counters d''enregistrement.', '我必须去登记柜台报到。', NULL),
  ('gen_a1_012', 3, NULL, 'Je vais vérifier mes bagages et obtenir mon billet d''avion.', '我要检查我的行李并获得我的机票。', NULL),
  ('gen_a1_020', 1, NULL, 'Je vais à la librairie pour acheter un livre.', '我去书店买一本书。', NULL),
  ('gen_a1_020', 2, NULL, 'Je regarde les livres en français.', '我看了一些法语书。', NULL),
  ('gen_a1_020', 3, NULL, 'J''achète un livre que je trouve joli.', '我买了一本我觉得很漂亮的书。', NULL),
  ('gen_a1_020', 4, NULL, 'Je paye avec ma carte bleue.', '我用我的蓝卡付钱。', NULL),
  ('gen_a1_020', 5, NULL, 'Merci, monsieur!', '谢谢，先生！', NULL),
  ('gen_a2_001', 1, 'A', 'Bonjour ! Il est déjà 7 heures.', '你好！已经7点了。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_001', 2, 'B', 'Non, je ne veux pas me lever. Il est encore trop tôt.', '不，我不想起床。还太早了。', NULL),
  ('gen_a2_001', 3, 'A', 'Mais tu dois aller à l''école aujourd''hui.', '但你今天必须去学校。', NULL),
  ('gen_a2_001', 4, 'B', 'D''accord, je me lève tout de suite.', '好的，我立刻起床。', NULL),
  ('gen_a2_002', 1, NULL, 'Je vais au supermarché.', '我去超市。', NULL),
  ('gen_a2_002', 2, NULL, 'Je vois beaucoup de produits.', '我看到很多产品。', NULL),
  ('gen_a2_002', 3, NULL, 'Je prends du pain, du lait et des fruits.', '我买了面包、牛奶和水果。', NULL),
  ('gen_a2_002', 4, NULL, 'Je paye avec ma carte bleue.', '我用我的银行卡支付。', NULL),
  ('gen_a2_002', 5, NULL, 'C''est facile.', '很简单。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_003', 1, 'A', 'Bonjour ! Je voudrais une baguette, s''il vous plaît.', '你好！我想要一根法棍，谢谢。', NULL),
  ('gen_a2_003', 2, 'B', 'Bien sûr ! Vous la voulez chaude ?', '当然！您要热的吗？', NULL),
  ('gen_a2_003', 3, 'A', 'Oui, chaude, s''il vous plaît. Et un pain complet aussi.', '是的，要热的。再来一个全麦面包。', NULL),
  ('gen_a2_003', 4, 'B', 'D''accord. Ça fait trois euros cinquante.', '好的。一共三欧元五十。', NULL),
  ('gen_a2_003', 5, 'A', 'Merci, bonne journée !', '谢谢，祝您愉快！', NULL),
  ('gen_a2_006', 1, NULL, 'Il fait beau aujourd''hui. Le ciel est bleu et le soleil brille.', '今天天气很好。天空是蓝色的，太阳在发光。', NULL),
  ('gen_a2_006', 2, NULL, 'Mais il fait un peu frais. Je me sens un peu froid.', '但是有点凉。我有点冷。', NULL),
  ('gen_a2_006', 3, NULL, 'Je vais mettre un manteau.', '我要穿上一件大衣。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_006', 4, NULL, 'C''est une belle journée pour se promener.', '这是个适合散步的好天气。', NULL),
  ('gen_a2_008', 1, NULL, 'Bonjour, madame. Je voudrais prendre un rendez-vous pour une coupe de cheveux.', '你好，女士。我想预约理发。', NULL),
  ('gen_a2_008', 2, NULL, 'Oui, bien sûr. Quand voulez-vous venir ?', '当然可以。您什么时候来？', NULL),
  ('gen_a2_008', 3, NULL, 'Je pensais à demain après-midi. Est-ce possible ?', '我想明天下午来。可以吗？', NULL),
  ('gen_a2_008', 4, NULL, 'Oui, c''est possible. Vous pouvez venir à 15 h.', '可以。您可以在下午三点来。', NULL),
  ('gen_a2_008', 5, NULL, 'Parfait. Merci beaucoup.', '太好了。非常感谢！', NULL),
  ('gen_a2_010', 1, NULL, 'Je vais au travail en métro tous les jours.', '我每天乘坐地铁去上班。', NULL),
  ('gen_a2_010', 2, NULL, 'Le métro est rapide et pratique.', '地铁又快又方便。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_010', 3, NULL, 'Je prends le métro pour aller au travail.', '我乘坐地铁去上班。', NULL),
  ('gen_a2_010', 4, NULL, 'Il y a beaucoup de gens dans le métro le matin.', '早上地铁里人很多。', NULL),
  ('gen_a2_010', 5, NULL, 'Je suis toujours en retard le matin.', '我早上总是迟到。', NULL),
  ('gen_a2_011', 1, 'A', 'Bonjour, madame. J''aimerais acheter un billet de train pour Paris, s''il vous plaît.', '你好，女士。我想买一张去巴黎的火车票，谢谢。', NULL),
  ('gen_a2_011', 2, 'B', 'D''accord, je vais vérifier les disponibilités. Vous partez demain ?', '好的，我去查一下车票情况。您明天出发吗？', NULL),
  ('gen_a2_011', 3, 'A', 'Oui, demain matin. Et je veux un billet aller-retour.', '是的，明天早上。我要一张往返票。', NULL),
  ('gen_a2_011', 4, 'B', 'Parfait. Le prix est de soixante-dix euros.', '太好了。票价是七十欧元。', NULL),
  ('gen_a2_011', 5, 'A', 'Merci. Puis-je payer par carte bancaire ?', '谢谢。我能用银行卡支付吗？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_012', 1, NULL, 'Bonjour, madame. Je voudrais un billet d''avion pour Paris, s''il vous plaît.', '你好，女士。我想要一张去巴黎的机票，谢谢。', NULL),
  ('gen_a2_012', 2, NULL, 'D''accord, madame. Pour quel jour ?', '好的，女士。哪天呢？', NULL),
  ('gen_a2_012', 3, NULL, 'Demain, le 15 août.', '明天，8月15日。', NULL),
  ('gen_a2_012', 4, NULL, 'Parfait. Et votre nom, madame ?', '太好了。您叫什么名字，女士？', NULL),
  ('gen_a2_012', 5, NULL, 'Marie Dupont.', '玛丽·杜邦。', NULL),
  ('gen_a2_012', 6, NULL, 'D''accord, madame Marie Dupont. Voici votre billet et votre carte d''embarquement. Bon voyage !', '好的，玛丽·杜邦女士。这是您的机票和登机牌。祝您旅途愉快！', NULL),
  ('gen_a2_013', 1, 'A', 'Bonjour, je voudrais une course, s''il vous plaît.', '你好，我想要打车，谢谢。', NULL),
  ('gen_a2_013', 2, 'B', 'D''accord, où allez-vous ?', '好的，您去哪里？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_013', 3, 'A', 'Je vais à l''aéroport. Pouvez-vous me conduire là-bas ?', '我去机场。你能带我去那里吗？', NULL),
  ('gen_a2_013', 4, 'B', 'Bien sûr, je peux vous y conduire. Combien coûte la course ?', '当然，我可以带你去。车费是多少？', NULL),
  ('gen_a2_013', 5, 'A', 'C''est vingt euros, s''il vous plaît.', '是二十欧元，谢谢。', NULL),
  ('gen_a2_013', 6, 'B', 'Merci, bonne route !', '谢谢，祝您旅途愉快！', NULL),
  ('gen_b1_001', 1, 'A', 'Bonjour, c''est bien de te voir ce matin.', '你好，今天早上看到你真好。', NULL),
  ('gen_b1_001', 2, 'B', 'Oui, je me réveille tout juste.', '是的，我刚醒来。', NULL),
  ('gen_b1_001', 3, 'A', 'Tu as fait un bon sommeil ?', '你睡得好吗？', NULL),
  ('gen_b1_001', 4, 'B', 'Oui, j''ai bien dormi.', '是的，我睡得很香。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_001', 5, 'A', 'Et toi, comment tu te sens aujourd''hui ?', '那你呢，今天感觉怎么样？', NULL),
  ('gen_b1_003', 1, 'A', 'Bonjour, je viens acheter du pain.', '您好，我来买面包。', NULL),
  ('gen_b1_003', 2, 'B', 'Bonjour. Que puis-je faire pour vous ?', '您好。我能为您做什么？', NULL),
  ('gen_b1_003', 3, 'A', 'Je voudrais une baguette et du pain complet.', '我想要一根法棍和全麦面包。', NULL),
  ('gen_b1_003', 4, 'B', 'Bien sûr. Je vais chercher la baguette et le pain complet.', '当然。我去找法棍和全麦面包。', NULL),
  ('gen_b1_003', 5, 'A', 'Merci. Je vais la chercher pour vous.', '谢谢。我去给您拿。', NULL),
  ('gen_b1_004', 1, NULL, 'Bonjour, voilà un moment que je ne vous ai pas vu.', '你好，有一段时间没见到你了。', NULL),
  ('gen_b1_004', 2, NULL, 'Oui, je suis allé en vacances à la campagne.', '是的，我去乡村度假了。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_004', 3, NULL, 'C''est bien, n''est-ce pas ?', '不错吧，不是吗？', NULL),
  ('gen_b1_004', 4, NULL, 'Ah, vous avez des fleurs dans votre jardin.', '啊，你花园里有花。', NULL),
  ('gen_b1_004', 5, NULL, 'Oui, c''est pour décorer ma maison.', '是的，为了装饰我的房子。', NULL),
  ('gen_b1_005', 1, 'A', 'Bonjour, je cherche un plan pour ce week-end.', '您好，我想找找这个周末的计划。', NULL),
  ('gen_b1_005', 2, 'B', 'Oui, je peux t''aider. Que veux-tu faire ?', '是的，我可以帮你。你想做什么？', NULL),
  ('gen_b1_005', 3, 'A', 'Je voudrais visiter un musée.', '我想去参观博物馆。', NULL),
  ('gen_b1_005', 4, 'B', 'Bien sûr, il y a un musée d''art moderne à Paris.', '当然，巴黎有一个现代艺术博物馆。', NULL),
  ('gen_b1_005', 5, 'A', 'Quand serais-tu libre ?', '你什么时候有空？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_005', 6, 'B', 'Je suis libre ce samedi après-midi.', '我周六下午有空。', NULL),
  ('gen_b1_005', 7, 'B', 'Parfait, on va y aller ensemble.', '太好了，我们一起去吧。', NULL),
  ('gen_b1_006', 1, NULL, 'Aujourd''hui, le ciel est bleu et le soleil brille.', '今天，天空是蓝色的，阳光明媚。', NULL),
  ('gen_b1_006', 2, NULL, 'Il fait un peu frais au début, mais il va bientôt faire chaud.', '起初有点凉爽，但很快就会变热。', NULL),
  ('gen_b1_006', 3, NULL, 'Les oiseaux chantent dans les arbres et les fleurs commencent à fleurir.', '鸟儿在树上唱歌，花儿开始绽放。', NULL),
  ('gen_b1_006', 4, NULL, 'C''est une belle journée pour se promener.', '这是个适合散步的好天气。', NULL),
  ('gen_b1_007', 1, 'A', 'Bonjour, je voulais emprunter ton livre.', '您好，我想借你的书。', NULL),
  ('gen_b1_007', 2, 'B', 'D''accord, mais il est un peu abîmé.', '好的，但是书有点破旧了。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_007', 3, 'A', 'Oh, désolé. Je vais le nettoyer.', '哦，对不起。我会把它擦干净的。', NULL),
  ('gen_b1_007', 4, 'B', 'Quand peux-tu me le rendre ?', '你什么时候能还给我？', NULL),
  ('gen_b1_007', 5, 'A', 'Dans une semaine, si ça va.', '一个星期后，如果可以的话。', NULL),
  ('gen_b1_007', 6, 'B', 'Merci, c''est génial.', '谢谢，太好了。', NULL),
  ('gen_b1_008', 1, NULL, 'Bonjour, je voudrais prendre un rendez-vous pour une coupe de cheveux.', '您好，我想预约剪头发。', NULL),
  ('gen_b1_008', 2, NULL, 'Oui, bien sûr, je peux vous aider.', '当然可以，我可以帮您。', NULL),
  ('gen_b1_008', 3, NULL, 'Quand voulez-vous venir ?', '您想什么时候来？', NULL),
  ('gen_b1_008', 4, NULL, 'Je pensais à demain après-midi.', '我想明天下午。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_008', 5, NULL, 'Parfait, je vous note pour 15h00.', '太好了，我记下您15点。', NULL),
  ('gen_b1_008', 6, NULL, 'Merci, c''est très gentil.', '谢谢，真是太好了。', NULL),
  ('gen_b1_008', 7, NULL, 'Je vous appelle pour confirmation demain matin.', '我明天早上会打电话确认。', NULL),
  ('gen_b1_008', 8, NULL, 'D''accord, je vous attends.', '好的，我等着您。', NULL),
  ('gen_b1_010', 1, NULL, 'Je vais au travail en métro chaque matin.', '我每天早上乘坐地铁去上班。', NULL),
  ('gen_b1_010', 2, NULL, 'J''arrive à la station et je m''attends à la ligne 1.', '我到了地铁站，等待1号线。', NULL),
  ('gen_b1_010', 3, NULL, 'Je montais dans le train, mais il y avait un retard.', '我上了地铁，但是列车晚点了。', NULL),
  ('gen_b1_010', 4, NULL, 'Je suis rentré chez moi, mais je suis allé à l''entreprise ce soir.', '我回家去了，但是今晚我还是去了公司。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_010', 5, NULL, 'Le métro est pratique et rapide.', '地铁既方便又快捷。', NULL),
  ('gen_b1_011', 1, 'A', 'Bonjour, je voudrais acheter un billet de train pour demain.', '您好，我想买明天去的车票。', NULL),
  ('gen_b1_011', 2, 'B', 'D''accord, je vais vérifier les disponibilités.', '好的，我去查一下是否有空位。', NULL),
  ('gen_b1_011', 3, 'A', 'Oui, il y a encore des places disponibles pour ce train.', '是的，这趟车还有空位。', NULL),
  ('gen_b1_011', 4, 'A', 'Quelle heure est-ce que vous préférez ?', '您想坐几点的那一班？', NULL),
  ('gen_b1_011', 5, 'A', 'Je préfère le train à 14h00.', '我比较喜欢14点的车。', NULL),
  ('gen_b1_011', 6, 'B', 'Très bien, je vais vous prendre un billet pour ce train à 14h00.', '好的，我会帮您订14点的车票。', NULL),
  ('gen_b1_012', 1, NULL, 'Bonjour, je suis ici pour enregistrer mon vol.', '您好，我是来办理登机的。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_012', 2, NULL, 'Oui, bien sûr. Vous devez d''abord remplir ce formulaire.', '是的，当然。您首先需要填写这个表格。', NULL),
  ('gen_b1_012', 3, NULL, 'Merci. Voici mon passeport et ma carte d''identité.', '谢谢。这是我的护照和身份证。', NULL),
  ('gen_b1_012', 4, NULL, 'D''accord, je vérifie. Votre vol est prévu pour demain à 10h.', '好的，我检查一下。您的航班定于明天10点。', NULL),
  ('gen_b1_012', 5, NULL, 'Parfait. Je vous recommande de prendre un repas léger avant de monter à bord.', '太好了。我建议您登机前吃点轻食。', NULL),
  ('gen_b2_003', 1, 'A', 'Bonjour, madame, pouvez-vous me donner des conseils sur les pains?', '你好，女士，你能给我一些建议关于面包吗？', NULL),
  ('gen_b2_003', 2, 'B', 'Oui, bien sûr. Nous avons plusieurs types de pains, comme le pain complet et le pain de campagne.', '当然可以。我们有很多种面包，比如全麦面包和乡村面包。', NULL),
  ('gen_b2_003', 3, 'A', 'Merci. Je voudrais essayer le pain complet. Quels sont les avantages du pain complet?', '谢谢。我想尝试全麦面包。全麦面包有什么好处呢？', NULL),
  ('gen_b2_003', 4, 'B', 'Le pain complet est riche en fibres et en nutriments. C''est bon pour la santé.', '全麦面包富含纤维和营养素。对健康有益。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_003', 5, 'A', 'Très bien. Je vais prendre une baguette de pain complet. Combien coûte-t-elle?', '很好。我要买一条全麦面包。这个多少钱？', NULL),
  ('gen_b2_003', 6, 'B', 'La baguette de pain complet coûte 5 euros.', '全麦面包条是5欧元。', NULL),
  ('gen_b2_003', 7, 'A', 'Merci. Je vais payer ici.', '谢谢。我在这儿付款。', NULL),
  ('gen_b2_003', 8, 'B', 'Vous êtes les bienvenus.', '欢迎光临。', NULL),
  ('gen_b2_006', 1, NULL, 'Hier, il faisait très beau.', '昨天天气非常好。', NULL),
  ('gen_b2_006', 2, NULL, 'Le soleil brillait et il n''y avait pas de nuages.', '阳光明媚，没有云朵。', NULL),
  ('gen_b2_006', 3, NULL, 'J''ai décidé de faire une promenade en ville.', '我决定去城里散步。', NULL),
  ('gen_b2_006', 4, NULL, 'Je suis allé au parc et j''ai vu beaucoup de gens en train de jouer.', '我去公园，看到很多人在玩。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_006', 5, NULL, 'Certains jouaient au football, d''autres au tennis.', '一些人踢足球，一些人在打网球。', NULL),
  ('gen_b2_006', 6, NULL, 'Il y avait aussi des paresseux qui prenaient le soleil sur les bancs.', '还有懒洋洋的人躺在长椅上晒太阳。', NULL),
  ('gen_b2_006', 7, NULL, 'J''ai passé une journée magnifique.', '我度过了一个美好的日子。', NULL),
  ('gen_b2_008', 1, NULL, 'Bonjour, madame. Je voudrais prendre un rendez-vous pour une coupe de cheveux.', '您好，女士。我想预约理发。', NULL),
  ('gen_b2_008', 2, NULL, 'J''ai entendu parler de votre salon et je trouve votre travail incroyable.', '我听说过你们的沙龙，觉得您的工作很棒。', NULL),
  ('gen_b2_008', 3, NULL, 'Pourriez-vous me dire les horaires de votre salon?', '能告诉我沙龙的营业时间吗？', NULL),
  ('gen_b2_008', 4, NULL, 'Je travaille le matin, donc je cherche un créneau qui correspond à mon emploi du temps.', '我早上工作，所以我想找一个和我工作时间相符的时间段。', NULL),
  ('gen_b2_008', 5, NULL, 'Merci beaucoup pour votre aide.', '非常感谢您的帮助。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_008', 6, NULL, 'Je vous appelle bientôt pour confirmé le rendez-vous.', '我马上给您打电话确认预约。', NULL),
  ('gen_b2_009', 1, 'A', 'Bonjour, excusez-moi, où se trouve la gare centrale ?', '你好，打扰一下，中央车站在哪里？', NULL),
  ('gen_b2_009', 2, 'B', 'Je suis nouveau dans cette ville et j''ai besoin d''aller à la gare pour prendre le train.', '我在这座城市是新手，需要去车站坐火车。', NULL),
  ('gen_b2_009', 3, 'A', 'Merci beaucoup, vous êtes très gentil.', '非常感谢，你很友好。', NULL),
  ('gen_b2_009', 4, 'B', 'Ah, la gare centrale est à deux pas de là, entre la place de la Mairie et la rue des Arts.', '啊，中央车站就在那里附近，在市政广场和艺术街之间。', NULL),
  ('gen_b2_009', 5, 'A', 'Oui, c''est exact, je viens de vous dire.', '是的，没错，我刚刚已经告诉你了。', NULL),
  ('gen_b2_009', 6, 'B', 'D''accord, je vais suivre votre indication.', '好的，我会按照你的指示走。', NULL),
  ('gen_b2_009', 7, 'A', 'Merci encore, je vous serais reconnaissant si vous pouviez me donner un conseil pour le restaurant près de la gare.', '再次感谢，如果你能给我一些建议，关于车站附近的餐厅，那就太感谢了。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_010', 1, NULL, 'Je décide de prendre le métro pour me rendre à mon travail.', '我决定乘坐地铁去上班。', NULL),
  ('gen_b2_010', 2, NULL, 'Je vérifie mon billet pour m''assurer que tout est en ordre.', '我检查了我的车票，确保一切正常。', NULL),
  ('gen_b2_010', 3, NULL, 'Je monte dans le métro et choisis ma direction.', '我上了地铁，并选择了我的目的地。', NULL),
  ('gen_b2_010', 4, NULL, 'Les voyageurs sont nombreux, mais je trouve une place assise.', '乘客很多，但我找到了一个座位。', NULL),
  ('gen_b2_010', 5, NULL, 'Je regarde mon téléphone pendant le voyage.', '我在旅途中看着我的手机。', NULL),
  ('gen_b2_010', 6, NULL, 'Enfin, je sors du métro à ma destination et continue à pied.', '最后，我到达目的地并继续步行离开地铁站。', NULL),
  ('gen_b2_011', 1, 'A', 'Bonjour, je voudrais acheter un billet de train pour Paris.', '你好，我想买一张去巴黎的火车票。', NULL),
  ('gen_b2_011', 2, 'B', 'Oui, bien sûr, je peux vous aider. Vous avez une date précise en tête ?', '当然可以，我可以帮你。你有一个确切的日期吗？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_011', 3, 'A', 'Oui, je veux partir le 15 juillet.', '是的，我想7月15日出发。', NULL),
  ('gen_b2_011', 4, 'B', 'Parfait, je vais vérifier les disponibilités pour ce jour-là.', '太好了，我会检查那天的可用性。', NULL),
  ('gen_b2_011', 5, 'B', 'Il y a des billets disponibles. Vous préférez le TGV ou le TER ?', '有票可用。你更喜欢TGV还是TER？', NULL),
  ('gen_b2_011', 6, 'A', 'Je pense que le TGV serait plus rapide.', '我觉得TGV会更快。', NULL),
  ('gen_b2_011', 7, 'B', 'Très bien, je vais réserver un billet pour le TGV du 15 juillet.', '很好，我会为你预订7月15日的TGV票。', NULL),
  ('gen_b2_011', 8, 'A', 'Merci, c''est tout pour aujourd''hui.', '谢谢，今天就到这里。', NULL),
  ('gen_b2_012', 1, NULL, 'Je suis à l''aéroport pour prendre mon vol pour Paris.', '我在机场准备登机去巴黎。', NULL),
  ('gen_b2_012', 2, NULL, 'Je me suis rendu au guichet d''enregistrement et j''ai pris mon billet d''avion.', '我到了值机柜台，取了机票。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_012', 3, NULL, 'Ensuite, je suis allé à la sécurité pour passer le contrôle de bagages.', '然后我去安检处过行李检查。', NULL),
  ('gen_b2_012', 4, NULL, 'Puis, je suis monté dans l''avion sans difficulté.', '之后，我顺利地上了飞机。', NULL),
  ('gen_b2_012', 5, NULL, 'Maintenant, je suis assis dans mon siège et je prépare mon vol.', '现在，我坐在我的座位上，准备起飞。', NULL),
  ('gen_b2_012', 6, NULL, 'Je suis impatient de voir Paris.', '我迫不及待地想看看巴黎。', NULL),
  ('gen_a2_005', 1, 'A', 'Bonjour, tu as des plans pour ce week-end ?', '你好，你周末有什么计划吗？', NULL),
  ('gen_a2_005', 2, 'B', 'Oui, je vais à la plage avec mes amis.', '是的，我和朋友们要去海滩。', NULL),
  ('gen_a2_005', 3, 'A', 'Très bien ! Et demain, que feras-tu ?', '很好！明天你打算做什么？', NULL),
  ('gen_a2_005', 4, 'B', 'Je vais au cinéma pour voir un film d''action.', '我打算去看一部动作片。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_009', 1, 'A', 'Bonjour, madame. Où se trouve la gare ?', '你好，女士。火车站在哪里？', NULL),
  ('gen_a2_009', 2, 'B', 'Je ne sais pas, désolée.', '我不知道，很抱歉。', NULL),
  ('gen_a2_009', 3, 'A', 'Peut-être dans la rue principale ?', '可能在主街上？', NULL),
  ('gen_a2_009', 4, 'B', 'Oui, c''est dans la rue principale. Allez tout droit.', '是的，在主街上。一直往前走。', NULL),
  ('gen_a2_009', 5, 'A', 'Merci, bonne route !', '谢谢，祝您旅途愉快！', NULL),
  ('gen_b1_002', 1, NULL, 'Je suis allé à la supermarché aujourd''hui.', '我今天去了超市。', NULL),
  ('gen_b1_002', 2, NULL, 'Je cherchais des produits alimentaires.', '我在找食品。', NULL),
  ('gen_b1_002', 3, NULL, 'J''ai pris du pain, du lait, des œufs et des légumes.', '我买了面包、牛奶、鸡蛋和蔬菜。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_002', 4, NULL, 'Ensuite, j''ai acheté des produits d''hygiène personnelle.', '然后我买了个人卫生用品。', NULL),
  ('gen_b1_002', 5, NULL, 'J''ai payé avec ma carte bancaire.', '我用银行卡付款。', NULL),
  ('gen_b1_002', 6, NULL, 'C''était rapide et sans problème.', '这很快速，也没有问题。', NULL),
  ('gen_b1_009', 1, 'A', 'Bonjour, je cherche la gare. Pouvez-vous me dire comment y aller ?', '您好，我在找火车站。您能告诉我怎么去吗？', NULL),
  ('gen_b1_009', 2, 'B', 'Oui, bien sûr. Prenez le bus 12 et descendez à la station de métro.', '是的，当然。坐12路公交车，然后在地铁站下车。', NULL),
  ('gen_b1_009', 3, 'A', 'Merci. Et où est la station de métro ?', '谢谢。地铁站在哪里？', NULL),
  ('gen_b1_009', 4, 'B', 'Elle est juste à côté de l''école.', '就在学校旁边。', NULL),
  ('gen_b1_009', 5, 'A', 'Merci encore.', '再次谢谢。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_013', 1, 'A', 'Bonjour, j''aimerais un taxi pour l''aéroport.', '您好，我想打车去机场。', NULL),
  ('gen_b1_013', 2, 'B', 'D''accord, je viens vous chercher dans cinq minutes.', '好的，我五分钟后过去接您。', NULL),
  ('gen_b1_013', 3, 'A', 'Merci. Je vais préparer mes bagages.', '谢谢。我去准备行李。', NULL),
  ('gen_b1_013', 4, 'A', 'Quand est-ce que vous prévoyez d''arriver à l''aéroport ?', '您预计什么时候到机场？', NULL),
  ('gen_b1_013', 5, 'B', 'Je prévois d''arriver dans une heure environ.', '我预计一个小时左右到。', NULL),
  ('gen_b1_015', 1, 'A', 'Bonjour, je voudrais savoir comment je peux changer de ligne.', '您好，我想知道我怎样换乘线路。', NULL),
  ('gen_b1_015', 2, 'B', 'Oui, bien sûr. Vous devez descendre à la station suivante.', '是的，当然。您需要在下一站下车。', NULL),
  ('gen_b1_015', 3, 'A', 'Quand est-ce que le prochain bus arrive ?', '下一班车什么时候到？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b1_015', 4, 'B', 'Il arrive dans environ cinq minutes.', '大约五分钟后到。', NULL),
  ('gen_b1_015', 5, 'A', 'Merci pour l''information.', '谢谢您提供的信息。', NULL),
  ('gen_b2_001', 1, 'A', 'Bonjour, comment ça va ?', '你好，今天怎么样？', NULL),
  ('gen_b2_001', 2, 'B', 'Je suis très fatigue, j''ai beaucoup dormi hier soir.', '我有点累，昨晚睡得很多。', NULL),
  ('gen_b2_001', 3, 'A', 'Oh, tu as dû avoir un sommeil léger.', '哦，你昨晚一定睡得很轻。', NULL),
  ('gen_b2_001', 4, 'B', 'Non, au contraire, j''ai bien dormi.', '不是的，恰恰相反，我睡得很好。', NULL),
  ('gen_b2_001', 5, 'A', 'Tu devrais peut-être faire plus de sport.', '你可能需要多运动一下。', NULL),
  ('gen_b2_001', 6, 'B', 'C''est une bonne idee, je vais commencer demain.', '这是个好主意，我明天就开始。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_004', 1, NULL, 'Bonjour, madame Tanguy, comment ça va ?', '你好，唐吉女士，你好吗？', NULL),
  ('gen_b2_004', 2, NULL, 'Je suis très bien, merci, et vous ?', '我很好，谢谢，你呢？', NULL),
  ('gen_b2_004', 3, NULL, 'Oh, ça va bien aussi, merci. Vous avez passé un bon week-end ?', '哦，我也很好，谢谢。你周末过得怎么样？', NULL),
  ('gen_b2_004', 4, NULL, 'Oui, c''est vrai, j''ai passé un excellent week-end.', '是的，确实，我周末过得很愉快。', NULL),
  ('gen_b2_004', 5, NULL, 'J''ai visité un musée avec mes enfants.', '我和孩子们去参观了博物馆。', NULL),
  ('gen_b2_004', 6, NULL, 'C''est toujours agréable de passer du temps en famille.', '和家人共度时光总是很愉快。', NULL),
  ('gen_b2_004', 7, NULL, 'Et vous, avez-vous des projets pour ce week-end ?', '那你呢，这个周末有什么计划？', NULL),
  ('gen_b2_007', 1, 'A', 'Tu peux me prêter ton livre de français, s''il te plaît ?', '你能把你的法语书借给我吗？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_007', 2, 'B', 'Non, je l''ai prêté à mon ami hier.', '不，我昨天借给朋友了。', NULL),
  ('gen_b2_007', 3, 'A', 'D''accord, je vais chercher un autre livre.', '好的，我去找另一本书。', NULL),
  ('gen_b2_007', 4, 'B', 'Tu as besoin de ce livre pour quel sujet ?', '你需要这本书做什么？', NULL),
  ('gen_b2_007', 5, 'A', 'Pour le cours de français.', '为了法语课。', NULL),
  ('gen_b2_007', 6, 'B', 'Oh, je comprends. Je vais te l''emprunter aussi demain.', '哦，我明白了。我明天也借你的。', NULL),
  ('gen_b2_007', 7, 'A', 'D''accord, je suis content que ça soit résolu.', '好的，我很高兴问题解决了。', NULL),
  ('gen_b2_015', 1, 'A', 'Bonjour, pouvez-vous me dire où est la station de métro la plus proche ?', '你好，你能告诉我最近的地铁站在哪里吗？', NULL),
  ('gen_b2_015', 2, 'B', 'Oui, c''est à deux stations de bus.', '是的，有两个公交站。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_015', 3, 'A', 'Merci, et où puis-je trouver la ligne 4 ?', '谢谢，我在哪里能找到4号线？', NULL),
  ('gen_b2_015', 4, 'B', 'Elle passe devant la bibliothèque.', '它经过图书馆。', NULL),
  ('gen_b2_015', 5, 'A', 'Parfait, et que dois-je faire une fois à la station de métro ?', '太好了，一旦到了地铁站我该做什么？', NULL),
  ('gen_b2_015', 6, 'B', 'Vous devez prendre la ligne 4 en direction de la gare.', '您需要乘坐开往火车站的4号线。', NULL),
  ('gen_b2_015', 7, 'A', 'Merci encore, c''est très utile.', '再次感谢，非常有用。', NULL),
  ('gen_a2_007', 1, 'A', 'Bonjour, je pourrais emprunter ton livre, s''il te plaît ?', '你好，我能不能借你的书，拜托？', NULL),
  ('gen_a2_007', 2, 'B', 'Bien sûr, tu peux le prendre.', '当然可以，你拿去吧。', NULL),
  ('gen_a2_007', 3, 'A', 'Merci. D''où vient ce livre ?', '谢谢。这本书是从哪里来的？', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_007', 4, 'B', 'C''est un cadeau de ma grand-mère.', '是我奶奶送的礼物。', NULL),
  ('gen_a2_007', 5, 'A', 'Oh, c''est sympa. Merci encore !', '哦，真不错。再次谢谢！', NULL),
  ('gen_b2_002', 1, NULL, 'Aujourd''hui, je vais faire mes courses au supermarché.', '今天，我要去超市购物。', NULL),
  ('gen_b2_002', 2, NULL, 'Je suis déjà à la caisse.', '我已经站在收银台前。', NULL),
  ('gen_b2_002', 3, NULL, 'Le caissier me demande mon numéro de carte.', '收银员问我卡号。', NULL),
  ('gen_b2_002', 4, NULL, 'Je le donne et il commence à scanner mes produits.', '我给了他，然后他开始扫描我的商品。', NULL),
  ('gen_b2_002', 5, NULL, 'Il y a du pain, du lait, des fruits et des légumes.', '有面包、牛奶、水果和蔬菜。', NULL),
  ('gen_b2_002', 6, NULL, 'Je paye avec ma carte bancaire.', '我用银行卡支付。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_b2_002', 7, NULL, 'Ensuite, je vais chercher mon sac à dos et je quitte le supermarché.', '然后我去拿我的背包，然后离开超市。', NULL),
  ('gen_a2_004', 1, NULL, 'Bonjour, madame. Comment ça va ?', '你好，女士。你好吗？', NULL),
  ('gen_a2_004', 2, NULL, 'Très bien, merci. Et vous ?', '很好，谢谢。您呢？', NULL),
  ('gen_a2_004', 3, NULL, 'Pas mal, merci. Je vais bientôt retourner à la maison.', '还不错，谢谢。我马上就要回家了。', NULL),
  ('gen_a2_004', 4, NULL, 'Ah, c''est bien. Bonne soirée, madame.', '啊，那很好。祝您晚上好，女士。', NULL),
  ('gen_a2_015', 1, 'A', 'Bonjour, madame. Où est le bus pour Paris ?', '你好，女士。去巴黎的公交车在哪里？', NULL),
  ('gen_a2_015', 2, 'B', 'Je suis désolée, je ne connais pas. Essayez de demander à quelqu''un.', '抱歉，我不知道。你可以试着问一下别人。', NULL),
  ('gen_a2_015', 3, 'A', 'Merci. Je vais voir si quelqu''un peut m''aider.', '谢谢。我去看看是否有人能帮到我。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

INSERT INTO public.input_lines (text_id, seq, speaker, fr, cn, audio_url)
VALUES
  ('gen_a2_015', 4, 'B', 'Merci encore. Je vous remercie de votre aide.', '再次感谢。非常感谢你的帮助。', NULL),
  ('gen_b2_013', 1, 'A', 'Bonjour, je voudrais un taxi pour l''aéroport.', '你好，我想打车去机场。', NULL),
  ('gen_b2_013', 2, 'B', 'D''accord, je vous envoie un taxi tout de suite.', '好的，我马上派一辆车过去。', NULL),
  ('gen_b2_013', 3, 'A', 'Merci. Combien coûte le trajet ?', '谢谢。车费多少钱？', NULL),
  ('gen_b2_013', 4, 'B', 'Il coûte environ 30 euros.', '大概30欧元。', NULL),
  ('gen_b2_013', 5, 'A', 'Merci. Je vais payer par carte.', '谢谢。我用卡支付。', NULL),
  ('gen_b2_013', 6, 'B', 'D''accord, je vous prépare le reçu.', '好的，我给你准备收据。', NULL),
  ('gen_b2_013', 7, 'A', 'Merci encore.', '再次谢谢。', NULL)
ON CONFLICT (text_id, seq) DO NOTHING;

-- ============================================================ §3 input_words
INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a2_001', 1, 'une baguette', '一根法棍', 'n.f.', 'A2', 'Je voudrais une baguette, s''il vous plaît.', 'yn ba.ɡɛt', NULL),
  ('inp_a2_001', 1, 's''il vous plaît', '请，拜托', 'loc.', 'A1', 'Je voudrais une baguette, s''il vous plaît.', 'sil vu plɛ', NULL),
  ('inp_a2_001', 2, 'chaude', '热的', 'adj.', 'A2', 'Vous la voulez chaude ?', 'ʃod', NULL),
  ('inp_a2_001', 3, 'un croissant', '一个牛角包', 'n.m.', 'A2', 'Et un croissant aussi.', 'œ̃ kʁwa.sɑ̃', NULL),
  ('inp_a2_001', 4, 'euros', '欧元', 'n.m.', 'A2', 'Ça fait quatre euros cinquante.', 'ø.ʁo', NULL),
  ('inp_a2_001', 5, 'la carte', '银行卡，卡', 'n.f.', 'A2', 'Vous acceptez la carte ?', 'la kaʁt', NULL),
  ('inp_a2_001', 6, 'bonne journée', '祝你有美好的一天', 'loc.', 'A2', 'Merci et bonne journée !', 'bɔn ʒuʁ.ne', NULL),
  ('inp_a2_002', 1, 'la gare', '火车站', 'n.f.', 'A2', 'Où est la gare, s''il vous plaît ?', 'la ɡaʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a2_002', 2, 'tout droit', '一直往前', 'loc.', 'A2', 'C''est tout droit, puis à gauche.', 'tu dʁwa', NULL),
  ('inp_a2_002', 2, 'à gauche', '向左', 'loc.', 'A1', 'C''est tout droit, puis à gauche.', 'a ɡoʃ', NULL),
  ('inp_a2_002', 3, 'loin', '远', 'adv.', 'A2', 'C''est loin d''ici ?', 'lwɛ̃', NULL),
  ('inp_a2_002', 4, 'à pied', '步行', 'loc.', 'A2', 'À peu près cinq minutes à pied.', 'a pje', NULL),
  ('inp_a2_002', 6, 'Bon chemin', '一路顺风', 'loc.', 'A2', 'De rien. Bon chemin !', 'bɔ̃ ʃə.mɛ̃', NULL),
  ('inp_a2_003', 1, 'une table', '一张桌子', 'n.f.', 'A1', 'Une table pour deux, s''il vous plaît.', 'yn tabl', NULL),
  ('inp_a2_003', 2, 'Suivez-moi', '跟我来', 'v.', 'A2', 'Suivez-moi, s''il vous plaît.', 'sɥi.ve mwa', NULL),
  ('inp_a2_003', 3, 'un steak frites', '一份牛排薯条', 'n.m.', 'A2', 'Je vais prendre un steak frites et une salade.', 'œ̃ stɛk fʁit', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a2_003', 3, 'une salade', '一份沙拉', 'n.f.', 'A1', 'Et une salade.', 'yn sa.lad', NULL),
  ('inp_a2_003', 4, 'boisson', '饮料', 'n.f.', 'A2', 'Et comme boisson ?', 'bwa.sɔ̃', NULL),
  ('inp_a2_003', 5, 'verre', '杯子', 'n.m.', 'A2', 'Un verre d''eau, s''il vous plaît.', 'vɛʁ', NULL),
  ('inp_a2_003', 6, 'tout de suite', '马上', 'loc.', 'A2', 'Je vous apporte ça tout de suite.', 'tu də sɥit', NULL),
  ('inp_a2_004', 1, 'm''appelle', '名叫（se appeler 的自反形式）', 'v.', 'A1', 'Je m''appelle Marie.', 'ma.pɛl', NULL),
  ('inp_a2_004', 1, 'ans', '岁，年', 'n.m.', 'A1', 'J''ai vingt-cinq ans.', 'ɑ̃', NULL),
  ('inp_a2_004', 2, 'j''habite', '我居住', 'v.', 'A2', 'J''habite à Paris maintenant.', 'ʒa.bit', NULL),
  ('inp_a2_004', 2, 'maintenant', '现在', 'adv.', 'A1', 'J''habite à Paris maintenant.', 'mɛ̃t.nɑ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a2_004', 3, 'travaille', '工作', 'v.', 'A1', 'Je travaille dans un petit bureau.', 'tʁa.vaj', NULL),
  ('inp_a2_004', 4, 'cuisiner', '做饭，烹饪', 'v.', 'A2', 'J''aime lire, cuisiner et faire du sport.', 'kɥi.zi.ne', NULL),
  ('inp_a2_004', 4, 'faire du sport', '做运动', 'loc.', 'A2', 'J''aime faire du sport.', 'fɛʁ dy spɔʁ', NULL),
  ('inp_a2_005', 1, 'il fait beau', '天气好', 'loc.', 'A1', 'Aujourd''hui, il fait beau à Paris.', 'il fɛ bo', NULL),
  ('inp_a2_005', 2, 'le ciel', '天空', 'n.m.', 'A2', 'Le ciel est bleu.', 'lə sjɛl', NULL),
  ('inp_a2_005', 2, 'du soleil', '阳光', 'n.m.', 'A1', 'Il y a du soleil.', 'dy sɔ.lɛj', NULL),
  ('inp_a2_005', 3, 'froid', '冷的', 'adj.', 'A1', 'Il fait un peu froid ce matin.', 'fʁwa', NULL),
  ('inp_a2_005', 4, 'une écharpe', '围巾', 'n.f.', 'A2', 'Je porte un manteau et une écharpe.', 'yn e.ʃaʁp', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a2_005', 5, 'pleuvoir', '下雨', 'v.', 'A2', 'Demain, il va pleuvoir.', 'plø.vwaʁ', NULL),
  ('inp_a2_005', 6, 'parapluie', '雨伞', 'n.m.', 'A2', 'Je vais prendre mon parapluie.', 'pa.ʁa.plɥi', NULL),
  ('inp_a2_006', 1, 'cherche', '寻找', 'v.', 'A2', 'Je cherche un cadeau pour mon ami.', 'ʃɛʁʃ', NULL),
  ('inp_a2_006', 1, 'un cadeau', '一份礼物', 'n.m.', 'A2', 'Je cherche un cadeau.', 'œ̃ ka.do', NULL),
  ('inp_a2_006', 2, 'livres', '书', 'n.m.', 'A2', 'On a de jolis livres.', 'livʁ', NULL),
  ('inp_a2_006', 3, 'petit', '小的', 'adj.', 'A1', 'Quelque chose de petit et pas cher.', 'pə.ti', NULL),
  ('inp_a2_006', 3, 'pas cher', '不贵，便宜', 'loc.', 'A2', 'Quelque chose de petit et pas cher.', 'pa ʃɛʁ', NULL),
  ('inp_a2_006', 4, 'stylos', '钢笔，笔', 'n.m.', 'A2', 'Regardez ces stylos.', 'sti.lo', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a2_006', 6, 'au revoir', '再见', 'loc.', 'A1', 'Merci et au revoir !', 'o ʁə.vwaʁ', NULL),
  ('inp_a2_007', 1, 'un café', '一杯咖啡', 'n.m.', 'A1', 'Je voudrais un café, s''il vous plaît.', 'œ̃ ka.fe', NULL),
  ('inp_a2_007', 2, 'café noir', '黑咖啡', 'n.m.', 'A2', 'Un café noir ou un café au lait ?', 'ka.fe nwaʁ', NULL),
  ('inp_a2_007', 3, 'café au lait', '牛奶咖啡', 'n.m.', 'A2', 'Un café au lait, s''il vous plaît.', 'ka.fe o lɛ', NULL),
  ('inp_a2_007', 4, 'du sucre', '糖', 'n.m.', 'A2', 'Vous le voulez avec du sucre ?', 'dy sykʁ', NULL),
  ('inp_a2_007', 5, 'sans sucre', '不加糖', 'loc.', 'A2', 'Non, merci. Sans sucre.', 'sɑ̃ sykʁ', NULL),
  ('inp_a2_007', 6, 'euros', '欧元', 'n.m.', 'A2', 'Ça fait trois euros.', 'ø.ʁo', NULL),
  ('inp_b1_001', 1, 'l''appartement', '公寓', 'n.m.', 'A2', 'J''appelle au sujet de l''appartement à louer.', 'la.paʁt.mɑ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_001', 1, 'à louer', '出租', 'loc.', 'A2', 'L''appartement à louer.', 'a lwe', NULL),
  ('inp_b1_001', 2, 'disponible', '可用的，空着的', 'adj.', 'B1', 'Il est encore disponible.', 'dis.po.nibl', NULL),
  ('inp_b1_001', 3, 'loyer', '租金', 'n.m.', 'B1', 'Le montant du loyer ?', 'lwa.je', NULL),
  ('inp_b1_001', 4, 'charges', '杂费，公共费用', 'n.f.', 'B1', 'Six cents euros par mois, charges comprises.', 'ʃaʁʒ', NULL),
  ('inp_b1_001', 4, 'par mois', '每月', 'loc.', 'A2', 'C''est six cents euros par mois.', 'paʁ mwa', NULL),
  ('inp_b1_001', 5, 'acceptés', '被接受，被允许', 'v.', 'B1', 'Est-ce que les animaux sont acceptés ?', 'ak.sɛp.te', NULL),
  ('inp_b1_001', 6, 'à côté', '在旁边', 'loc.', 'A2', 'Il y a un parc juste à côté.', 'a ko.te', NULL),
  ('inp_b1_002', 1, 'docteur', '医生', 'n.m.', 'A2', 'Bonjour docteur, je ne me sens pas très bien.', 'dɔk.tœʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_002', 2, 'mal à la tête', '头疼', 'loc.', 'A2', 'Avez-vous mal à la tête ?', 'mal a la tɛt', NULL),
  ('inp_b1_002', 3, 'fièvre', '发烧', 'n.f.', 'B1', 'J''ai aussi un peu de fièvre.', 'fjɛvʁ', NULL),
  ('inp_b1_002', 4, 'médicaments', '药物', 'n.m.', 'B1', 'Avez-vous pris des médicaments ?', 'me.di.ka.mɑ̃', NULL),
  ('inp_b1_002', 5, 'pas encore', '还没有', 'loc.', 'A2', 'Non, pas encore.', 'pa zɑ̃.kɔʁ', NULL),
  ('inp_b1_002', 5, 'd''abord', '首先，先', 'adv.', 'B1', 'Je voulais vous voir d''abord.', 'da.bɔʁ', NULL),
  ('inp_b1_002', 6, 'une ordonnance', '处方', 'n.f.', 'B1', 'Je vais vous faire une ordonnance.', 'yn ɔʁ.dɔ.nɑ̃s', NULL),
  ('inp_b1_003', 1, 'semaine', '星期，一周', 'n.f.', 'A1', 'Comment s''est passée ta semaine ?', 'sə.mɛn', NULL),
  ('inp_b1_003', 2, 'occupé', '忙碌的', 'adj.', 'B1', 'J''ai été très occupé au bureau.', 'ɔ.ky.pe', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_003', 2, 'bureau', '办公室', 'n.m.', 'A2', 'J''ai été très occupé au bureau.', 'by.ʁo', NULL),
  ('inp_b1_003', 3, 'réunions', '会议', 'n.f.', 'B1', 'J''ai eu beaucoup de réunions.', 'ʁe.y.njɔ̃', NULL),
  ('inp_b1_003', 4, 'ces temps-ci', '最近，这些日子', 'loc.', 'B1', 'On travaille trop ces temps-ci.', 'se tɑ̃ si', NULL),
  ('inp_b1_003', 5, 'week-end', '周末', 'n.m.', 'A2', 'Le week-end arrive bientôt.', 'wik.ɛnd', NULL),
  ('inp_b1_003', 5, 'bientôt', '不久，很快', 'adv.', 'A2', 'Le week-end arrive bientôt.', 'bjɛ̃.to', NULL),
  ('inp_b1_003', 6, 'prendre un verre', '喝一杯', 'loc.', 'B1', 'On devrait aller prendre un verre vendredi soir !', 'pʁɑ̃dʁ œ̃ vɛʁ', NULL),
  ('inp_b1_004', 1, 'train', '火车', 'n.m.', 'A1', 'J''ai pris le train pour aller à Lyon.', 'tʁɛ̃', NULL),
  ('inp_b1_004', 2, 'départ', '出发', 'n.m.', 'B1', 'Le départ était à huit heures.', 'de.paʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_004', 2, 'retard', '延误，迟到', 'n.m.', 'B1', 'Le train a eu du retard.', 'ʁə.taʁ', NULL),
  ('inp_b1_004', 3, 'quai', '站台', 'n.m.', 'B1', 'J''attendais sur le quai.', 'kɛ', NULL),
  ('inp_b1_004', 3, 'âgée', '年长的', 'adj.', 'B1', 'Une dame âgée.', 'a.ʒe', NULL),
  ('inp_b1_004', 4, 'places assises', '座位', 'n.f.', 'B1', 'Nous avons trouvé des places assises.', 'plas a.siz', NULL),
  ('inp_b1_004', 5, 'pendant', '在……期间', 'prép.', 'A2', 'Pendant le voyage, j''ai lu un magazine.', 'pɑ̃.dɑ̃', NULL),
  ('inp_b1_004', 6, 'enfin', '终于', 'adv.', 'B1', 'Nous sommes arrivés enfin à midi.', 'ɑ̃.fɛ̃', NULL),
  ('inp_b1_005', 1, 'libre', '空闲的', 'adj.', 'A2', 'Tu es libre samedi soir ?', 'libʁ', NULL),
  ('inp_b1_005', 1, 'inviter', '邀请', 'v.', 'B1', 'Je voudrais t''inviter au restaurant.', 'ɛ̃.vi.te', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_005', 2, 'avec plaisir', '很乐意', 'loc.', 'B1', 'Oui, avec plaisir !', 'a.vɛk plɛ.ziʁ', NULL),
  ('inp_b1_005', 3, 'vers', '大约，将近', 'prép.', 'A2', 'Vers dix-neuf heures, ça te va ?', 'vɛʁ', NULL),
  ('inp_b1_005', 4, 'se retrouve', '碰面，会合', 'v.', 'B1', 'On se retrouve où ?', 'sə ʁə.tʁuv', NULL),
  ('inp_b1_005', 5, 'place', '广场', 'n.f.', 'A2', 'Près de la place centrale.', 'plas', NULL),
  ('inp_b1_005', 6, 'Parfait', '完美的，太好了', 'adj.', 'B1', 'Parfait. Je t''attendrai là.', 'paʁ.fɛ', NULL),
  ('inp_b1_006', 1, 'téléphoné', '打电话', 'v.', 'A2', 'J''ai téléphoné à mon frère.', 'te.le.fɔ.ne', NULL),
  ('inp_b1_006', 2, 'répondu', '回答，接（电话）', 'v.', 'B1', 'Il n''a pas répondu du premier coup.', 'ʁe.pɔ̃.dy', NULL),
  ('inp_b1_006', 3, 'laissé', '留下', 'v.', 'B1', 'J''ai laissé un message.', 'lɛ.se', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_006', 3, 'message', '留言，消息', 'n.m.', 'A2', 'J''ai laissé un message sur son répondeur.', 'mɛ.saʒ', NULL),
  ('inp_b1_006', 3, 'répondeur', '答录机', 'n.m.', 'B1', 'Sur son répondeur.', 'ʁe.pɔ̃.dœʁ', NULL),
  ('inp_b1_006', 4, 'plus tard', '之后，稍后', 'loc.', 'A2', 'Deux heures plus tard, il m''a rappelé.', 'ply taʁ', NULL),
  ('inp_b1_006', 4, 'rappelé', '回电话', 'v.', 'B1', 'Il m''a rappelé.', 'ʁa.pə.le', NULL),
  ('inp_b1_006', 6, 'communication', '通话，交流', 'n.f.', 'B1', 'La communication a duré presque une heure.', 'kɔ.my.ni.ka.sjɔ̃', NULL),
  ('inp_b1_007', 1, 'envoyer', '寄，发送', 'v.', 'A2', 'Je voudrais envoyer ce paquet en Chine.', 'ɑ̃.vwa.je', NULL),
  ('inp_b1_007', 1, 'paquet', '包裹', 'n.m.', 'B1', 'Je voudrais envoyer ce paquet.', 'pa.kɛ', NULL),
  ('inp_b1_007', 2, 'par avion', '空运', 'loc.', 'B1', 'Vous voulez l''envoyer par avion ?', 'paʁ a.vjɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b1_007', 2, 'bateau', '船', 'n.m.', 'A2', 'Par avion ou par bateau ?', 'ba.to', NULL),
  ('inp_b1_007', 4, 'coûte', '花费', 'v.', 'A2', 'Ça coûte vingt euros.', 'kut', NULL),
  ('inp_b1_007', 5, 'timbres', '邮票', 'n.m.', 'B1', 'Je vais aussi acheter des timbres.', 'tɛ̃bʁ', NULL),
  ('inp_b1_007', 6, 'reçu', '收据', 'n.m.', 'B1', 'Voici votre reçu et vos timbres.', 'ʁə.sy', NULL),
  ('inp_b2_001', 1, 'environnement', '环境', 'n.m.', 'B1', 'La question de l''environnement est devenue centrale.', 'ɑ̃.vi.ʁɔn.mɑ̃', NULL),
  ('inp_b2_001', 2, 'réduire', '减少', 'v.', 'B2', 'Beaucoup de villes cherchent à réduire leurs déchets.', 'ʁe.dɥiʁ', NULL),
  ('inp_b2_001', 2, 'déchets', '垃圾，废弃物', 'n.m.', 'B2', 'Réduire leurs déchets et leur consommation d''énergie.', 'de.ʃɛ', NULL),
  ('inp_b2_001', 2, 'consommation', '消耗，消费', 'n.f.', 'B1', 'Leur consommation d''énergie.', 'kɔ̃.sɔ.ma.sjɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_001', 3, 'tri sélectif', '垃圾分类', 'n.m.', 'B2', 'Le tri sélectif est maintenant courant.', 'tʁi se.lɛk.tif', NULL),
  ('inp_b2_001', 4, 'pourtant', '然而，不过', 'adv.', 'B2', 'Pourtant, les habitudes individuelles ne suffisent pas.', 'puʁ.tɑ̃', NULL),
  ('inp_b2_001', 5, 'responsabilités', '责任', 'n.f.', 'B2', 'Les entreprises prennent leurs responsabilités.', 'ʁɛs.pɔ̃.sa.bi.li.te', NULL),
  ('inp_b2_001', 6, 'collective', '集体的', 'adj.', 'B2', 'Seule une action collective peut réellement changer la situation.', 'kɔ.lɛk.tiv', NULL),
  ('inp_b2_002', 1, 'projet', '项目', 'n.m.', 'B1', 'Notre projet prend trop de retard.', 'pʁɔ.ʒɛ', NULL),
  ('inp_b2_002', 1, 'retard', '延误，拖延', 'n.m.', 'B1', 'Notre projet prend trop de retard.', 'ʁə.taʁ', NULL),
  ('inp_b2_002', 2, 'manque', '缺少', 'v.', 'B2', 'Il nous manque des ressources.', 'mɑ̃k', NULL),
  ('inp_b2_002', 2, 'ressources', '资源', 'n.f.', 'B2', 'Il nous manque des ressources.', 'ʁə.suʁs', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_002', 4, 'à condition de', '前提是，条件是', 'loc.', 'B2', 'À condition de clarifier les rôles.', 'a kɔ̃.di.sjɔ̃ də', NULL),
  ('inp_b2_002', 4, 'clarifier', '澄清，明确', 'v.', 'B2', 'À condition de clarifier les rôles.', 'kla.ʁi.fje', NULL),
  ('inp_b2_002', 5, 'propose', '建议，提议', 'v.', 'B1', 'Je propose qu''on se réunisse dès lundi.', 'pʁɔ.poz', NULL),
  ('inp_b2_002', 6, 'ordre du jour', '议程', 'n.m.', 'B2', 'J''enverrai l''ordre du jour cet après-midi.', 'ɔʁdʁ dy ʒuʁ', NULL),
  ('inp_b2_003', 1, 'différence', '差异，不同', 'n.f.', 'B1', 'Tu as remarqué une différence entre les deux cultures ?', 'di.fe.ʁɑ̃s', NULL),
  ('inp_b2_003', 2, 'attachent', '重视，赋予', 'v.', 'B2', 'Les Français attachent beaucoup d''importance aux repas.', 'a.taʃ', NULL),
  ('inp_b2_003', 3, 'durer', '持续', 'v.', 'B1', 'Un repas peut durer plusieurs heures ici.', 'dy.ʁe', NULL),
  ('inp_b2_003', 3, 'plusieurs', '好几个，数个', 'adj.', 'B1', 'Un repas peut durer plusieurs heures.', 'plyzjœʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_003', 4, 'partage', '分享', 'v.', 'B1', 'On partage souvent les plats au milieu de la table.', 'paʁ.taʒ', NULL),
  ('inp_b2_003', 5, 'coutume', '习俗', 'n.f.', 'B2', 'C''est une belle coutume.', 'ku.tym', NULL),
  ('inp_b2_003', 5, 'habitué', '习惯的', 'adj.', 'B2', 'Je ne m''y suis pas encore habitué.', 'a.bi.tɥe', NULL),
  ('inp_b2_003', 6, 'curieux', '好奇的', 'adj.', 'B1', 'L''important est de rester curieux.', 'ky.ʁjø', NULL),
  ('inp_b2_004', 1, 'médias', '媒体', 'n.m.', 'B1', 'Les médias sociaux occupent une place prépondérante.', 'me.dja', NULL),
  ('inp_b2_004', 1, 'prépondérante', '占主导地位的', 'adj.', 'C1', 'Une place prépondérante dans notre vie.', 'pʁe.pɔ̃.de.ʁɑ̃t', NULL),
  ('inp_b2_004', 2, 'circule', '流通，传播', 'v.', 'B2', 'L''information circule plus vite que jamais.', 'siʁ.kyl', NULL),
  ('inp_b2_004', 2, 'fiabilité', '可靠性', 'n.f.', 'B2', 'Sa fiabilité reste incertaine.', 'fja.bi.li.te', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_004', 3, 'esprit critique', '批判精神', 'n.m.', 'B2', 'Il est essentiel de développer un esprit critique.', 'ɛ.spʁi kʁi.tik', NULL),
  ('inp_b2_004', 4, 'vérifie', '核实，检查', 'v.', 'B1', 'Je vérifie toujours plusieurs sources.', 've.ʁi.fje', NULL),
  ('inp_b2_004', 5, 'journalistes', '记者', 'n.m.', 'B1', 'Les journalistes ont un rôle important à jouer.', 'ʒuʁ.na.list', NULL),
  ('inp_b2_004', 6, 'distinguer', '区分', 'v.', 'B2', 'Distinguer les faits des opinions.', 'dis.tɛ̃.ɡe', NULL),
  ('inp_b2_005', 1, 'télétravail', '远程办公', 'n.m.', 'B2', 'Le télétravail a complètement changé notre manière de travailler.', 'te.le.tʁa.vaj', NULL),
  ('inp_b2_005', 1, 'manière', '方式', 'n.f.', 'B1', 'Notre manière de travailler.', 'ma.njɛʁ', NULL),
  ('inp_b2_005', 2, 'limites', '局限，界限', 'n.f.', 'B2', 'Il a aussi ses limites.', 'li.mit', NULL),
  ('inp_b2_005', 4, 'contact humain', '人际接触', 'n.m.', 'B2', 'On perd le contact humain.', 'kɔ̃.takt y.mɛ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_005', 4, 'vie privée', '私生活', 'n.f.', 'B2', 'La séparation entre vie privée et travail.', 'vi pʁi.ve', NULL),
  ('inp_b2_005', 5, 'transport', '交通，通勤', 'n.m.', 'B1', 'On gagne beaucoup de temps en transport.', 'tʁɑ̃s.pɔʁ', NULL),
  ('inp_b2_005', 6, 'modèle hybride', '混合模式', 'n.m.', 'B2', 'La solution est un modèle hybride.', 'mɔ.dɛl i.bʁid', NULL),
  ('inp_b2_005', 6, 'à mi-chemin', '折中地，中途', 'loc.', 'B2', 'Un modèle hybride, à mi-chemin.', 'a mi.ʃə.mɛ̃', NULL),
  ('inp_b2_006', 1, 'recevoir', '接待，接见', 'v.', 'B1', 'Merci de me recevoir.', 'ʁə.sə.vwaʁ', NULL),
  ('inp_b2_006', 1, 'poste', '职位', 'n.m.', 'B2', 'Je m''intéresse beaucoup à ce poste.', 'pɔst', NULL),
  ('inp_b2_006', 3, 'expérience', '经验', 'n.f.', 'B1', 'J''ai cinq ans d''expérience dans le marketing digital.', 'ɛk.spe.ʁjɑ̃s', NULL),
  ('inp_b2_006', 3, 'marketing', '营销', 'n.m.', 'B2', 'Dans le marketing digital.', 'maʁ.ke.tiŋ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_006', 4, 'qualités', '优点，品质', 'n.f.', 'B2', 'Quelles sont vos principales qualités, selon vous ?', 'ka.li.te', NULL),
  ('inp_b2_006', 5, 'organisé', '有条理的', 'adj.', 'B2', 'Je suis organisé.', 'ɔʁ.ɡa.ni.ze', NULL),
  ('inp_b2_006', 5, 'adapte', '适应', 'v.', 'B2', 'Je m''adapte facilement au changement.', 'a.dapt', NULL),
  ('inp_b2_006', 6, 'contacterons', '将联系', 'v.', 'B1', 'Nous vous contacterons la semaine prochaine.', 'kɔ̃.tak.tə.ʁɔ̃', NULL),
  ('inp_b2_007', 1, 'indéniables', '不可否认的', 'adj.', 'C1', 'Des avantages indéniables.', 'ɛ̃.de.njabl', NULL),
  ('inp_b2_007', 2, 'variété', '多样性', 'n.f.', 'B2', 'Une variété de services et de cultures exceptionnelle.', 'va.ʁje.te', NULL),
  ('inp_b2_007', 2, 'exceptionnelle', '格外的，出众的', 'adj.', 'B2', 'Une variété exceptionnelle.', 'ɛk.sɛp.sjɔ.nɛl', NULL),
  ('inp_b2_007', 3, 'coût de la vie', '生活成本', 'n.m.', 'B1', 'Le coût de la vie y est souvent élevé.', 'ku də la vi', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_b2_007', 3, 'élevé', '高的', 'adj.', 'B2', 'Le coût de la vie est élevé.', 'e.lə.ve', NULL),
  ('inp_b2_007', 4, 'pollution', '污染', 'n.f.', 'B2', 'Le bruit et la pollution pèsent sur le quotidien.', 'pɔ.ly.sjɔ̃', NULL),
  ('inp_b2_007', 4, 'quotidien', '日常生活', 'n.m.', 'B2', 'Le bruit pèse sur le quotidien.', 'kɔ.ti.djɛ̃', NULL),
  ('inp_b2_007', 5, 'malgré tout', '尽管如此', 'loc.', 'B2', 'Malgré tout, beaucoup de jeunes choisissent de s''y installer.', 'mal.ɡʁe tu', NULL),
  ('inp_b2_007', 6, 'aspirations', '抱负，愿望', 'n.f.', 'C1', 'Un choix qui reflète nos aspirations et nos priorités.', 'as.pi.ʁa.sjɔ̃', NULL),
  ('inp_a1_001', 1, 'bonjour', '你好', 'interj.', 'A1', 'Bonjour ! Je m’appelle Léa.', 'bɔ̃.ʒuʁ', NULL),
  ('inp_a1_001', 1, 's’appeler', '名叫', 'v.pr.', 'A1', 'Bonjour ! Je m’appelle Léa.', 'sa.pe.le', NULL),
  ('inp_a1_001', 2, 'française', '法国的（阴性）', 'adj.', 'A1', 'Je suis française.', 'fʁɑ̃.sɛz', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_001', 3, 'vingt ans', '二十岁', 'loc.', 'A1', 'J’ai vingt ans.', 'vɛ̃.tɑ̃', NULL),
  ('inp_a1_001', 4, 'habiter', '居住', 'v.', 'A1', 'J’habite à Lyon.', 'a.bi.te', NULL),
  ('inp_a1_001', 5, 'parler', '说', 'v.', 'A1', 'Je parle français et un peu de chinois.', 'paʁ.le', NULL),
  ('inp_a1_001', 5, 'un peu de', '一点儿', 'loc.', 'A1', 'Je parle français et un peu de chinois.', 'œ̃ pø də', NULL),
  ('inp_a1_001', 6, 'enchantée', '很高兴认识你', 'interj.', 'A1', 'Enchantée !', 'ɑ̃.ʃɑ̃.te', NULL),
  ('inp_a1_002', 1, 'chat', '猫', 'n.m.', 'A1', 'J’ai un chat.', 'ʃa', NULL),
  ('inp_a1_002', 1, 'avoir', '有', 'v.', 'A1', 'J’ai un chat.', 'a.vwaʁ', NULL),
  ('inp_a1_002', 3, 'aussi', '也', 'adv.', 'A1', 'J’ai aussi un vélo.', 'o.si', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_002', 3, 'vélo', '自行车', 'n.m.', 'A1', 'J’ai aussi un vélo.', 've.lo', NULL),
  ('inp_a1_002', 4, 'voiture', '汽车', 'n.f.', 'A1', 'Je n’ai pas de voiture.', 'vwa.tyʁ', NULL),
  ('inp_a1_002', 4, 'ne ... pas', '不（否定）', 'loc.', 'A1', 'Je n’ai pas de voiture.', 'nə ... pa', NULL),
  ('inp_a1_002', 5, 'chien', '狗', 'n.m.', 'A1', 'Tu as un chien ?', 'ʃjɛ̃', NULL),
  ('inp_a1_002', 6, 'non', '不，不是', 'adv.', 'A1', 'Non, je n’ai pas de chien.', 'nɔ̃', NULL),
  ('inp_a1_003', 1, 'huit', '八', 'num.', 'A1', 'Il est huit heures.', 'ɥit', NULL),
  ('inp_a1_003', 1, 'heures', '点钟', 'n.f.', 'A1', 'Il est huit heures.', 'œʁ', NULL),
  ('inp_a1_003', 2, 'se lever', '起床', 'v.pr.', 'A1', 'Je me lève à sept heures.', 'sə lə.ve', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_003', 2, 'sept', '七', 'num.', 'A1', 'Je me lève à sept heures.', 'sɛt', NULL),
  ('inp_a1_003', 3, 'deux', '二', 'num.', 'A1', 'J’ai deux frères.', 'dø', NULL),
  ('inp_a1_003', 3, 'frère', '兄弟', 'n.m.', 'A1', 'J’ai deux frères.', 'fʁɛʁ', NULL),
  ('inp_a1_003', 4, 'baguette', '法棍', 'n.f.', 'A1', 'Une baguette, s’il vous plaît.', 'ba.ɡɛt', NULL),
  ('inp_a1_003', 4, 's’il vous plaît', '请', 'loc.', 'A1', 'Une baguette, s’il vous plaît.', 'sil vu plɛ', NULL),
  ('inp_a1_003', 5, 'trois', '三', 'num.', 'A1', 'Ça fait trois euros.', 'tʁwa', NULL),
  ('inp_a1_003', 5, 'euro', '欧元', 'n.m.', 'A1', 'Ça fait trois euros.', 'ø.ʁo', NULL),
  ('inp_a1_004', 1, 'voici', '这是', 'prép.', 'A1', 'Voici ma mère.', 'vwa.si', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_004', 1, 'mère', '妈妈', 'n.f.', 'A1', 'Voici ma mère.', 'mɛʁ', NULL),
  ('inp_a1_004', 2, 'institutrice', '小学女教师', 'n.f.', 'A1', 'Elle est institutrice.', 'ɛ̃s.ti.ty.tʁis', NULL),
  ('inp_a1_004', 3, 'père', '爸爸', 'n.m.', 'A1', 'Voici mon père.', 'pɛʁ', NULL),
  ('inp_a1_004', 4, 'médecin', '医生', 'n.m.', 'A1', 'Il est médecin.', 'me.də.sɛ̃', NULL),
  ('inp_a1_004', 5, 'sœur', '姐妹', 'n.f.', 'A1', 'J’ai une sœur.', 'sœʁ', NULL),
  ('inp_a1_004', 6, 'nous', '我们', 'pron.', 'A1', 'Nous habitons à Paris.', 'nu', NULL),
  ('inp_a1_005', 1, 'aimer', '喜欢', 'v.', 'A1', 'J’aime le bleu.', 'e.me', NULL),
  ('inp_a1_005', 1, 'bleu', '蓝色', 'adj.', 'A1', 'J’aime le bleu.', 'blø', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_005', 2, 'ciel', '天空', 'n.m.', 'A1', 'Le ciel est bleu.', 'sjɛl', NULL),
  ('inp_a1_005', 3, 'chemise', '衬衫', 'n.f.', 'A1', 'Ma chemise est blanche.', 'ʃə.miz', NULL),
  ('inp_a1_005', 3, 'blanche', '白色', 'adj.', 'A1', 'Ma chemise est blanche.', 'blɑ̃ʃ', NULL),
  ('inp_a1_005', 4, 'rouge', '红色', 'adj.', 'A1', 'J’ai une voiture rouge.', 'ʁuʒ', NULL),
  ('inp_a1_005', 5, 'noir', '黑色', 'adj.', 'A1', 'Tu aimes le noir ?', 'nwaʁ', NULL),
  ('inp_a1_005', 6, 'beaucoup', '很，非常', 'adv.', 'A1', 'Oui, j’aime beaucoup le noir.', 'bo.ku', NULL),
  ('inp_a1_006', 1, 'manger', '吃', 'v.', 'A1', 'Je mange du pain le matin.', 'mɑ̃.ʒe', NULL),
  ('inp_a1_006', 1, 'pain', '面包', 'n.m.', 'A1', 'Je mange du pain le matin.', 'pɛ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_006', 1, 'matin', '早上', 'n.m.', 'A1', 'Je mange du pain le matin.', 'ma.tɛ̃', NULL),
  ('inp_a1_006', 2, 'boire', '喝', 'v.', 'A1', 'Je bois du café.', 'bwaʁ', NULL),
  ('inp_a1_006', 3, 'aller', '去', 'v.', 'A1', 'Je vais au travail à pied.', 'a.le', NULL),
  ('inp_a1_006', 3, 'travail', '工作', 'n.m.', 'A1', 'Je vais au travail à pied.', 'tʁa.vaj', NULL),
  ('inp_a1_006', 3, 'à pied', '步行', 'loc.', 'A1', 'Je vais au travail à pied.', 'a pje', NULL),
  ('inp_a1_006', 4, 'soir', '晚上', 'n.m.', 'A1', 'Le soir, je lis un livre.', 'swaʁ', NULL),
  ('inp_a1_006', 4, 'lire', '读', 'v.', 'A1', 'Le soir, je lis un livre.', 'liʁ', NULL),
  ('inp_a1_006', 5, 'télé', '电视', 'n.f.', 'A1', 'Je regarde la télé.', 'te.le', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_006', 6, 'dormir', '睡觉', 'v.', 'A1', 'Je dors à dix heures.', 'dɔʁ.miʁ', NULL),
  ('inp_a1_007', 1, 'qui', '谁', 'pron.', 'A1', 'Qui es-tu ?', 'ki', NULL),
  ('inp_a1_007', 2, 'comment', '怎么', 'adv.', 'A1', 'Comment t’appelles-tu ?', 'kɔ.mɑ̃', NULL),
  ('inp_a1_007', 3, 'où', '哪里', 'adv.', 'A1', 'Où habites-tu ?', 'u', NULL),
  ('inp_a1_007', 4, 'quel', '哪个', 'adj.', 'A1', 'Quel âge as-tu ?', 'kɛl', NULL),
  ('inp_a1_007', 4, 'âge', '年龄', 'n.m.', 'A1', 'Quel âge as-tu ?', 'ɑʒ', NULL),
  ('inp_a1_007', 5, 'faire', '做', 'v.', 'A1', 'Qu’est-ce que tu fais ?', 'fɛʁ', NULL),
  ('inp_a1_007', 6, 'pourquoi', '为什么', 'adv.', 'A1', 'Pourquoi ?', 'puʁ.kwa', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_008', 1, 'malade', '生病', 'adj.', 'A1', 'Je ne suis pas malade.', 'ma.lad', NULL),
  ('inp_a1_008', 2, 'faim', '饿', 'n.f.', 'A1', 'Je n’ai pas faim.', 'fɛ̃', NULL),
  ('inp_a1_008', 3, 'alcool', '酒', 'n.m.', 'A1', 'Je ne bois pas d’alcool.', 'al.kɔl', NULL),
  ('inp_a1_008', 4, 'dimanche', '星期日', 'n.m.', 'A1', 'Je ne travaille pas le dimanche.', 'di.mɑ̃ʃ', NULL),
  ('inp_a1_008', 5, 'vrai', '真的', 'adj.', 'A1', 'Ce n’est pas vrai.', 'vʁɛ', NULL),
  ('inp_a1_008', 6, 'désolé', '抱歉', 'adj.', 'A1', 'Désolé !', 'de.zɔ.le', NULL),
  ('inp_a1_009', 1, 'café', '咖啡', 'n.m.', 'A1', 'Bonjour, un café, s’il vous plaît.', 'ka.fe', NULL),
  ('inp_a1_009', 2, 'monsieur', '先生', 'n.m.', 'A1', 'Un café, monsieur ?', 'mə.sjø', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_009', 3, 'merci', '谢谢', 'interj.', 'A1', 'Oui, merci.', 'mɛʁ.si', NULL),
  ('inp_a1_009', 4, 'voilà', '给你，这就是', 'interj.', 'A1', 'Voilà. Ça fait deux euros.', 'vwa.la', NULL),
  ('inp_a1_009', 5, 'voici', '这是', 'prép.', 'A1', 'Voici deux euros.', 'vwa.si', NULL),
  ('inp_a1_009', 6, 'bonne journée', '祝你有美好的一天', 'loc.', 'A1', 'Merci, bonne journée !', 'bɔn ʒuʁ.ne', NULL),
  ('inp_a1_010', 1, 'salut', '嗨，你好', 'interj.', 'A1', 'Salut ! Je m’appelle Paul.', 'sa.ly', NULL),
  ('inp_a1_010', 2, 'moi', '我', 'pron.', 'A1', 'Bonjour Paul, moi c’est Sophie.', 'mwa', NULL),
  ('inp_a1_010', 4, 'belge', '比利时的', 'adj.', 'A1', 'Non, je suis belge. Et toi ?', 'bɛlʒ', NULL),
  ('inp_a1_010', 4, 'et toi', '你呢', 'loc.', 'A1', 'Non, je suis belge. Et toi ?', 'e twa', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('inp_a1_010', 5, 'chinois', '中国的', 'adj.', 'A1', 'Je suis chinois.', 'ʃi.nwa', NULL),
  ('gen_a1_001', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour !', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_001', NULL, 'Comment', '怎样，如何', 'adv.', 'A1', 'Comment ça va ?', 'kɔ̃ ʁə', NULL),
  ('gen_a1_001', NULL, 'ça va', '你好吗', 'phr.', 'A1', 'Comment ça va ?', 'sɑ vɑ', NULL),
  ('gen_a1_001', NULL, 'Je', '我', 'pron.', 'A1', 'Je me lève à 7 heures.', 'ʒe', NULL),
  ('gen_a1_001', NULL, 'me lève', '起床', 'v.', 'A1', 'Je me lève à 7 heures.', 'mə lev', NULL),
  ('gen_a1_003', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, comment ça va ?', 'bɔ̃ʁo', NULL),
  ('gen_a1_003', NULL, 'pouvez-vous', '你能', 'v.pr.', 'A1', 'Pouvez-vous me donner un pain ?', 'puvəv', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_003', NULL, 'un', '一', 'art.', 'A1', 'un pain', 'ɛ̃', NULL),
  ('gen_a1_003', NULL, 'paine', '面包', 'n.m.', 'A1', 'Je veux un pain.', 'pan', NULL),
  ('gen_a1_003', NULL, 'complet', '全麦的', 'adj.', 'A1', 'le pain complet', 'kɔ̃plɛ', NULL),
  ('gen_a1_005', NULL, 'vais', '去，走', 'v.', 'A1', 'Je vais à la plage.', 'vai', NULL),
  ('gen_a1_005', NULL, 'plage', '海滩', 'n.f.', 'A1', 'Nous allons à la plage.', 'plag', NULL),
  ('gen_a1_005', NULL, 'parc', '公园', 'n.m.', 'A1', 'Il y a un parc près de chez nous.', 'par', NULL),
  ('gen_a1_005', NULL, 'amis', '朋友', 'n.m.', 'A1', 'Mes amis sont ici.', 'ami', NULL),
  ('gen_a1_007', NULL, 'prêter', '借', 'v.', 'A1', 'Je peux te prêter mon stylo.', 'pʁe.tʀe', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_007', NULL, 'livre', '书', 'n.m.', 'A1', 'Il a beaucoup de livres.', 'l.vʁ', NULL),
  ('gen_a1_007', NULL, 'oui', '是的', 'adv.', 'A1', 'Tu veux boire du thé ?', 'wɛ', NULL),
  ('gen_a1_007', NULL, 'merci', '谢谢', 'intj.', 'A1', 'Merci pour ton aide.', 'mɛʁ.si', NULL),
  ('gen_a1_008', NULL, 'rendez-vous', '预约', 'n.m.', 'A1', 'Je veux prendre un rendez-vous.', 'ʁɑ̃.də.vw', NULL),
  ('gen_a1_008', NULL, 'coupe', '剪发', 'n.f.', 'A1', 'Je veux une coupe courte.', 'ku.p', NULL),
  ('gen_a1_008', NULL, 'disponible', '有空', 'adj.', 'A1', 'Je suis disponible demain.', 'di.spɑ̃.a.bəl', NULL),
  ('gen_a1_008', NULL, 'merci', '谢谢', 'interj.', 'A1', 'Merci pour ton aide.', 'mɛʁ.si', NULL),
  ('gen_a1_011', NULL, 'billet', '票', 'n.m.', 'A1', 'un billet de train', 'bile', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_011', NULL, 'aller simple', '单程票', 'adj.', 'A1', 'un billet aller simple', 'alɛʁ sɛ̃pl', NULL),
  ('gen_a1_011', NULL, 'retour', '往返', 'n.m.', 'A1', 'un billet aller-retour', 'ʁtwɛʁ', NULL),
  ('gen_a1_011', NULL, 's''il vous plaît', '请', 'interj.', 'A1', 'Je veux un café, s''il vous plaît.', 'sɛl vɔz plɛ', NULL),
  ('gen_a1_013', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, comment ça va ?', 'bɔ̃ʁo', NULL),
  ('gen_a1_013', NULL, 'taxi', '出租车', 'n.m.', 'A1', 'Je prends un taxi.', 'taksi', NULL),
  ('gen_a1_013', NULL, 'Oui', '是的', 'adv.', 'A1', 'Oui, je veux ça.', 'wɛ', NULL),
  ('gen_a1_013', NULL, 'voudrais', '想要', 'v. irreg.', 'A1', 'Je voudrais un verre d''eau.', 'vudʁa', NULL),
  ('gen_a1_013', NULL, 'aéroport', '机场', 'n.m.', 'A1', 'Je vais à l''aéroport.', 'ɛʁɔːpɔʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_015', NULL, 'Bonjour', '你好', 'int. (interjection)', 'A1', 'Bonjour, comment ça va ?', 'bɔ̃ʁʒo', NULL),
  ('gen_a1_015', NULL, 'centre-ville', '市中心', 'n.m.', 'A1', 'Je vais au centre-ville.', 'sɛ̃.tɛʁ.vil', NULL),
  ('gen_a1_015', NULL, 'bus', '公交', 'n.m.', 'A1', 'Prenez le bus 3.', 'bys', NULL),
  ('gen_a1_015', NULL, 'station', '站', 'n.f.', 'A1', 'Descendez à la station.', 'stasjɔ̃', NULL),
  ('gen_a1_016', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, comment ça va ?', 'bɔ̃ʁo', NULL),
  ('gen_a1_016', NULL, 'pouvez-vous', '你能', 'v.', 'A1', 'Pouvez-vous me donner l''heure ?', 'puvəv', NULL),
  ('gen_a1_016', NULL, 'dire', '告诉', 'v.', 'A1', 'Je peux te dire que je suis en retard.', 'dɛʁ', NULL),
  ('gen_a1_016', NULL, 'quand', '什么时候', 'adv.', 'A1', 'Quand est-ce que tu viens ?', 'kɑ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_016', NULL, 'le', '下一班', 'art.', 'A1', 'Le prochain train est à 9h.', 'lə', NULL),
  ('gen_a1_016', NULL, 'train', '火车', 'n.m.', 'A1', 'Je vais en train.', 'tʁɛn', NULL),
  ('gen_a1_016', NULL, 'Paris', '巴黎', 'n.m.', 'A1', 'Je vais à Paris.', 'pari', NULL),
  ('gen_a1_016', NULL, 'part', '出发', 'v.', 'A1', 'Le train part à 8h.', 'pɑʁt', NULL),
  ('gen_a1_016', NULL, 'bus', '公交车', 'n.m.', 'A1', 'Je vais en bus.', 'by', NULL),
  ('gen_a1_017', NULL, 'essayer', '试穿', 'v.', 'A1', 'Je vais essayer cette chemise.', 'ɛs.tai.ʁ', NULL),
  ('gen_a1_017', NULL, 'robe', '裙子', 'n.f.', 'A1', 'Cette robe est jolie.', 'ʁɔb', NULL),
  ('gen_a1_017', NULL, 'cabine', '换衣间', 'n.f.', 'A1', 'La cabine est grande.', 'kabin', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_017', NULL, 'joli', '好看的', 'adj.', 'A1', 'Ce livre est joli.', 'ʒɔ.li', NULL),
  ('gen_a1_019', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, comment ça va ?', 'boʁn', NULL),
  ('gen_a1_019', NULL, 'cherche', '找', 'v.', 'A1', 'Je cherche mon portefeuille.', 'ʃɛʁtʃ', NULL),
  ('gen_a1_019', NULL, 'poivre', '胡椒', 'n.m.', 'A1', 'J''aime le goût du poivre.', 'pɔvɛʁ', NULL),
  ('gen_a1_019', NULL, 'Dis-moi', '请问', 'int.', 'A1', 'Dis-moi ton nom, s''il te plaît.', 'dis''mwa', NULL),
  ('gen_a1_019', NULL, 'Merci', '谢谢', 'int.', 'A1', 'Merci pour ton aide.', 'mɛʁsi', NULL),
  ('gen_a1_022', NULL, 'achats', '购物', 'n.m.', 'A1', 'Je vais faire des achats.', 'a.ʃa', NULL),
  ('gen_a1_022', NULL, 'vêtements', '衣服', 'n.m.', 'A1', 'Je cherche des vêtements pour l''été.', 'vɛ.tɛmɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_022', NULL, 'saison', '季节', 'n.f.', 'A1', 'C''est la saison des fruits.', 'asezɔ̃', NULL),
  ('gen_a1_022', NULL, 'commander', '订购', 'v.', 'A1', 'Je vais commander un livre.', 'ko.mɑ̃.de', NULL),
  ('gen_a1_002', NULL, 'courses', '购物', 'n.f.', 'A1', 'Je vais faire mes courses.', 'kɔʁs', NULL),
  ('gen_a1_002', NULL, 'supermarché', '超市', 'n.m.', 'A1', 'Je vais au supermarché.', 'supɛʁmɑʁʃe', NULL),
  ('gen_a1_002', NULL, 'bannière', '旗帜', 'n.f.', 'A1', 'Je prends une bannière.', 'banjeʁ', NULL),
  ('gen_a1_002', NULL, 'produits', '产品', 'n.m.pl.', 'A1', 'Je dois acheter des produits.', 'pʁɔdyti', NULL),
  ('gen_a1_002', NULL, 'fruits', '水果', 'n.m.pl.', 'A1', 'Je suis dans le rayon des fruits.', 'fʁwi', NULL),
  ('gen_a1_002', NULL, 'légumes', '蔬菜', 'n.m.pl.', 'A1', 'Je suis dans le rayon des légumes.', 'lɛɡym', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_002', NULL, 'tomates', '西红柿', 'n.f.pl.', 'A1', 'Les tomates sont rouges.', 'tɔmat', NULL),
  ('gen_a1_002', NULL, 'pommes', '苹果', 'n.f.pl.', 'A1', 'Les pommes sont jaunes.', 'pɔm', NULL),
  ('gen_a1_010', NULL, 'vais', '去', 'v.', 'A1', 'Je vais à l''école.', 'vɛ', NULL),
  ('gen_a1_010', NULL, 'travail', '工作', 'n.m.', 'A1', 'Il travaille dans une entreprise.', 'tʁwaʁɔl', NULL),
  ('gen_a1_010', NULL, 'métro', '地铁', 'n.m.', 'A1', 'Je prends le métro pour aller au travail.', 'mɛtʁo', NULL),
  ('gen_a1_010', NULL, 'rapide', '快的', 'adj.', 'A1', 'Le train est rapide.', 'ʁapid', NULL),
  ('gen_a1_010', NULL, 'confortable', '舒适的', 'adj.', 'A1', 'La chaise est confortable.', 'kɔ̃fɔʁtɛbl', NULL),
  ('gen_a1_018', NULL, 'acheter', '买', 'v.', 'A1', 'Je veux acheter un livre.', 'a.ʃe.bɛʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_018', NULL, 'marchand', '售货员', 'n.m.', 'A1', 'Le marchand m''a demandé mon argent.', 'maʃ.ɑ̃', NULL),
  ('gen_a1_018', NULL, 'changer', '换', 'v.', 'A1', 'Je veux changer ce pull.', 'ʃa.ʒe', NULL),
  ('gen_a1_018', NULL, 'grand', '大', 'adj.', 'A1', 'Ce pull est trop grand.', 'ɡʁɑ̃', NULL),
  ('gen_a1_024', NULL, 'magasin', '商店', 'n.m.', 'A1', 'Je vais au magasin.', 'maɡa.sɛ̃', NULL),
  ('gen_a1_024', NULL, 'livre', '书', 'n.m.', 'A1', 'J''aime lire des livres.', 'libʁ', NULL),
  ('gen_a1_024', NULL, 'stylo', '钢笔', 'n.m.', 'A1', 'Je veux un stylo noir.', 'stilo', NULL),
  ('gen_a1_024', NULL, 'total', '总共', 'adj.', 'A1', 'Le total est de vingt euros.', 'tɔtal', NULL),
  ('gen_a1_024', NULL, 'euros', '欧元', 'n.m.', 'A1', 'J''ai vingt euros.', 'ɛʁo', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_024', NULL, 'change', '找零', 'n.m.', 'A1', 'Il me donne cinq euros de change.', 'ʃɑ̃ʒ', NULL),
  ('gen_a1_025', NULL, 'Bonjour', '您好', 'interj.', 'A1', 'Bonjour, comment ça va ?', 'bɔ̃ʁʁo', NULL),
  ('gen_a1_025', NULL, 'docteur', '医生', 'n.m.', 'A1', 'Je vais voir le docteur.', 'dɔktyʁ', NULL),
  ('gen_a1_025', NULL, 'mal', '痛', 'adj.', 'A1', 'J''ai mal à la main.', 'mal', NULL),
  ('gen_a1_025', NULL, 'tête', '头', 'n.f.', 'A1', 'J''ai mal à la tête.', 'te', NULL),
  ('gen_a1_025', NULL, 'fièvre', '发烧', 'n.f.', 'A1', 'Il a de la fièvre.', 'fɛʁvɛʁ', NULL),
  ('gen_a1_025', NULL, 'Merci', '谢谢', 'interj.', 'A1', 'Merci beaucoup.', 'mɛʁsi', NULL),
  ('gen_a1_004', NULL, 'Bonjour', '你好', 'interj.', 'A1', 'Bonjour tout le monde.', 'bɔ̃ʁʒu', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_004', NULL, 'voisin', '邻居', 'n.m.', 'A1', 'Mon voisin est sympa.', 'vwa.sɛ̃', NULL),
  ('gen_a1_004', NULL, 'dire', '说，告诉', 'v.', 'A1', 'Je vous dis que c''est bon.', 'dɛʁ', NULL),
  ('gen_a1_004', NULL, 'bonjour', '你好', 'interj.', 'A1', 'Bonjour à toi.', 'bɔ̃ʁʒu', NULL),
  ('gen_a1_004', NULL, 'allez', '去，走，好，行', 'v.', 'A1', 'Allez-y, c''est bon.', 'a.lɛ', NULL),
  ('gen_a1_004', NULL, 'bien', '好，好地', 'adj.', 'A1', 'Je vais bien.', 'bɛ̃', NULL),
  ('gen_a1_004', NULL, 'bon appétit', '祝你用餐愉快', 'interj.', 'A1', 'Bon appétit !', 'bɔ̃ ɑ̃.pɛ.ti', NULL),
  ('gen_a1_009', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour !', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_009', NULL, 'madame', '女士', 'n.f.', 'A1', 'Bonjour, madame !', 'madm', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_009', NULL, 'Où', '在哪里', 'adv.', 'A1', 'Où est la gare ?', 'ø', NULL),
  ('gen_a1_009', NULL, 'la gare', '火车站', 'n.f.', 'A1', 'Où est la gare ?', 'lɛ ɡaʁ', NULL),
  ('gen_a1_009', NULL, 'Je vais', '我要', 'v.', 'A1', 'Je vais prendre le train.', 'ʒə va', NULL),
  ('gen_a1_014', NULL, 'louer', '租用', 'v.', 'A1', 'Je veux louer une voiture.', 'ludʁ', NULL),
  ('gen_a1_014', NULL, 'voiture', '车', 'n.f.', 'A1', 'Je veux louer une voiture.', 'vɔtʁ', NULL),
  ('gen_a1_014', NULL, 'visiter', '参观', 'v.', 'A1', 'Je veux visiter la ville.', 'vistɛʁ', NULL),
  ('gen_a1_014', NULL, 'agence', '代理，行', 'n.f.', 'A1', 'Je vais à l''agence de location.', 'aʒɑ̃s', NULL),
  ('gen_a1_014', NULL, 'location', '租赁', 'n.f.', 'A1', 'Je vais à l''agence de location.', 'lɔkɑsjɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_014', NULL, 'responsable', '负责人', 'adj.', 'A1', 'Je parle avec le responsable.', 'ʁɔspɔ̃sabl', NULL),
  ('gen_a1_014', NULL, 'clés', '钥匙', 'n.f.pl.', 'A1', 'Il me donne les clés.', 'kɛl', NULL),
  ('gen_a1_014', NULL, 'monter', '上车', 'v.', 'A1', 'Je monte dans la voiture.', 'mɔ̃te', NULL),
  ('gen_a1_014', NULL, 'démarrer', '启动', 'v.', 'A1', 'Je démarre.', 'demɛʁ', NULL),
  ('gen_a1_021', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, madame !', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_021', NULL, 'madame', '女士', 'n.f.', 'A1', 'Bonjour, madame !', 'madm', NULL),
  ('gen_a1_021', NULL, 'article', '商品', 'n.m.', 'A1', 'Cet article coûte combien ?', 'artikl', NULL),
  ('gen_a1_021', NULL, 'coûte', '花费', 'v.', 'A1', 'Cet article coûte combien ?', 'ku', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_021', NULL, 'rabais', '折扣', 'n.m.', 'A1', 'Peut-on faire un rabais ?', 'ʁəbɛ', NULL),
  ('gen_a1_023', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, madame.', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_023', NULL, 'madame', '女士', 'n.f.', 'A1', 'Bonjour, madame.', 'madm', NULL),
  ('gen_a1_023', NULL, 'Je', '我', 'pron.', 'A1', 'Je voudrais payer par carte.', 'ʒe', NULL),
  ('gen_a1_023', NULL, 'voudrais', '想要', 'v. ind.', 'A1', 'Je voudrais payer par carte.', 'vudʁe', NULL),
  ('gen_a1_023', NULL, 'payer', '支付', 'v.', 'A1', 'Je voudrais payer par carte.', 'pe', NULL),
  ('gen_a1_023', NULL, 'par', '通过，用', 'prep.', 'A1', 'Je voudrais payer par carte.', 'paʁ', NULL),
  ('gen_a1_023', NULL, 'carte', '卡', 'n.f.', 'A1', 'Je voudrais payer par carte.', 'kaʁt', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_023', NULL, 'D''accord', '好的', 'int.', 'A1', 'D''accord, je vais vous chercher le terminal.', 'dakɔ̃', NULL),
  ('gen_a1_023', NULL, 'terminal', '终端', 'n.m.', 'A1', 'D''accord, je vais vous chercher le terminal.', 'tɛʁminal', NULL),
  ('gen_a1_026', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, madame.', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_026', NULL, 'madame', '女士', 'n.f.', 'A1', 'Bonjour, madame.', 'madm', NULL),
  ('gen_a1_026', NULL, 'Je', '我', 'pron.', 'A1', 'Je suis malade.', 'ʒe', NULL),
  ('gen_a1_026', NULL, 'suis', '是', 'v. être', 'A1', 'Je suis malade.', 'sju', NULL),
  ('gen_a1_026', NULL, 'malade', '生病的', 'adj.', 'A1', 'Je suis malade.', 'malad', NULL),
  ('gen_a1_026', NULL, 'voudrais', '想要', 'v. vouloir', 'A1', 'Je voudrais un médicament.', 'vudʁa', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_026', NULL, 'médicament', '药', 'n.m.', 'A1', 'Je voudrais un médicament.', 'medikamɑ̃', NULL),
  ('gen_a1_026', NULL, 'pour', '为了', 'prep.', 'A1', 'Je voudrais un médicament pour la toux.', 'puʁ', NULL),
  ('gen_a1_026', NULL, 'la', '咳嗽', 'art. le/la', 'A1', 'Je voudrais un médicament pour la toux.', 'la', NULL),
  ('gen_a1_027', NULL, 'Je', '我', 'pron.', 'A1', 'Je me sens mal.', 'ʒe', NULL),
  ('gen_a1_027', NULL, 'me sens', '我感觉', 'v.', 'A1', 'Je me sens mal.', 'mə sɑ̃', NULL),
  ('gen_a1_027', NULL, 'mal', '不舒服', 'adj.', 'A1', 'Je me sens mal.', 'mɑl', NULL),
  ('gen_a1_027', NULL, 'ai', '有', 'v.', 'A1', 'Je ai une douleur dans le ventre.', 'a', NULL),
  ('gen_a1_027', NULL, 'douleur', '疼痛', 'n.f.', 'A1', 'Je ai une douleur dans le ventre.', 'dɔylɛʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_028', NULL, 'rendez-vous', '预约', 'n.m.', 'A1', 'Je vais prendre un rendez-vous.', 'ʁɛnde.vu', NULL),
  ('gen_a1_028', NULL, 'visite médicale', '体检', 'n.f.', 'A1', 'Je vais faire une visite médicale.', 'vist mɛdikal', NULL),
  ('gen_a1_028', NULL, 'cabinet', '诊所', 'n.m.', 'A1', 'Le cabinet du docteur Martin.', 'kabɛn', NULL),
  ('gen_a1_028', NULL, 'docteur', '医生', 'n.m.', 'A1', 'Le docteur Martin.', 'dɔktyɛʁ', NULL),
  ('gen_a1_028', NULL, 'carnet de santé', '健康手册', 'n.m.', 'A1', 'Je dois préparer mon carnet de santé.', 'kɛʁnɛ də sɑ̃t', NULL),
  ('gen_a1_029', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour !', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_029', NULL, 'Je', '我', 'pron.', 'A1', 'Je vais au gym aujourd''hui.', 'ʒe', NULL),
  ('gen_a1_029', NULL, 'vais', '去', 'v.', 'A1', 'Je vais au gym aujourd''hui.', 'vɛ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_029', NULL, 'au', '到，去', 'prep.', 'A1', 'Je vais au gym aujourd''hui.', 'o', NULL),
  ('gen_a1_029', NULL, 'gym', '健身房', 'n.m.', 'A1', 'Je vais au gym aujourd''hui.', 'ʒim', NULL),
  ('gen_a1_029', NULL, 'aujourd''hui', '今天', 'adv.', 'A1', 'Je vais au gym aujourd''hui.', 'ɔ̃ʁdyuˈdɔi', NULL),
  ('gen_a1_029', NULL, 'Tu', '你', 'pron.', 'A1', 'Tu viens aussi ?', 'ty', NULL),
  ('gen_a1_029', NULL, 'viens', '来', 'v.', 'A1', 'Tu viens aussi ?', 'vɛ̃', NULL),
  ('gen_a1_029', NULL, 'aussi', '也', 'adv.', 'A1', 'Tu viens aussi ?', 'oˈsjɛ', NULL),
  ('gen_a1_030', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, docteur.', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_030', NULL, 'docteur', '医生', 'n.m.', 'A1', 'Bonjour, docteur.', 'dɔktyr', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_030', NULL, 'viens', '来', 'v.', 'A1', 'Je viens pour une consultation dentaire.', 'vɛ̃', NULL),
  ('gen_a1_030', NULL, 'consulation dentaire', '牙科检查', 'n.f.', 'A1', 'Je viens pour une consultation dentaire.', 'kɔ̃sultaʃjon dɑ̃tɛʁ', NULL),
  ('gen_a1_030', NULL, 'Comment', '怎样，如何', 'adv.', 'A1', 'Comment ça va, votre bouche ?', 'kɔ̃ ʁə', NULL),
  ('gen_a1_030', NULL, 'votre', '你的', 'pron.', 'A1', 'Comment ça va, votre bouche ?', 'vɔtʁ', NULL),
  ('gen_a1_030', NULL, 'bouche', '嘴巴', 'n.f.', 'A1', 'Comment ça va, votre bouche ?', 'bɔʃ', NULL),
  ('gen_a1_030', NULL, 'douleur', '疼痛', 'n.f.', 'A1', 'J''ai une douleur dans une de mes dents.', 'dəylɛʁ', NULL),
  ('gen_a1_030', NULL, 'dent', '牙齿', 'n.f.', 'A1', 'J''ai une douleur dans une de mes dents.', 'dɑ̃', NULL),
  ('gen_a1_032', NULL, 'fruits', '水果', 'n.m.', 'A1', 'Je mange beaucoup de fruits.', 'fʁw', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_032', NULL, 'légumes', '蔬菜', 'n.m.', 'A1', 'Je mange beaucoup de légumes.', 'lɛɡum', NULL),
  ('gen_a1_032', NULL, 'bois', '喝', 'v.', 'A1', 'Je bois un verre d''eau.', 'bwa', NULL),
  ('gen_a1_032', NULL, 'eau', '水', 'n.f.', 'A1', 'Je bois beaucoup d''eau.', 'o', NULL),
  ('gen_a1_032', NULL, 'essaie', '尝试', 'v.', 'A1', 'Je essaie de ne pas manger trop de sucre.', 'esaj', NULL),
  ('gen_a1_033', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour !', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_033', NULL, 'Je', '我', 'pron.', 'A1', 'Je m''appelle Zhang San.', 'ʒe', NULL),
  ('gen_a1_033', NULL, 'm''appelle', '名叫', 'v.', 'A1', 'Je m''appelle Zhang San.', 'mɑ pɛl', NULL),
  ('gen_a1_033', NULL, 'Zhang San', '张三', 'n.m.', 'A1', 'Je m''appelle Zhang San.', 'ʒɑŋ sɑ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_033', NULL, 'étudiant', '学生', 'n.m.', 'A1', 'Je suis étudiant.', 'ɛtyudjɑ̃', NULL),
  ('gen_a1_033', NULL, 'vais', '将，会', 'v.', 'A1', 'Je vais commencer à travailler après mes études.', 'vɛ', NULL),
  ('gen_a1_033', NULL, 'commencer', '开始', 'v.', 'A1', 'Je vais commencer à travailler après mes études.', 'kɔ̃.sɛ̃.dʁə', NULL),
  ('gen_a1_033', NULL, 'travailler', '工作', 'v.', 'A1', 'Je vais commencer à travailler après mes études.', 'travajɛ', NULL),
  ('gen_a1_034', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour !', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_034', NULL, 'je m''appelle', '我叫', 'v.', 'A1', 'Je m''appelle Liu.', 'ʒe mɑ̃ pel', NULL),
  ('gen_a1_034', NULL, 'entretien', '面试', 'n.m.', 'A1', 'un entretien d''embauche', 'ɑ̃.tʁe.nɛ', NULL),
  ('gen_a1_034', NULL, 'excité', '兴奋的', 'adj.', 'A1', 'Je suis très excité.', 'ɛksitɛ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_034', NULL, 'opportunité', '机会', 'n.f.', 'A1', 'cette opportunité', 'ɔ.pɔʁ.tu.ni.te', NULL),
  ('gen_a1_034', NULL, 'équipe', '团队', 'n.f.', 'A1', 'votre équipe', 'ɛ.kip', NULL),
  ('gen_a1_035', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour, madame.', 'bɔ̃ʁ ʒu', NULL),
  ('gen_a1_035', NULL, 'madame', '女士', 'n.f.', 'A1', 'Bonjour, madame.', 'madm', NULL),
  ('gen_a1_035', NULL, 'voudrais', '想要', 'v.', 'A1', 'Je voudrais prendre une journée de congé.', 'vudʁwa', NULL),
  ('gen_a1_035', NULL, 'prendre', '拿，取，请', 'v.', 'A1', 'Je voudrais prendre une journée de congé.', 'pʁɛ̃dʁ', NULL),
  ('gen_a1_035', NULL, 'journée', '天', 'n.f.', 'A1', 'Je voudrais prendre une journée de congé.', 'ʒurnɛ', NULL),
  ('gen_a1_035', NULL, 'de', '的', 'prép.', 'A1', 'Je voudrais prendre une journée de congé.', 'də', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a1_035', NULL, 'congé', '假', 'm.', 'A1', 'Je voudrais prendre une journée de congé.', 'kɔ̃ʒe', NULL),
  ('gen_a1_035', NULL, 'Est-ce', '这是', 'pron.', 'A1', 'Est-ce que c''est possible ?', 'ɛst sɛ', NULL),
  ('gen_a1_035', NULL, 'possible', '可能的', 'adj.', 'A1', 'Est-ce que c''est possible ?', 'pɔsibl', NULL),
  ('gen_a1_006', NULL, 'beau', '好', 'adj.', 'A1', 'Il fait beau.', 'bɔ', NULL),
  ('gen_a1_012', NULL, 'vais', '去', 'v.', 'A1', 'Je vais à l''aéroport demain.', 'vɛ', NULL),
  ('gen_a1_020', NULL, 'librairie', '书店', 'n.f.', 'A1', 'Je vais à la librairie.', 'libreʁi', NULL),
  ('gen_a1_020', NULL, 'acheter', '买', 'v.t.', 'A1', 'Je vais acheter un livre.', 'a.ʃe', NULL),
  ('gen_a2_001', NULL, 'Bonjour', '你好', 'int.', 'A1', 'Bonjour ! Il est déjà 7 heures.', 'bo.njo', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_001', NULL, 'Il est', '是，……点', 'v.pr.', 'A1', 'Il est déjà 7 heures.', 'il ɛ', NULL),
  ('gen_a2_001', NULL, 'trop tôt', '太早了', 'adj.', 'A2', 'Il est encore trop tôt.', 'trop to', NULL),
  ('gen_a2_001', NULL, 'tu dois', '你必须', 'v.pr.', 'A2', 'Mais tu dois aller à l''école aujourd''hui.', 'ty do', NULL),
  ('gen_a2_001', NULL, 'aller', '去，到……去', 'v.', 'A2', 'Mais tu dois aller à l''école aujourd''hui.', 'a.lɛ', NULL),
  ('gen_a2_001', NULL, 'aujourd''hui', '今天', 'adv.', 'A2', 'Mais tu dois aller à l''école aujourd''hui.', 'o.dju', NULL),
  ('gen_a2_001', NULL, 'tout de suite', '立刻，马上', 'adv.', 'A2', 'D''accord, je me lève tout de suite.', 'tu də swɛt', NULL),
  ('gen_a2_002', 1, 'supermarché', '超市', 'n.m.', 'A2', 'Je vais au supermarché.', 'sɥɛr.mɑʁʃe', NULL),
  ('gen_a2_002', 2, 'produits', '产品', 'n.m.', 'A2', 'Je vois beaucoup de produits.', 'pʀɔdyt', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_002', 3, 'pain', '面包', 'n.m.', 'A2', 'Je prends du pain.', 'pɛn', NULL),
  ('gen_a2_002', 3, 'lait', '牛奶', 'n.m.', 'A2', 'Je prends du lait.', 'lɛ', NULL),
  ('gen_a2_002', 3, 'fruits', '水果', 'n.m.', 'A2', 'Je prends des fruits.', 'fʁy', NULL),
  ('gen_a2_002', 4, 'carte bleue', '银行卡', 'n.f.', 'A2', 'Je paye avec ma carte bleue.', 'kaʁt blɛ', NULL),
  ('gen_a2_002', 5, 'facile', '简单', 'adj.', 'A2', 'C''est facile.', 'fasil', NULL),
  ('gen_a2_003', 1, 'une baguette', '一根法棍', 'n.f.', 'A2', 'Je voudrais une baguette, s''il vous plaît.', 'yn ba.ɡɛt', NULL),
  ('gen_a2_003', 1, 's''il vous plaît', '请，拜托', 'loc.', 'A1', 'Je voudrais une baguette, s''il vous plaît.', 'sil vu plɛ', NULL),
  ('gen_a2_003', 2, 'chaude', '热的', 'adj.', 'A2', 'Vous la voulez chaude ?', 'ʃod', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_003', 3, 'un pain complet', '一个全麦面包', 'n.m.', 'A2', 'Et un pain complet aussi.', 'œ̃ pɑ̃ kɔ̃.plɛ', NULL),
  ('gen_a2_003', 4, 'euros', '欧元', 'n.m.', 'A2', 'Ça fait trois euros cinquante.', 'ø.ʁo', NULL),
  ('gen_a2_003', 5, 'la carte', '银行卡，卡', 'n.f.', 'A2', 'Vous acceptez la carte ?', 'la kaʁt', NULL),
  ('gen_a2_003', 5, 'bonne journée', '祝你有美好的一天', 'loc.', 'A2', 'Merci et bonne journée !', 'bɔn ʒuʁ.ne', NULL),
  ('gen_a2_006', 1, 'beau', '好的', 'adj.', 'A2', 'Il fait beau aujourd''hui.', 'bo', NULL),
  ('gen_a2_006', 1, 'ciel', '天空', 'm.', 'A2', 'Le ciel est bleu.', 'sjɛl', NULL),
  ('gen_a2_006', 1, 'soleil', '太阳', 'm.', 'A2', 'Le soleil brille.', 'sɔlɛl', NULL),
  ('gen_a2_006', 2, 'frais', '凉的', 'adj.', 'A2', 'Il fait un peu frais.', 'fʁɑ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_006', 3, 'manteau', '大衣', 'm.', 'A2', 'Je vais mettre un manteau.', 'mɑ̃.tɔ', NULL),
  ('gen_a2_006', 4, 'promener', '散步', 'v.', 'A2', 'C''est une belle journée pour se promener.', 'pʁɔ.mɛ.ne', NULL),
  ('gen_a2_008', 1, 'prendre un rendez-vous', '预约', 'v.pr.', 'A2', 'Je voudrais prendre un rendez-vous pour une coupe de cheveux.', 'prɛ.nɛ ʁɛnde.vu', NULL),
  ('gen_a2_008', 1, 'coupe de cheveux', '理发，剪发', 'n.f.', 'A2', 'Je voudrais prendre un rendez-vous pour une coupe de cheveux.', 'ku.p də ʃə.vɛʁ', NULL),
  ('gen_a2_008', 3, 'demain après-midi', '明天下午', 'adv.', 'A2', 'Je pensais à demain après-midi.', 'də.mɛn apʁɛ.mɛdi', NULL),
  ('gen_a2_008', 3, 'possible', '可能的', 'adj.', 'A2', 'Est-ce possible ?', 'pɔ.sɔ.bl', NULL),
  ('gen_a2_008', 5, 'parfait', '完美的，太好了', 'adj.', 'A2', 'Parfait. Merci beaucoup.', 'paʁ.fɛ', NULL),
  ('gen_a2_008', 5, 'merci beaucoup', '非常感谢', 'intj.', 'A2', 'Parfait. Merci beaucoup.', 'mɛʁsi mɔ.bɑ.ku', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_010', NULL, 'métro', '地铁', 'n.m.', 'A2', 'Je vais au travail en métro tous les jours.', 'me.tʁo', NULL),
  ('gen_a2_010', NULL, 'rapide', '快的', 'adj.', 'A2', 'Le métro est rapide et pratique.', 'ʁapid', NULL),
  ('gen_a2_010', NULL, 'pratique', '实用的', 'adj.', 'A2', 'Le métro est rapide et pratique.', 'prati.k', NULL),
  ('gen_a2_010', NULL, 'prendre', '乘坐', 'v.', 'A2', 'Je prends le métro pour aller au travail.', 'pʁɛ̃dʁ', NULL),
  ('gen_a2_010', NULL, 'gens', '人', 'n.m.', 'A2', 'Il y a beaucoup de gens dans le métro le matin.', 'ʒɑ̃', NULL),
  ('gen_a2_010', NULL, 'retard', '迟到', 'n.m.', 'A2', 'Je suis toujours en retard le matin.', 'ʁe.taʁ', NULL),
  ('gen_a2_011', NULL, 'acheter', '买', 'v.', 'A2', 'J''aimerais acheter un billet de train', 'a.ʃe', NULL),
  ('gen_a2_011', NULL, 'billet', '票', 'm.', 'A2', 'un billet de train', 'bi.le', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_011', NULL, 'disponibilités', '可用性，空位', 'f.pl.', 'A2', 'Je vais vérifier les disponibilités', 'dis.pɔ.ni.bilit.e', NULL),
  ('gen_a2_011', NULL, 'aller-retour', '往返', 'adj.', 'A2', 'un billet aller-retour', 'a.lɛʁe.tuʁ', NULL),
  ('gen_a2_011', NULL, 'soixante-dix', '七十', 'num.', 'A2', 'Le prix est de soixante-dix euros', 'swɑ̃t.dɛʁ', NULL),
  ('gen_a2_011', NULL, 'payer', '支付', 'v.', 'A2', 'Puis-je payer par carte bancaire ?', 'pe', NULL),
  ('gen_a2_012', 1, 'billet d''avion', '机票', 'n.m.', 'A2', 'Je voudrais un billet d''avion pour Paris, s''il vous plaît.', 'bije də va.wɛ̃', NULL),
  ('gen_a2_012', 1, 'Paris', '巴黎', 'n.m.', 'A2', 'Pour Paris, s''il vous plaît.', 'paʁi', NULL),
  ('gen_a2_012', 3, 'demain', '明天', 'adv.', 'A2', 'Demain, le 15 août.', 'də.mɛn', NULL),
  ('gen_a2_012', 4, 'nom', '名字', 'n.m.', 'A2', 'Et votre nom, madame ?', 'nɔm', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_012', 5, 'carte d''embarquement', '登机牌', 'n.f.', 'A2', 'Voici votre billet et votre carte d''embarquement.', 'kaʁt də ɛmbaʁ.kɛ̃', NULL),
  ('gen_a2_012', 6, 'bon voyage', '祝您旅途愉快', 'loc.', 'A2', 'Bon voyage !', 'bɔ̃ vɔ.ʒɛʒ', NULL),
  ('gen_a2_013', NULL, 'une course', '打车，行程', 'n.f.', 'A2', 'Bonjour, je voudrais une course, s''il vous plaît.', 'yn kɔʁs', NULL),
  ('gen_a2_013', NULL, 'où', '哪里', 'adv.', 'A2', 'D''accord, où allez-vous ?', 'u', NULL),
  ('gen_a2_013', NULL, 'l''aéroport', '机场', 'n.m.', 'A2', 'Je vais à l''aéroport.', 'le ɛʁ.o.pɔʁ', NULL),
  ('gen_a2_013', NULL, 'pouvez-vous', '你能', 'v.pr.', 'A2', 'Pouvez-vous me conduire là-bas ?', 'pʊv.vɛ.tr', NULL),
  ('gen_a2_013', NULL, 'combien', '多少', 'adv.', 'A2', 'Combien coûte la course ?', 'kɔ̃.bɛ̃', NULL),
  ('gen_a2_013', NULL, 'euros', '欧元', 'n.m.', 'A2', 'C''est vingt euros, s''il vous plaît.', 'ø.ʁo', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_013', NULL, 'bonne route', '祝您旅途愉快', 'loc.', 'A2', 'Merci, bonne route !', 'bɔn ʁut', NULL),
  ('gen_b1_001', 1, 'Bonjour', '你好', 'interj.', 'A1', 'Bonjour, c''est bien de te voir ce matin.', 'boʁ.njo', NULL),
  ('gen_b1_001', 2, 'réveiller', '醒来', 'v.', 'B1', 'Je me réveille tout juste.', 'ʁev.elje', NULL),
  ('gen_b1_001', 3, 'sommeil', '睡眠', 'n.m.', 'B1', 'Tu as fait un bon sommeil ?', 'sɔ.mɛl', NULL),
  ('gen_b1_001', 4, 'dormi', '睡过，睡过觉', 'v.p.p.', 'B1', 'Oui, j''ai bien dormi.', 'dɔʁmi', NULL),
  ('gen_b1_001', 5, 'aujourd''hui', '今天', 'adv.', 'B1', 'Et toi, comment tu te sens aujourd''hui ?', 'o.dju.no', NULL),
  ('gen_b1_003', 1, 'acheter', '买，购买', 'v.', 'B1', 'Je viens acheter du pain.', 'a.ʃe.te', NULL),
  ('gen_b1_003', 3, 'baguette', '法棍', 'n.f.', 'B1', 'Je voudrais une baguette.', 'ba.ɡet', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_003', 3, 'complet', '全麦的，全份的', 'adj.', 'B1', 'Je voudrais du pain complet.', 'kɔ̃.plɛ', NULL),
  ('gen_b1_003', 4, 'chercher', '寻找，查找', 'v.', 'B1', 'Je vais chercher la baguette.', 'ʃɛʃeʁ', NULL),
  ('gen_b1_003', 5, 'merci', '谢谢，多谢', 'int.', 'B1', 'Merci. Je vais la chercher pour vous.', 'mɛʁ.si', NULL),
  ('gen_b1_004', NULL, 'voilà', '有一段时间了', 'adv.', 'B1', 'Voilà un moment que je ne vous ai pas vu.', 'vwa.lɔ', NULL),
  ('gen_b1_004', NULL, 'campagne', '乡村', 'n.f.', 'B1', 'Je suis allé en vacances à la campagne.', 'kãp.ãʒ', NULL),
  ('gen_b1_004', NULL, 'décorer', '装饰', 'v.', 'B1', 'C''est pour décorer ma maison.', 'de.kɔʁe', NULL),
  ('gen_b1_004', NULL, 'jardin', '花园', 'n.m.', 'B1', 'Vous avez des fleurs dans votre jardin.', 'ʒaʁ.dɛ̃', NULL),
  ('gen_b1_004', NULL, 'maison', '房子', 'n.f.', 'B1', 'C''est pour décorer ma maison.', 'ma.zɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_005', 1, 'plan', '计划', 'n.m.', 'B1', 'Je cherche un plan pour ce week-end.', 'plɑ̃', NULL),
  ('gen_b1_005', 3, 'visiter', '参观', 'v.', 'B1', 'Je voudrais visiter un musée.', 'vi.sti.re', NULL),
  ('gen_b1_005', 4, 'musée', '博物馆', 'n.m.', 'B1', 'Il y a un musée d''art moderne à Paris.', 'my.se', NULL),
  ('gen_b1_005', 5, 'libre', '有空', 'adj.', 'B1', 'Je suis libre ce samedi après-midi.', 'li.bʁe', NULL),
  ('gen_b1_005', 7, 'parfait', '完美的，极好的', 'adj.', 'B1', 'Parfait, on va y aller ensemble.', 'paʁ.fɛʁ', NULL),
  ('gen_b1_006', NULL, 'ciel', '天空', 'n.m.', 'B1', 'Le ciel est bleu.', 'sja', NULL),
  ('gen_b1_006', NULL, 'soleil', '太阳', 'n.m.', 'B1', 'Le soleil brille.', 'sɔlɛl', NULL),
  ('gen_b1_006', NULL, 'frais', '凉爽的', 'adj.', 'B1', 'Il fait un peu frais.', 'fʁɛ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_006', NULL, 'chaud', '热的', 'adj.', 'B1', 'Il va bientôt faire chaud.', 'ʃo', NULL),
  ('gen_b1_006', NULL, 'oiseaux', '鸟儿', 'n.m.pl.', 'B1', 'Les oiseaux chantent.', 'ɔ扎', NULL),
  ('gen_b1_006', NULL, 'fleurs', '花儿', 'n.f.pl.', 'B1', 'Les fleurs commencent à fleurir.', 'flœʁ', NULL),
  ('gen_b1_006', NULL, 'promener', '散步', 'v.', 'B1', 'C''est une belle journée pour se promener.', 'pʁɔmɛnɛ', NULL),
  ('gen_b1_007', 1, 'emprunter', '借', 'v.', 'B1', 'Je voulais emprunter ton livre.', 'ɛm.pry.tʁe', NULL),
  ('gen_b1_007', 2, 'abîmé', '破旧的', 'adj.', 'B1', 'Il est un peu abîmé.', 'abije', NULL),
  ('gen_b1_007', 3, 'nettoyer', '擦干净', 'v.', 'B1', 'Je vais le nettoyer.', 'ne.twɛʁ', NULL),
  ('gen_b1_007', 4, 'rendre', '归还', 'v.', 'B1', 'Quand peux-tu me le rendre ?', 'ʁe.nɖɛʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_007', 6, 'génial', '太好了', 'adj.', 'B1', 'Merci, c''est génial.', 'ʒe.njal', NULL),
  ('gen_b1_008', 1, 'rendez-vous', '约会，预约', 'n.m.', 'B1', 'Je voudrais prendre un rendez-vous.', 'ʁɛnde.vw', NULL),
  ('gen_b1_008', 1, 'coupe de cheveux', '剪发，理发', 'n.f.', 'B1', 'Pour une coupe de cheveux.', 'ku.p də ʃə.vɛʁ', NULL),
  ('gen_b1_008', 2, 'aider', '帮助', 'v.', 'B1', 'Je peux vous aider.', 'ɛ.de', NULL),
  ('gen_b1_008', 3, 'venir', '来，到达', 'v.', 'B1', 'Quand voulez-vous venir ?', 'vɛ.ne', NULL),
  ('gen_b1_008', 5, 'parfait', '完美的，太好了', 'adj.', 'B1', 'Parfait, je vous note pour 15h00.', 'paʁ.fɛː', NULL),
  ('gen_b1_008', 6, 'gentil', '友好的，亲切的', 'adj.', 'B1', 'C''est très gentil.', 'ʒɛ̃.ti', NULL),
  ('gen_b1_008', 7, 'confirmation', '确认', 'n.f.', 'B1', 'Je vous appelle pour confirmation demain matin.', 'kɔ̃.fɛʁ.ma.sjɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_008', 8, 'd''accord', '好的，同意', 'int.', 'B1', 'D''accord, je vous attends.', 'dɑ̃.kɔʁ', NULL),
  ('gen_b1_010', 1, 'métro', '地铁', 'n.m.', 'B1', 'Je vais au travail en métro chaque matin.', 'me.tro', NULL),
  ('gen_b1_010', 2, 'station', '地铁站', 'n.f.', 'B1', 'J''arrive à la station et je m''attends à la ligne 1.', 'stasjɔ̃', NULL),
  ('gen_b1_010', 3, 'retard', '延误，晚点', 'n.m.', 'B1', 'Je montais dans le train, mais il y avait un retard.', 're.taʁ', NULL),
  ('gen_b1_010', 4, 'entreprise', '公司，企业', 'n.f.', 'B1', 'Je suis allé à l''entreprise ce soir.', 'ɑ̃.tʀə.pʁɛs', NULL),
  ('gen_b1_010', 5, 'pratique', '方便的，实用的', 'adj.', 'B1', 'Le métro est pratique et rapide.', 'pʀatik', NULL),
  ('gen_b1_011', 1, 'acheter', '购买', 'v.', 'B1', 'Je voudrais acheter un billet de train.', 'a.ʃe.te', NULL),
  ('gen_b1_011', 1, 'billet', '票', 'm.', 'B1', 'Un billet de train.', 'bi.le', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_011', 2, 'disponibilités', '空位', 'f.pl.', 'B1', 'Il y a encore des places disponibles.', 'dis.pɔ.ni.bil.i.te', NULL),
  ('gen_b1_011', 4, 'préfère', '更喜欢', 'v.', 'B1', 'Je préfère le train à 14h00.', 'prefe.re', NULL),
  ('gen_b1_011', 4, 'heure', '时间', 'f.', 'B1', 'Quelle heure est-ce que vous préférez ?', 'ɛʁ', NULL),
  ('gen_b1_011', 4, 'train', '火车', 'm.', 'B1', 'Le train à 14h00.', 'tʀɛn', NULL),
  ('gen_b1_011', 6, 'prendre', '取，拿，买', 'v.', 'B1', 'Je vais vous prendre un billet.', 'pʁɛ̃.te', NULL),
  ('gen_b1_012', 1, 'enregistrer', '办理登机手续', 'v.', 'B1', 'Je suis ici pour enregistrer mon vol.', 'an.eg.re.sje', NULL),
  ('gen_b1_012', 2, 'formulaire', '表格', 'n.m.', 'B1', 'Vous devez d''abord remplir ce formulaire.', 'fo.rma.i.ʁ', NULL),
  ('gen_b1_012', 3, 'passeport', '护照', 'n.m.', 'B1', 'Voici mon passeport.', 'pas.spoʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_012', 3, 'carte d''identité', '身份证', 'n.f.', 'B1', 'Et ma carte d''identité.', 'kaʁt d.iden.tit', NULL),
  ('gen_b1_012', 4, 'vérifie', '检查', 'v.', 'B1', 'Je vérifie.', 've.ʁi.fje', NULL),
  ('gen_b1_012', 4, 'vol', '航班', 'n.m.', 'B1', 'Votre vol est prévu pour demain.', 'vol', NULL),
  ('gen_b1_012', 5, 'recommande', '建议', 'v.', 'B1', 'Je vous recommande de prendre un repas léger.', 're.kon.da.ʒ', NULL),
  ('gen_b1_012', 5, 'repas léger', '轻食', 'n.m.', 'B1', 'Prenez un repas léger avant de monter à bord.', 're.pɑʁ le.ʒeʁ', NULL),
  ('gen_b2_003', NULL, 'conseils', '建议', 'n.m.', 'B2', 'Pouvez-vous me donner des conseils sur les pains?', 'kɔ̃.sej', NULL),
  ('gen_b2_003', NULL, 'pains', '面包', 'n.m.pl.', 'B2', 'Nous avons plusieurs types de pains.', 'pɛn', NULL),
  ('gen_b2_003', NULL, 'complet', '全麦的', 'adj.', 'B2', 'Le pain complet.', 'kɔ̃.plɛ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_003', NULL, 'campagne', '乡村', 'n.f.', 'B2', 'Le pain de campagne.', 'kã.pɑ̃.ʒ', NULL),
  ('gen_b2_003', NULL, 'fibres', '纤维', 'n.f.pl.', 'B2', 'Le pain complet est riche en fibres.', 'fi.ʁ', NULL),
  ('gen_b2_003', NULL, 'nutriments', '营养素', 'n.m.pl.', 'B2', 'Le pain complet est riche en nutriments.', 'nyトリ', NULL),
  ('gen_b2_003', NULL, 'santé', '健康', 'n.f.', 'B2', 'C''est bon pour la santé.', 'sɑ̃.tɛ', NULL),
  ('gen_b2_003', NULL, 'baguette', '法棍', 'n.f.', 'B2', 'Je vais prendre une baguette de pain complet.', 'bɑ̃.ɡɛt', NULL),
  ('gen_b2_003', NULL, 'euros', '欧元', 'n.m.pl.', 'B2', 'La baguette de pain complet coûte 5 euros.', 'ɛʁ.o', NULL),
  ('gen_b2_006', NULL, 'beau', '好的，美丽的', 'adj.', 'B2', 'Hier, il faisait très beau.', 'bo', NULL),
  ('gen_b2_006', NULL, 'promenade', '散步', 'n.f.', 'B2', 'Je suis allé faire une promenade en ville.', 'pʁɔ.mɑ̃.daʒ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_006', NULL, 'parc', '公园', 'n.m.', 'B2', 'Je suis allé au parc.', 'pɑʁ.k', NULL),
  ('gen_b2_006', NULL, 'football', '足球', 'n.m.', 'B2', 'Certains jouaient au football.', 'fut.bɔl', NULL),
  ('gen_b2_006', NULL, 'tennis', '网球', 'n.m.', 'B2', 'D''autres jouaient au tennis.', 'tɛ.nis', NULL),
  ('gen_b2_006', NULL, 'paresseux', '懒洋洋的', 'adj.', 'B2', 'Il y avait des paresseux.', 'pɑʁ.ɛ.se', NULL),
  ('gen_b2_006', NULL, 'magnifique', '美好的', 'adj.', 'B2', 'J''ai passé une journée magnifique.', 'maɡ.ni.fik', NULL),
  ('gen_b2_008', 1, 'rendez-vous', '预约', 'n.m.', 'B2', 'Je voudrais prendre un rendez-vous.', 'ʁɛnde.vw', NULL),
  ('gen_b2_008', 1, 'coupe', '理发', 'n.f.', 'B2', 'Une coupe de cheveux.', 'ku.p', NULL),
  ('gen_b2_008', 2, 'incroyable', '难以置信的，极好的', 'adj.', 'B2', 'Je trouve votre travail incroyable.', 'ɛ̃.kru.rabl', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_008', 3, 'horaires', '营业时间', 'n.m.', 'B2', 'Les horaires de votre salon.', 'ɔ.ʁɛʁ', NULL),
  ('gen_b2_008', 4, 'emploi du temps', '工作时间表', 'n.m.', 'B2', 'Un créneau qui correspond à mon emploi du temps.', 'ɛ̃.plwi də.tɑ̃', NULL),
  ('gen_b2_008', 6, 'confirmé', '确认', 'v.t.', 'B2', 'Je vous appelle bientôt pour confirmé le rendez-vous.', 'kɔ̃.fɛʁ.mɛ', NULL),
  ('gen_b2_009', NULL, 'gare centrale', '中央车站', 'n.f.', 'B2', 'Où se trouve la gare centrale ?', 'ɡaʁ sɛ̃.tʁal', NULL),
  ('gen_b2_009', NULL, 'nouveau', '新的，新手', 'adj.', 'B2', 'Je suis nouveau dans cette ville.', 'nu.vɛ', NULL),
  ('gen_b2_009', NULL, 'indication', '指示，说明', 'n.f.', 'B2', 'Je vais suivre votre indication.', 'ɛ.ndi.kasjɔ̃', NULL),
  ('gen_b2_009', NULL, 'reconnaissant', '感激的，感谢的', 'adj.', 'B2', 'Je vous serais reconnaissant.', 'ʁe.kɔ̃.na.sɑ̃t', NULL),
  ('gen_b2_009', NULL, 'restaurant', '餐厅', 'n.m.', 'B2', 'Un conseil pour le restaurant près de la gare.', 'ʁes.toʁ.ɑ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_009', NULL, 'conseil', '建议，忠告', 'm.', 'B2', 'Un conseil pour le restaurant près de la gare.', 'kɔ̃.syj', NULL),
  ('gen_b2_009', NULL, 'près de', '在...附近', 'prep.', 'B2', 'Un restaurant près de la gare.', 'pre', NULL),
  ('gen_b2_010', 1, 'prendre', '乘坐', 'v.', 'B2', 'Je décide de prendre le métro.', 'pʁe.ɳdʁe', NULL),
  ('gen_b2_010', 1, 'rendre', '到达', 'v.', 'B2', 'Je me rendre à mon travail.', 'ʁe.nɑʁ.de', NULL),
  ('gen_b2_010', 2, 'vérifier', '检查', 'v.', 'B2', 'Je vérifie mon billet.', 'vɛʁ.ifi.ʁ', NULL),
  ('gen_b2_010', 3, 'direction', '方向', 'n.f.', 'B2', 'Je choisis ma direction.', 'dɛʁ.ɛk.ʃɔ̃', NULL),
  ('gen_b2_010', 4, 'voyageur', '乘客', 'n.m.', 'B2', 'Les voyageurs sont nombreux.', 'vwa.ʒo.ʁ', NULL),
  ('gen_b2_010', 4, 'place', '座位', 'n.f.', 'B2', 'Je trouve une place assise.', 'plas', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_010', 5, 'regarder', '看', 'v.', 'B2', 'Je regarde mon téléphone.', 'ʁe.ɡaʁ.dʁ', NULL),
  ('gen_b2_010', 6, 'destination', '目的地', 'n.f.', 'B2', 'Je sors du métro à ma destination.', 'desti.na.sjɔ̃', NULL),
  ('gen_b2_010', 6, 'pied', '步行', 'n.m.', 'B2', 'Je continue à pied.', 'pi.e', NULL),
  ('gen_b2_011', NULL, 'billet', '票', 'n.m.', 'B2', 'Acheter un billet de train.', 'bi.lɛ', NULL),
  ('gen_b2_011', NULL, 'disponibilités', '可用性', 'n.f.', 'B2', 'Vérifier les disponibilités.', 'dis.pɔ.ni.bil.i.te', NULL),
  ('gen_b2_011', NULL, 'TGV', '高速列车', 'n.m.', 'B2', 'Préférer le TGV.', 'Tɡv', NULL),
  ('gen_b2_011', NULL, 'réserver', '预订', 'v.', 'B2', 'Réserver un billet.', 'ʁe.zə.ve', NULL),
  ('gen_b2_011', NULL, 'aujourd''hui', '今天', 'adv.', 'B2', 'C''est tout pour aujourd''hui.', 'o.tʁu.da', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_012', NULL, 'aéroport', '机场', 'n.m.', 'B2', 'Je suis à l''aéroport.', 'ɛ.ro.ɔ̃.pɔʁ', NULL),
  ('gen_b2_012', NULL, 'vol', '航班', 'n.m.', 'B2', 'Prendre mon vol pour Paris.', 'vɔl', NULL),
  ('gen_b2_012', NULL, 'enregistrement', '登记，值机', 'n.m.', 'B2', 'Guichet d''enregistrement.', 'an.ʁe.gis.tʁɛmɑ̃', NULL),
  ('gen_b2_012', NULL, 'billet', '票', 'n.m.', 'B2', 'Billet d''avion.', 'bije', NULL),
  ('gen_b2_012', NULL, 'sécurité', '安检', 'n.f.', 'B2', 'Passer le contrôle de bagages à la sécurité.', 'sɛ.ky.ʁi.tɛ', NULL),
  ('gen_b2_012', NULL, 'difficulté', '困难', 'n.f.', 'B2', 'Monter dans l''avion sans difficulté.', 'dif.ik.ɛ.tɛ', NULL),
  ('gen_b2_012', NULL, 'siège', '座位', 'n.m.', 'B2', 'Assis dans mon siège.', 'ʒiːʒ', NULL),
  ('gen_b2_012', NULL, 'préparer', '准备', 'v.', 'B2', 'Je prépare mon vol.', 'prɛ.pɛ.re', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_012', NULL, 'impatient', '迫不及待的', 'adj.', 'B2', 'Je suis impatient de voir Paris.', 'ʁɛ.pɑ̃.pa.ʁt', NULL),
  ('gen_a2_005', NULL, 'plans', '计划', 'n.m.', 'A2', 'Bonjour, tu as des plans pour ce week-end ?', 'plɑ̃', NULL),
  ('gen_a2_005', NULL, 'plage', '海滩', 'n.f.', 'A2', 'Oui, je vais à la plage avec mes amis.', 'plɑʒ', NULL),
  ('gen_a2_005', NULL, 'cinéma', '电影院', 'n.m.', 'A2', 'Je vais au cinéma pour voir un film d''action.', 'sini.mɛ', NULL),
  ('gen_a2_005', NULL, 'film d''action', '动作片', 'n.m.', 'A2', 'Je vais au cinéma pour voir un film d''action.', 'fim da.sjɔ̃', NULL),
  ('gen_a2_009', 1, 'la gare', '火车站', 'n.f.', 'A2', 'Où se trouve la gare ?', 'la ɡaʁ', NULL),
  ('gen_a2_009', 2, 'désolée', '很抱歉', 'adv.', 'A2', 'Je ne sais pas, désolée.', 'de.zɔ.lɛ', NULL),
  ('gen_a2_009', 3, 'rue principale', '主街', 'n.f.', 'A2', 'Peut-être dans la rue principale ?', 'ʁy prin.sipal', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_009', 4, 'tout droit', '一直往前走', 'adv.', 'A2', 'Allez tout droit.', 'tu dʁwa', NULL),
  ('gen_a2_009', 5, 'bonne route', '祝您旅途愉快', 'loc.', 'A2', 'Merci, bonne route !', 'bɔn ʁut', NULL),
  ('gen_b1_002', NULL, 'supermarché', '超市', 'n.m.', 'B1', 'Je suis allé à la supermarché.', 'sɥə.pɛʁ.maʃe', NULL),
  ('gen_b1_002', NULL, 'alimentaires', '食品', 'adj.', 'B1', 'Je cherchais des produits alimentaires.', 'al.me.na.ʁ', NULL),
  ('gen_b1_002', NULL, 'légumes', '蔬菜', 'n.m.pl.', 'B1', 'J''ai pris des légumes.', 'le.ɡøm', NULL),
  ('gen_b1_002', NULL, 'hygiène', '卫生', 'n.f.', 'B1', 'Des produits d''hygiène personnelle.', 'i.ʒi.ne', NULL),
  ('gen_b1_002', NULL, 'bancaire', '银行的，与银行有关的', 'adj.', 'B1', 'Avec ma carte bancaire.', 'ba.nka.ʁ', NULL),
  ('gen_b1_002', NULL, 'problème', '问题，困难', 'n.m.', 'B1', 'Sans problème.', 'pʁɔ.bly.mɛ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_009', 1, 'cherche', '寻找', 'v.', 'B1', 'Je cherche la gare.', 'ʃɛʁtʃ', NULL),
  ('gen_b1_009', 1, 'gare', '火车站', 'n.f.', 'B1', 'Je cherche la gare.', 'ɡaʁ', NULL),
  ('gen_b1_009', 1, 'Pouvez-vous', '您能', 'pron.', 'B1', 'Pouvez-vous me dire comment y aller ?', 'pυv.z.v', NULL),
  ('gen_b1_009', 1, 'comment', '如何，怎样', 'adv.', 'B1', 'Pouvez-vous me dire comment y aller ?', 'kɔ̃.mɑ̃', NULL),
  ('gen_b1_009', 2, 'descendez', '下车', 'v.', 'B1', 'Descendez à la station de métro.', 'dɛ.sɑ̃.d', NULL),
  ('gen_b1_009', 2, 'station', '车站', 'n.f.', 'B1', 'La station de métro.', 'stas.jɔ̃', NULL),
  ('gen_b1_009', 4, 'école', '学校', 'n.f.', 'B1', 'Elle est juste à côté de l''école.', 'ɛ.kɔl', NULL),
  ('gen_b1_013', 1, 'un taxi', '出租车', 'n.m.', 'B1', 'Je veux un taxi pour l''aéroport.', 'o taʃi', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_013', 1, 'l''aéroport', '机场', 'n.m.', 'B1', 'Je vais à l''aéroport.', 'lɛʁo.pɔʁ', NULL),
  ('gen_b1_013', 2, 'chercher', '接，找', 'v.', 'B1', 'Je viens vous chercher.', 'ʃerʃe', NULL),
  ('gen_b1_013', 3, 'bagages', '行李', 'n.m.', 'B1', 'Je vais préparer mes bagages.', 'ba.ɡaʒ', NULL),
  ('gen_b1_013', 5, 'prévoir', '预计，计划', 'v.', 'B1', 'Je prévois d''arriver dans une heure environ.', 'pre.vwa', NULL),
  ('gen_b1_015', 1, 'changer', '换乘', 'v.', 'B1', 'Je voudrais savoir comment je peux changer de ligne.', 'ʃ.ʒɑ̃ʁ', NULL),
  ('gen_b1_015', 2, 'ligne', '线路', 'n.f.', 'B1', 'Vous devez descendre à la station suivante.', 'liɡ.n', NULL),
  ('gen_b1_015', 2, 'descendre', '下车', 'v.', 'B1', 'Vous devez descendre à la station suivante.', 'dɛ.sɑ̃.deʁ', NULL),
  ('gen_b1_015', 2, 'station', '车站', 'n.f.', 'B1', 'Vous devez descendre à la station suivante.', 'stas.jɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b1_015', 3, 'prochain', '下一', 'adj.', 'B1', 'Quand est-ce que le prochain bus arrive ?', 'prɔ.kan', NULL),
  ('gen_b1_015', 3, 'arriver', '到达', 'v.', 'B1', 'Il arrive dans environ cinq minutes.', 'a.ʁi.vɛʁ', NULL),
  ('gen_b1_015', 3, 'environ', '大约', 'adv.', 'B1', 'Il arrive dans environ cinq minutes.', 'ɑ̃.vɛʁ.nɔ̃', NULL),
  ('gen_b1_015', 5, 'information', '信息', 'n.f.', 'B1', 'Merci pour l''information.', 'inf.ɔʁ.masjɔ̃', NULL),
  ('gen_b2_001', 2, 'fatigue', '疲劳', 'adj.', 'B2', 'Je suis très fatigue.', 'fa.ti.ɡ', NULL),
  ('gen_b2_001', 2, 'sommeil', '睡眠', 'm.', 'B2', 'J''ai beaucoup dormi hier soir.', 'sɔ.mɛl', NULL),
  ('gen_b2_001', 3, 'léger', '轻微的，轻的', 'adj.', 'B2', 'Tu as dû avoir un sommeil léger.', 'le.ʒe', NULL),
  ('gen_b2_001', 5, 'sport', '运动', 'm.', 'B2', 'Tu devrais peut-être faire plus de sport.', 'spɔʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_001', 6, 'idée', '主意，想法', 'f.', 'B2', 'C''est une bonne idee.', 'id.e', NULL),
  ('gen_b2_004', NULL, 'Bonjour', '你好', 'int.', 'B2', 'Bonjour, madame Tanguy, comment ça va ?', 'bɔ̃.ʁo', NULL),
  ('gen_b2_004', NULL, 'madame', '女士', 'n.f.', 'B2', 'Bonjour, madame Tanguy', 'mad.mad', NULL),
  ('gen_b2_004', NULL, 'comment', '怎么样', 'interj.', 'B2', 'Comment ça va ?', 'kɔ̃.mɑ̃', NULL),
  ('gen_b2_004', NULL, 'ça va', '你好吗', 'phr.', 'B2', 'Je suis très bien, merci, et vous ?', 'sɑ vɑ', NULL),
  ('gen_b2_004', NULL, 'week-end', '周末', 'n.m.', 'B2', 'Vous avez passé un bon week-end ?', 'ʁɛk.ɛ̃', NULL),
  ('gen_b2_004', NULL, 'musée', '博物馆', 'n.m.', 'B2', 'J''ai visité un musée', 'my.se', NULL),
  ('gen_b2_004', NULL, 'famille', '家庭', 'n.f.', 'B2', 'C''est toujours agréable de passer du temps en famille', 'fa.mil', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_007', NULL, 'prêter', '借出', 'v.', 'B2', 'Je peux te prêter mon livre.', 'pʁe.tʁe', NULL),
  ('gen_b2_007', NULL, 'ami', '朋友', 'm.', 'B2', 'Mon ami', 'a.mi', NULL),
  ('gen_b2_007', NULL, 'autre', '另一个', 'adj.', 'B2', 'Un autre livre', 'a.tʁu', NULL),
  ('gen_b2_007', NULL, 'sujet', '主题，科目', 'm.', 'B2', 'Le cours de français', 'sju.bɛ', NULL),
  ('gen_b2_007', NULL, 'comprendre', '理解，明白', 'v.', 'B2', 'Je comprends', 'kɔ̃.prende', NULL),
  ('gen_b2_007', NULL, 'emprunter', '借入', 'v.', 'B2', 'Je vais emprunter un livre', 'ɑ̃.pre.nte', NULL),
  ('gen_b2_007', NULL, 'résolu', '解决，决定', 'adj.', 'B2', 'Ça est résolu', 'ʁe.zɔ.lu', NULL),
  ('gen_b2_015', 1, 'station de métro', '地铁站', 'n.f.', 'B2', 'La station de métro la plus proche', 'stas.jɔ̃ də me.tʁo', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_015', 2, 'station de bus', '公交站', 'n.f.', 'B2', 'Deux stations de bus', 'stas.jɔ̃ də by.s', NULL),
  ('gen_b2_015', 3, 'ligne', '线路', 'n.f.', 'B2', 'La ligne 4', 'li.ɡ', NULL),
  ('gen_b2_015', 3, 'bibliothèque', '图书馆', 'n.f.', 'B2', 'Elle passe devant la bibliothèque', 'biblio.tɛk', NULL),
  ('gen_b2_015', 5, 'direction', '方向', 'n.f.', 'B2', 'En direction de la gare', 'ɛʁ.ki.zjɔ̃', NULL),
  ('gen_b2_015', 7, 'utile', '有用的', 'adj.', 'B2', 'C''est très utile', 'ytil', NULL),
  ('gen_a2_007', NULL, 'emprunter', '借', 'v.', 'A2', 'Je pourrais emprunter ton livre, s''il te plaît ?', 'ɛm.pʁyn', NULL),
  ('gen_a2_007', NULL, 'ton livre', '你的书', 'n.m.', 'A2', 'Je pourrais emprunter ton livre, s''il te plaît ?', 'tɔ̃ livʁ', NULL),
  ('gen_a2_007', NULL, 'd''où', '从哪里', 'adv.', 'A2', 'D''où vient ce livre ?', 'dɔ̃', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_007', NULL, 'cadeau', '礼物', 'n.m.', 'A2', 'C''est un cadeau de ma grand-mère.', 'kado', NULL),
  ('gen_a2_007', NULL, 'grand-mère', '奶奶', 'n.f.', 'A2', 'C''est un cadeau de ma grand-mère.', 'ɡʁɑ̃.mɛʁ', NULL),
  ('gen_a2_007', NULL, 'sympa', '好，棒，酷', 'adj.', 'A2', 'Oh, c''est sympa. Merci encore !', 'sɛ̃.pa', NULL),
  ('gen_a2_007', NULL, 'encore', '再次，还', 'adv.', 'A2', 'Oh, c''est sympa. Merci encore !', 'ɑ̃.kɔʁ', NULL),
  ('gen_b2_002', 1, 'courses', '购物', 'n.f.', 'B2', 'Je vais faire mes courses.', 'kɔʁ.s', NULL),
  ('gen_b2_002', 2, 'caisse', '收银台', 'n.f.', 'B2', 'Je suis déjà à la caisse.', 'ka.s', NULL),
  ('gen_b2_002', 3, 'numéro de carte', '卡号', 'n.m.', 'B2', 'Le caissier me demande mon numéro de carte.', 'nø.mɛʁ də kaʁt', NULL),
  ('gen_b2_002', 4, 'scanner', '扫描', 'v.', 'B2', 'Il commence à scanner mes produits.', 'skɑ̃.neʁ', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_002', 5, 'produits', '商品', 'n.m.', 'B2', 'Il y a du pain, du lait, des fruits et des légumes.', 'pʁo.ʒit', NULL),
  ('gen_b2_002', 6, 'bancaire', '银行的', 'adj.', 'B2', 'Je paye avec ma carte bancaire.', 'bɑ̃.ka.ʁ', NULL),
  ('gen_b2_002', 7, 'sac à dos', '背包', 'n.m.', 'B2', 'Je vais chercher mon sac à dos.', 'sak a do', NULL),
  ('gen_a2_004', NULL, 'Bonjour', '你好', 'int.', 'A2', 'Bonjour, madame.', 'bɔ̃ʁo', NULL),
  ('gen_a2_004', NULL, 'madame', '女士', 'n.f.', 'A2', 'Bonjour, madame.', 'madm', NULL),
  ('gen_a2_004', NULL, 'Comment ça va ?', '你好吗？', 'int.', 'A2', 'Comment ça va ?', 'kɔ̃.mɑ̃ ʁa vɑ', NULL),
  ('gen_a2_004', NULL, 'Très bien', '很好', 'adv.', 'A2', 'Très bien, merci.', 'tʁes bɛn', NULL),
  ('gen_a2_004', NULL, 'Pas mal', '还不错', 'adv.', 'A2', 'Pas mal, merci.', 'pɑs mal', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_a2_004', NULL, 'bientôt', '马上', 'adv.', 'A2', 'Je vais bientôt retourner à la maison.', 'bɛ̃.swa', NULL),
  ('gen_a2_004', NULL, 'retourner', '回家', 'v.', 'A2', 'Je vais bientôt retourner à la maison.', 'ʁə.tuʁ.ne', NULL),
  ('gen_a2_004', NULL, 'Bonne soirée', '祝您晚上好', 'int.', 'A2', 'Bonne soirée, madame.', 'bɔ̃ ʒwɛʁ', NULL),
  ('gen_a2_015', 1, 'bus', '公交车', 'n.m.', 'A2', 'Où est le bus pour Paris ?', 'by', NULL),
  ('gen_a2_015', 2, 'désolée', '抱歉', 'adj.', 'A2', 'Je suis désolée, je ne connais pas.', 'de.zɔ.lɛ', NULL),
  ('gen_a2_015', 2, 'demander', '问，请求', 'v.', 'A2', 'Essayez de demander à quelqu''un.', 'dɛ.mɑ̃.de', NULL),
  ('gen_a2_015', 3, 'Merci', '谢谢', 'intj.', 'A2', 'Merci. Je vais voir si quelqu''un peut m''aider.', 'meʁsi', NULL),
  ('gen_a2_015', 4, 'aider', '帮助', 'v.', 'A2', 'Je vous remercie de votre aide.', 'ɑ.ɛ.de', NULL)
ON CONFLICT (text_id, word) DO NOTHING;

INSERT INTO public.input_words (text_id, line_seq, word, meaning, pos, cefr_level, example, pronunciation, word_card_id)
VALUES
  ('gen_b2_013', NULL, 'taxi', '出租车', 'n.m.', 'B2', 'Je voudrais un taxi pour l''aéroport.', 'taksi', NULL),
  ('gen_b2_013', NULL, 'aéroport', '机场', 'n.m.', 'B2', 'Pour l''aéroport.', 'ɛʁ.o.pɔʁ', NULL),
  ('gen_b2_013', NULL, 'coûte', '花费', 'v.', 'B2', 'Il coûte environ 30 euros.', 'ku', NULL),
  ('gen_b2_013', NULL, 'euros', '欧元', 'n.m.', 'B2', 'Il coûte environ 30 euros.', 'ɛʁ.o', NULL),
  ('gen_b2_013', NULL, 'payer', '支付', 'v.', 'B2', 'Je vais payer par carte.', 'pe', NULL),
  ('gen_b2_013', NULL, 'reçu', '收据', 'n.m.', 'B2', 'Je vous prépare le reçu.', 'ʁe.sø', NULL)
ON CONFLICT (text_id, word) DO NOTHING;
