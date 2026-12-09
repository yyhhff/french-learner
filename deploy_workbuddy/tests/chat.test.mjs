// views/chat.js：词形清理 / 连读检测 / 离线兜底对话 纯逻辑测试（TASK-0099）。
// HTML 生成函数为纯字符串拼装；依赖 state 的用例自行注入并在收尾还原。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  cleanToken, chatLinkBtnHTML, detailFromFallback, detectLinkingPairs,
  fallbackChat, messageHTML, sceneCards, sentenceTokensHTML, wordTokensHTML
} from '../js/views/chat.js';
import { state } from '../js/store.js'; // chat.js 内部使用的同一 state 实例

/* ---------- cleanToken：只去首尾标点，保留词内省文符/连字符 ---------- */

test('cleanToken: 首尾标点剥掉，内部字母数字保留', () => {
  assert.equal(cleanToken('bonjour!'), 'bonjour');
  assert.equal(cleanToken('"les mots"'), 'les mots');   // 内部空格保留
  assert.equal(cleanToken('—42—'), '42');
  assert.equal(cleanToken('…Bonjour,'), 'Bonjour');
});

test('cleanToken: 词内省文符/连字符保留（aujourd\'hui、rendez-vous）', () => {
  assert.equal(cleanToken("aujourd'hui,"), "aujourd'hui");
  assert.equal(cleanToken('(rendez-vous)'), 'rendez-vous');
});

test('cleanToken: 纯标点/空值 → 空串', () => {
  assert.equal(cleanToken('...!'), '');
  assert.equal(cleanToken(''), '');
  assert.equal(cleanToken(null), '');
});

/* ---------- detectLinkingPairs：连读/联诵启发式（从宽提示，不判错） ---------- */

test('detectLinkingPairs: 末辅音 s/x/t/z/n/p/f + 元音起头 → liaison', () => {
  assert.deepEqual(detectLinkingPairs('les amis'),
    [{ i: 0, a: 'les', b: 'amis', type: 'liaison' }]);
  assert.equal(detectLinkingPairs('vous avez')[0].type, 'liaison');
  assert.equal(detectLinkingPairs('très école')[0].type, 'liaison'); // é 算元音起头
  assert.equal(detectLinkingPairs('vous huit')[0].type, 'liaison');  // 哑音 h 算元音起头
});

test('detectLinkingPairs: 末辅音 r/l + 元音起头 → enchainement', () => {
  assert.deepEqual(detectLinkingPairs('pour acheter'),
    [{ i: 0, a: 'pour', b: 'acheter', type: 'enchainement' }]);
  assert.equal(detectLinkingPairs('super ami')[0].type, 'enchainement');
});

test('detectLinkingPairs: 首尾标点被清理后再判（vous, avez 仍命中）', () => {
  const pairs = detectLinkingPairs('vous, avez !');
  assert.equal(pairs.length, 1);
  assert.equal(pairs[0].a, 'vous');
});

test('detectLinkingPairs: 无连读对 / 空句 / 非字母 token → 空数组', () => {
  assert.deepEqual(detectLinkingPairs('le chat'), []);
  assert.deepEqual(detectLinkingPairs('bonjour'), []); // 单词无相邻对
  assert.deepEqual(detectLinkingPairs(''), []);
  assert.deepEqual(detectLinkingPairs(null), []);
  assert.deepEqual(detectLinkingPairs('123 amis'), []); // 数字 token 不参与
});

/* ---------- wordTokensHTML / sentenceTokensHTML：逐词点击 ---------- */

test('wordTokensHTML: 每词一个 v-tok 挂点，data-word 原样保留', () => {
  const html = wordTokensHTML('bonjour monde');
  assert.ok(html.includes('data-word="bonjour"'));
  assert.ok(html.includes('data-word="monde"'));
  assert.equal(html.split('v-tok').length - 1, 2);
  assert.equal(wordTokensHTML(''), '');
  assert.equal(wordTokensHTML(null), '');
});

test('sentenceTokensHTML: 保留原标点展示；纯标点 token 不包挂点', () => {
  const html = sentenceTokensHTML('Bonjour, le monde !');
  assert.ok(html.includes('data-word="Bonjour"'));   // 点击学清理后的词
  assert.ok(html.includes('>Bonjour,<'));            // 展示原文（含逗号）
  assert.ok(!html.includes('data-word="!"'));        // 纯标点不包
  assert.ok(html.includes('data-word="le"'));
  assert.equal(sentenceTokensHTML('  '), '');
});

/* ---------- fallbackChat：离线规则引擎（RECAST_RULES → 场景句 → 通用句） ---------- */

test('fallbackChat: 命中重述规则 → 温柔改写，recast_of 带原句与解释', () => {
  const r = fallbackChat('cafe', 'je veux un thé');
  assert.equal(r.ai_text, 'Je voudrais un thé');
  assert.equal(r.recast_of, 'je veux un thé');
  assert.ok(r.explanation.length > 4);
  assert.deepEqual(r.new_words, []);
});

test('fallbackChat: 大写/变体输入仍命中（正则 i 标志，大小写无关）', () => {
  const r = fallbackChat('office', 'JE SUIS ALLER au musée');
  assert.equal(r.recast_of, 'JE SUIS ALLER au musée');
  assert.ok(r.ai_text.startsWith('Je suis allé'));
});

test('fallbackChat: 命中场景好句 chip → 用 chip 回应（无 recast）', () => {
  const r = fallbackChat('cafe', 'Je voudrais un croissant.');
  assert.equal(r.ai_text, 'Un croissant ! Bien sûr. Vous en voulez un autre ?');
  assert.equal(r.recast_of, null);
  assert.ok(r._cn && r._cn.length > 0);
});

test('fallbackChat: 全不命中 → 通用接话句兜底', () => {
  const r = fallbackChat('cafe', 'xyz abc');
  assert.equal(r.ai_text, 'Ah, je vois ! Raconte-moi encore un peu.');
  assert.equal(r.recast_of, null);
});

/* ---------- detailFromFallback：离线场景详情（未知 id 温和兜底） ---------- */

test('detailFromFallback: 已知场景 → 开场白已过 normalizeTurn 契约', () => {
  const d = detailFromFallback('street');
  assert.equal(d.id, 'street');
  assert.equal(d.start_dialogue.length, 3);
  for (const t of d.start_dialogue) {
    assert.ok(['user', 'assistant'].includes(t.role));
    assert.equal(t.is_correction, false);
    assert.equal(typeof t.fr, 'string');
  }
});

test('detailFromFallback: 未知 id → 回落第一场景壳，开场白为空数组', () => {
  const d = detailFromFallback('nope');
  assert.equal(d.id, 'cafe');
  assert.deepEqual(d.start_dialogue, []);
});

/* ---------- sceneCards：当前场景词过滤（state 注入） ---------- */

const CARDS_BACKUP = state.cards;
const SCENE_BACKUP = state.currentSceneId;
test.after(() => { state.cards = CARDS_BACKUP; state.currentSceneId = SCENE_BACKUP; });

test('sceneCards: 只返回当前场景的卡（TASK-0034 方案：按 source_scene_id 归位）', () => {
  state.cards = [{ word: 'a', source_scene_id: 'cafe' }, { word: 'b', source_scene_id: 'office' }, { word: 'c', source_scene_id: 'cafe' }];
  state.currentSceneId = 'cafe';
  assert.deepEqual(sceneCards().map(c => c.word), ['a', 'c']);
  state.currentSceneId = 'doctor';
  assert.deepEqual(sceneCards(), []);
});

/* ---------- chatLinkBtnHTML / messageHTML：气泡 HTML ---------- */

const PRON_AVAIL_BACKUP = state.pron.available;
test.after(() => { state.pron.available = PRON_AVAIL_BACKUP; });

test('chatLinkBtnHTML: 规则端点不可用 → 不出连读按钮', () => {
  state.pron.available = false;
  assert.equal(chatLinkBtnHTML('les amis'), '');
});

test('chatLinkBtnHTML: 可用但无连读对 → 不挂按钮；有对 → 挂带原文的按钮', () => {
  state.pron.available = true;
  assert.equal(chatLinkBtnHTML('le chat'), '');
  const html = chatLinkBtnHTML('les amis');
  assert.ok(html.includes('chat-lk-btn'));
  assert.ok(html.includes('data-text="les amis"'));
});

test('messageHTML: 用户轮（含 asr_raw 备注）', () => {
  const html = messageHTML({ role: 'user', fr: 'Je veux un thé', cn: '我想要一个茶', asr_raw: 'je veu un te' });
  assert.ok(html.includes('row user'));
  assert.ok(html.includes('data-text="Je veux un thé"'));
  assert.ok(html.includes('class="cn"'));
  assert.ok(html.includes('原声识别'));
});

test('messageHTML: 重述卡（recast_of 非空）→ recast-card，绝无红叉', () => {
  const html = messageHTML({ role: 'assistant', fr: 'Je voudrais un thé', cn: '', recast_of: 'je veux un thé', explanation: '更礼貌' });
  assert.ok(html.includes('recast-card'));
  assert.ok(html.includes('你说的是：'));
  assert.ok(html.includes('更礼貌'));
  assert.ok(!html.includes('row user'));
});

test('messageHTML: 普通助手轮；缺 cn 时不渲染中文小字', () => {
  const html = messageHTML({ role: 'assistant', fr: 'Très bien !', cn: '' });
  assert.ok(html.includes('row assistant'));
  assert.ok(!html.includes('class="cn"'));
  assert.ok(!html.includes('recast-card'));
});
