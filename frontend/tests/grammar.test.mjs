// views/grammar.js：语法微卡本地复扫与三嵌入 HTML 纯逻辑测试（TASK-0099）。
// patterns 采用「空格包裹词/短语」写法（避开 JS \b 对带重音字符失效），
// findCardsForSentence 内部先 normalizeForScan（小写+标点转空格+压缩+首尾补空格）再匹配。
// state.grammar 由各用例注入，收尾还原。
import test from 'node:test';
import assert from 'node:assert/strict';
import { findCardsForSentence, grammarChipHTML, grammarInlineHTML } from '../js/views/grammar.js';
import { state } from '../js/store.js'; // grammar.js 内部使用的同一 state 实例

const CARDS = [
  { tag_label: '部分冠词', level: 'A1', title: 'du / de la', summary: '吃的东西用部分冠词', patterns: [' du ', ' de la '], examples: [] },
  { tag_label: '缩合冠词', level: 'A2', title: 'à + le = au', summary: 'au 是缩合', patterns: [' au '], examples: [] },
  { tag_label: '坏正则', level: 'A1', title: 'bad card', summary: 'pattern 编译失败应被跳过', patterns: ['[unclosed'], examples: [] }
];

const G_BACKUP = { cards: state.grammar.cards, available: state.grammar.available, bannerDismissed: state.grammar.bannerDismissed };
test.after(() => { Object.assign(state.grammar, G_BACKUP); });

function withCards(available = true) {
  state.grammar.available = available;
  state.grammar.cards = CARDS;
}

test('findCardsForSentence: 空格包裹 pattern 命中（大小写/标点经 normalizeForScan 归一）', () => {
  withCards();
  assert.deepEqual(findCardsForSentence('Je vais DU marché.'), [CARDS[0]]);
  assert.deepEqual(findCardsForSentence('On va au cinéma !'), [CARDS[1]]);
});

test('findCardsForSentence: 未命中 → 空数组', () => {
  withCards();
  assert.deepEqual(findCardsForSentence('Bonjour'), []);
  assert.deepEqual(findCardsForSentence('duolingo'), []); // ' du ' 需空格包裹，duolingo 不算
});

test('findCardsForSentence: 端点不可用（available=false）或卡库未加载（cards=null）→ 静默空数组', () => {
  state.grammar.available = false;
  state.grammar.cards = CARDS;
  assert.deepEqual(findCardsForSentence('du café'), []);
  state.grammar.available = true;
  state.grammar.cards = null;
  assert.deepEqual(findCardsForSentence('du café'), []);
});

test('findCardsForSentence: 坏 pattern 不抛异常、不影响其他卡', () => {
  withCards();
  assert.doesNotThrow(() => findCardsForSentence('[unclosed chose'));
  assert.deepEqual(findCardsForSentence('au revoir'), [CARDS[1]]); // 坏卡在库中不影响正常卡命中
});

test('findCardsForSentence: 空句/纯标点 → 空数组（hay 为单空格时短路）', () => {
  withCards();
  assert.deepEqual(findCardsForSentence(''), []);
  assert.deepEqual(findCardsForSentence('« ! ? »'), []);
});

test('findCardsForSentence: 同卡多 pattern 同时命中只出现一次（按库序天然去重）', () => {
  withCards();
  state.grammar.cards = [{ ...CARDS[0], patterns: [' du ', ' marché '] }];
  const hits = findCardsForSentence('Je vais du marché');
  assert.equal(hits.length, 1);
});

test('findCardsForSentence: 多卡命中按库内顺序返回', () => {
  withCards();
  const hits = findCardsForSentence('du café au lait');
  assert.deepEqual(hits.map(c => c.title), ['du / de la', 'à + le = au']);
});

test('grammarChipHTML: 无命中 → 空串；单命中 tooltip 放规则名；多命中放「等 N 个语法点」', () => {
  withCards();
  assert.equal(grammarChipHTML('Bonjour'), '');
  const one = grammarChipHTML('Je vais du marché');
  assert.ok(one.includes('grammar-chip'));
  assert.ok(one.includes('语法小卡：du / de la'));
  const many = grammarChipHTML('du café au lait');
  assert.ok(many.includes('等 2 个语法点'));
  assert.ok(many.includes('部分冠词')); // hits[0].tag_label
});

test('grammarInlineHTML: gc 为空 / 无 card 字段 → 空串（对话流不打扰）', () => {
  assert.equal(grammarInlineHTML(null), '');
  assert.equal(grammarInlineHTML({}), '');
  assert.equal(grammarInlineHTML({ tag_label: 'x' }), '');
});

test('grammarInlineHTML: 带 card → 完整内联卡；带 tag_label → 有抬头行', () => {
  const gc = {
    tag_label: '部分冠词',
    card: { tag_label: '部分冠词', level: 'A1', title: 'du / de la', summary: '吃的东西用部分冠词', examples: [{ fr: 'du café', cn: '一杯咖啡' }] }
  };
  const html = grammarInlineHTML(gc);
  assert.ok(html.includes('grammar-inline'));
  assert.ok(html.includes('常见的小错误'));
  assert.ok(html.includes('du / de la'));
  assert.ok(html.includes('grammar-ex'));
  const noTag = grammarInlineHTML({ card: gc.card });
  assert.ok(noTag.includes('grammar-card'));
  assert.ok(!noTag.includes('grammar-inline-head')); // 无 tag_label → 无抬头
});
