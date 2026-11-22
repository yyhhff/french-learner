// views/pron.js：词归一化 pronKey / normIpa / 规则索引 / 进度记账 纯逻辑测试（TASK-0099）。
// buildPronIndex / applyPronProgressItem 会写 state.pron（进程内存态）——
// node:test 每文件独立进程，文件内各用例自备数据，互不依赖执行顺序。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  PRON_GROUP_ORDER, PRON_SKIP_TOKENS, PRON_STAGE_LABEL,
  applyPronProgressItem, buildPronIndex, findRulesForCard, normIpa, pronKey,
  pronBadgeHTML, pronFocusLabel, pronLearnedTotal, pronStageOf, pronTotalRules
} from '../js/views/pron.js';
import { state } from '../js/store.js'; // pron.js 内部使用的同一 state 实例
import { scoreBar } from '../js/views/pron_coach.js';

/* ---------- pronKey：词归一化（小写 + œ→oe + 去重音 + 去省文符 + trim） ---------- */

test('pronKey: 大小写与重音归一（maison/Maison/École 命中同一键）', () => {
  assert.equal(pronKey('Maison'), 'maison');
  assert.equal(pronKey('ÉCOLE'), 'ecole');
  assert.equal(pronKey('À Ô Û Ç'), 'a o u c');
});

test('pronKey: œ→oe 与省文符三种写法都剥掉', () => {
  assert.equal(pronKey('Cœur'), 'coeur');
  assert.equal(pronKey('SŒUR'), 'soeur');
  assert.equal(pronKey("aujourd'hui"), 'aujourdhui');
  assert.equal(pronKey('aujourd’hui'), 'aujourdhui'); // 弯引号
  assert.equal(pronKey('aujourd`hui'), 'aujourdhui'); // 反引号
});

test('pronKey: 空值与首尾空白', () => {
  assert.equal(pronKey(null), '');
  assert.equal(pronKey(undefined), '');
  assert.equal(pronKey(''), '');
  assert.equal(pronKey('  la gare  '), 'la gare');
});

/* ---------- normIpa：IPA 归一化（去斜杠/音节点/长短符/重音符） ---------- */

test('normIpa: 去斜杠与音节点，只留音素序列', () => {
  assert.equal(normIpa('/bɔnʒuʁ/'), 'bɔnʒuʁ');
  assert.equal(normIpa('bɔ.ɲi'), 'bɔɲi');
});

test('normIpa: 去重音符与长短符', () => {
  assert.equal(normIpa('əˈlɛvː'), 'əlɛv');
  assert.equal(normIpa('aː:b'), 'ab');
});

test('normIpa: 空值兜底', () => {
  assert.equal(normIpa(null), '');
  assert.equal(normIpa(''), '');
});

/* ---------- pronFocusLabel：按钮展示音节（focus 优先，patterns 兜底） ---------- */

test('pronFocusLabel: focus 字符串优先并 trim', () => {
  assert.equal(pronFocusLabel({ focus: 'ai' }), 'ai');
  assert.equal(pronFocusLabel({ focus: '  eau  ' }), 'eau');
  assert.equal(pronFocusLabel({ focus: '   ', patterns: ['^ai$'] }), 'ai'); // focus 全空白 → 落到 patterns
});

test('pronFocusLabel: patterns 去锚定符后用 / 连接（锚定符约定：^ 词首写在头、$ 词尾写在尾）', () => {
  assert.equal(pronFocusLabel({ patterns: ['^ai', 'oir$'] }), 'ai / oir');
  assert.equal(pronFocusLabel({ patterns: ['^ai$'] }), 'ai');
  // 现状固化：锚定符写错位置（如 '$oir'，$ 不在尾部）不会被清理，会原样进展示文案——防御性显示，不做纠正
  assert.equal(pronFocusLabel({ patterns: ['$oir'] }), '$oir');
});

test('pronFocusLabel: 非字符串 pattern 被过滤；无可用内容 → 空串；null → 空串', () => {
  assert.equal(pronFocusLabel({ patterns: ['x', 42, '   '] }), 'x');
  assert.equal(pronFocusLabel({ patterns: [] }), '');
  assert.equal(pronFocusLabel({}), '');
  assert.equal(pronFocusLabel(null), '');
});

/* ---------- buildPronIndex + findRulesForCard：三索引 + 匹配优先级 ---------- */

// 文件内共享夹具：例词精确索引 r1；锚定 pattern r2/r4（约定：^ 词首 / 词尾 $，与
// data/input/pronunciation_rules.json 真实数据一致，如 er$ / ^h / ^je$）；子串 pattern r3；
// 含元字符 pattern rb（经转义后编译为字面量正则）
const DETAILS = [
  { id: 'r1', examples: [{ word_fr: 'Cœur', phonetic: '/kœʁ/' }, { word_fr: 'sœur', phonetic: '/sœʁ/' }] },
  { id: 'r2', patterns: ['^ai', 'oir$'] },
  { id: 'r3', patterns: ['gare'] },
  { id: 'r4', patterns: ['^é$'] },
  { id: 'rb', patterns: ['[unclosed'] } // 元字符会被转义成字面量，不会编译失败（见对应用例）
];

function freshIndex() { buildPronIndex(DETAILS); }

test('findRulesForCard: 未建索引（detailsLoaded=false）→ 一律空数组', () => {
  state.pron.detailsLoaded = false;
  assert.deepEqual(findRulesForCard('cœur'), []);
});

test('findRulesForCard: 例词精确匹配（归一化后命中，大小写/重音无关）', () => {
  freshIndex();
  assert.deepEqual(findRulesForCard('cœur'), ['r1']);
  assert.deepEqual(findRulesForCard('CŒUR'), ['r1']);
  assert.deepEqual(findRulesForCard('soeur'), ['r1']);
});

test('findRulesForCard: 同一规则多个例词只登记一次；同词多 token 去重', () => {
  freshIndex();
  assert.deepEqual(findRulesForCard('cœur sœur'), ['r1']);
  assert.deepEqual(findRulesForCard('cœur cœur'), ['r1']);
});

test('findRulesForCard: 词头/词尾锚定（^ai 命中 aimer 不命中 maison；oir$ 命中 soir）', () => {
  freshIndex();
  assert.deepEqual(findRulesForCard('aimer'), ['r2']);
  assert.deepEqual(findRulesForCard('soir'), ['r2']);
  assert.deepEqual(findRulesForCard('maison'), []); // '^ai' 带词头锚，普通子串不算
});

test('findRulesForCard: 全词锚 ^é$ 只命中孤词 é，不命中 école', () => {
  freshIndex();
  assert.deepEqual(findRulesForCard('é'), ['r4']);
  assert.deepEqual(findRulesForCard('école'), []);
});

test('findRulesForCard: 普通子串 pattern（gare）+ 功能词跳过', () => {
  freshIndex();
  assert.deepEqual(findRulesForCard('gare'), ['r3']);
  assert.deepEqual(findRulesForCard('la gare'), ['r3']); // 'le/la' 在 SKIP 表，跳过只留 gare
  assert.deepEqual(findRulesForCard('la'), []);          // 纯功能词 → 空
});

test('findRulesForCard: pattern 元字符先转义 → 「坏 pattern」必编译为字面量正则，匹配不抛异常', () => {
  // 现状固化：'[unclosed' 经转义成为 /\[unclosed/i（匹配字面量子串），catch 兜底实际不可达；
  // 好处是任何 pattern 都不会让索引构建崩掉，副作用是写错的 pattern 会安静地变成字面量匹配。
  freshIndex();
  const ids = state.pron.patternRules.map(p => p.ruleId);
  assert.ok(ids.includes('rb'));
  assert.deepEqual(findRulesForCard('[unclosed'), ['rb']); // 字面量命中
  assert.doesNotThrow(() => findRulesForCard('unclosed'));
  assert.deepEqual(findRulesForCard('unclosed'), []);      // 不带 '[' 不命中（是转义字面量，不是子串正则）
});

test('buildPronIndex: IPA 词典首例词优先（pronKey 键 → 归一化音素）', () => {
  freshIndex();
  assert.equal(state.pron.ipaMap.get('coeur'), 'kœʁ');
  assert.equal(state.pron.ipaMap.get('soeur'), 'sœʁ');
});

test('buildPronIndex: detailsLoaded 置位 + 空/坏详情安全跳过', () => {
  buildPronIndex([null, { /* 无 id */ }, DETAILS[0]]);
  assert.equal(state.pron.detailsLoaded, true);
  assert.deepEqual([...state.pron.ruleById.keys()], ['r1']);
  buildPronIndex([]); // 空列表 → 清空索引但仍置位
  assert.equal(state.pron.detailsLoaded, true);
  assert.equal(state.pron.ruleById.size, 0);
  freshIndex(); // 恢复，供后续用例使用
});

/* ---------- 进度记账：applyPronProgressItem / pronStageOf / pronBadgeHTML ---------- */

test('applyPronProgressItem: progress 为空时自建骨架，item 缺 rule_id 被忽略', () => {
  state.pron.progress = null;
  applyPronProgressItem(null);
  applyPronProgressItem({ stage: 'seen' });
  assert.equal(state.pron.progress, null); // 两次非法输入都不建骨架
  applyPronProgressItem({ rule_id: 'r1', stage: 'seen' });
  assert.deepEqual(state.pron.progress.items, [{ rule_id: 'r1', stage: 'seen' }]);
  assert.equal(state.pron.progress.seen_count, 1);
  assert.equal(state.pron.progress.learned_total, 0); // seen 不计入已学
});

test('applyPronProgressItem: 同 rule_id 二次上报是替换不是追加；计数重算', () => {
  state.pron.progress = null;
  applyPronProgressItem({ rule_id: 'r1', stage: 'seen' });
  applyPronProgressItem({ rule_id: 'r2', stage: 'learned' });
  applyPronProgressItem({ rule_id: 'r1', stage: 'confident', self_assessed: true }); // 替换
  const p = state.pron.progress;
  assert.equal(p.items.length, 2);
  assert.equal(p.seen_count, 0);
  assert.equal(p.learned_count, 1);
  assert.equal(p.confident_count, 1);
  assert.equal(p.learned_total, 2); // 已学 = learned + confident
});

test('pronStageOf / pronBadgeHTML: 有进度 vs 无进度', () => {
  state.pron.progress = { items: [{ rule_id: 'r1', stage: 'learned' }] };
  assert.equal(pronStageOf('r1'), 'learned');
  assert.equal(pronStageOf('zzz'), null);
  assert.ok(pronBadgeHTML('r1').includes('pron-badge learned'));
  assert.ok(pronBadgeHTML('r1').includes('已学会'));
  assert.ok(pronBadgeHTML('zzz').includes('pron-badge none'));
  assert.ok(pronBadgeHTML('zzz').includes('未见过'));
});

/* ---------- 计数口径：pronLearnedTotal / pronTotalRules ---------- */

test('pronLearnedTotal: 无进度 → 0；服务端 learned_total 权威优先', () => {
  state.pron.progress = null;
  assert.equal(pronLearnedTotal(), 0);
  state.pron.progress = { learned_total: 7, learned_count: 2, confident_count: 2 };
  assert.equal(pronLearnedTotal(), 7); // 不用本地 2+2=4 覆盖服务端
});

test('pronLearnedTotal: learned_total 缺失/非法 → learned+confident 兜底', () => {
  state.pron.progress = { learned_count: 3, confident_count: 2 };
  assert.equal(pronLearnedTotal(), 5);
  state.pron.progress = { learned_total: 'x', learned_count: 1, confident_count: 1 };
  assert.equal(pronLearnedTotal(), 2);
});

test('pronTotalRules: summaries 优先 → progress.total_rules 次之 → 兜底 39', () => {
  state.pron.summaries = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
  state.pron.progress = { total_rules: 99 };
  assert.equal(pronTotalRules(), 3);
  state.pron.summaries = [];
  assert.equal(pronTotalRules(), 99);
  state.pron.progress = null;
  assert.equal(pronTotalRules(), 39);
  state.pron.summaries = [{ id: 'a' }]; // 恢复无害态
});

/* ---------- 常量契约 ---------- */

test('PRON 常量: 分组序 8 组唯一；SKIP 表含冠词/功能词；阶段标签三档', () => {
  assert.equal(new Set(PRON_GROUP_ORDER).size, PRON_GROUP_ORDER.length);
  assert.ok(PRON_GROUP_ORDER[0] === '字母表与读音概念');
  for (const w of ['le', 'la', 'les', 'un', 'une', 'des']) assert.ok(PRON_SKIP_TOKENS.has(w));
  assert.deepEqual(Object.keys(PRON_STAGE_LABEL).sort(), ['confident', 'learned', 'seen']);
});

/* ---------- pron_coach.scoreBar：纯 HTML 进度条 ---------- */

test('scoreBar: 阈值三档 80/55 + null 输出空串', () => {
  assert.ok(scoreBar('流利度', 90).includes('high') && scoreBar('流利度', 90).includes('width:90%'));
  assert.ok(scoreBar('x', 80).includes('high'));
  assert.ok(scoreBar('x', 55).includes('mid'));
  assert.ok(scoreBar('x', 54).includes('low'));
  assert.equal(scoreBar('x', null), '');
});
