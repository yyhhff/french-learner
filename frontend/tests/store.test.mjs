// store.js 纯函数与兜底数据契约测试（TASK-0099）。
// 全部为无 DOM 依赖的纯函数 / 常量；import 即用，无需任何桩。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  FALLBACK_DETAILS, FALLBACK_PROFILE, FALLBACK_SCENES, FALLBACK_VOCAB,
  RECAST_RULES, TRY_CHIPS, TODAY, NOW_ISO,
  buildFallbackCards, capitalize, esc, fmtNum, normalizeTurn, state, userTurn
} from '../js/store.js';

/* ---------- esc：HTML 转义 ---------- */

test('esc: 五类特殊字符一次转义', () => {
  assert.equal(esc('a<b>&"\''), 'a&lt;b&gt;&amp;&quot;&#39;');
});

test('esc: 非字符串入参按 String() 归零', () => {
  assert.equal(esc(null), '');
  assert.equal(esc(undefined), '');
  assert.equal(esc(123), '123');
  assert.equal(esc(false), 'false');
});

test('esc: 无特殊字符原样返回（含法语重音与 emoji）', () => {
  assert.equal(esc('école œ ça ☕'), 'école œ ça ☕');
});

/* ---------- fmtNum / capitalize ---------- */

test('fmtNum: 千分位、0 与空值兜底', () => {
  assert.equal(fmtNum(12345), '12,345');
  assert.equal(fmtNum(0), '0');
  assert.equal(fmtNum(null), '0');   // n||0 兜底
  assert.equal(fmtNum('42'), '42');  // 字符串数字走 Number()
});

test('capitalize: 首字母大写与空值', () => {
  assert.equal(capitalize('bonjour'), 'Bonjour');
  assert.equal(capitalize(''), '');
  assert.equal(capitalize(null), '');
  assert.equal(capitalize('éCOLE'), 'ÉCOLE'); // É 已是大写形式
});

/* ---------- normalizeTurn：对话轮字段契约 ---------- */

test('normalizeTurn: 完整字段回填，缺省补 null/false', () => {
  const t = normalizeTurn({ id: 7, role: 'user', fr: 'salut', cn: '你好' });
  assert.deepEqual(t, {
    id: 7, role: 'user', fr: 'salut', cn: '你好',
    recast_of: null, explanation: null, is_correction: false,
    asr_raw: null, created_at: null
  });
});

test('normalizeTurn: 非 user 角色一律归为 assistant（契约：role 只有两种）', () => {
  assert.equal(normalizeTurn({ role: 'system' }).role, 'assistant');
  assert.equal(normalizeTurn({}).role, 'assistant');
});

test('normalizeTurn: is_correction 按布尔强制转换，0/null 归 false', () => {
  assert.equal(normalizeTurn({ is_correction: 1 }).is_correction, true);
  assert.equal(normalizeTurn({ is_correction: 0 }).is_correction, false);
  assert.equal(normalizeTurn({}).is_correction, false);
});

test('normalizeTurn: id/recast_of/created_at 的 0 值不被吞', () => {
  const t = normalizeTurn({ id: 0, recast_of: 0, created_at: 0 });
  assert.equal(t.id, 0);
  assert.equal(t.recast_of, 0);
  assert.equal(t.created_at, 0);
});

/* ---------- userTurn：用户轮 + ASR 原声备注 ---------- */

test('userTurn: 基础用户轮，cn 固定为翻译占位', () => {
  const t = userTurn('Je veux un thé');
  assert.equal(t.role, 'user');
  assert.equal(t.cn, '翻译中…');
  assert.equal(t.id, null);
  assert.equal('asr_raw' in t, false); // 打字输入不带原声字段
});

test('userTurn: 语音修正过（raw 与 fr 不同）→ 记录 asr_raw', () => {
  const t = userTurn('Je suis allé', 'j en suis alle');
  assert.equal(t.asr_raw, 'j en suis alle');
});

test('userTurn: raw 相同（trim 后）/缺失 → 不挂 asr_raw', () => {
  assert.equal('asr_raw' in userTurn('Bonjour', ' Bonjour '), false);
  assert.equal('asr_raw' in userTurn('Bonjour', null), false);
  assert.equal('asr_raw' in userTurn('Bonjour', ''), false);
});

/* ---------- buildFallbackCards：离线兜底生词卡 ---------- */

test('buildFallbackCards: 四场景 × 3 词 = 12 张，id 连续自增', () => {
  const cards = buildFallbackCards();
  assert.equal(cards.length, 12);
  assert.deepEqual(cards.map(c => c.id), Array.from({ length: 12 }, (_, i) => i + 1));
});

test('buildFallbackCards: 字段契约（source_scene_id 归位 + cefr 继承场景）', () => {
  const cards = buildFallbackCards();
  const cafe = cards.filter(c => c.source_scene_id === 'cafe');
  assert.equal(cafe.length, 3);
  assert.equal(cafe[0].word, 'un café');
  assert.equal(cafe[0].cefr_level, 'A2');
  assert.equal(cafe[0].example, null);
  assert.equal(typeof cafe[0].created_at, 'string');
});

/* ---------- 常量契约 ---------- */

test('FALLBACK_SCENES: 4 个场景 id 唯一，与 TRY_CHIPS / FALLBACK_DETAILS / FALLBACK_VOCAB 键对齐', () => {
  const ids = FALLBACK_SCENES.map(s => s.id);
  assert.deepEqual(ids.sort(), ['cafe', 'doctor', 'office', 'street']);
  for (const id of ids) {
    assert.ok(Array.isArray(FALLBACK_DETAILS[id]) && FALLBACK_DETAILS[id].length > 0, `FALLBACK_DETAILS[${id}] 缺失`);
    assert.ok(Array.isArray(TRY_CHIPS[id]) && TRY_CHIPS[id].length > 0, `TRY_CHIPS[${id}] 缺失`);
    assert.ok(Array.isArray(FALLBACK_VOCAB[id]) && FALLBACK_VOCAB[id].length > 0, `FALLBACK_VOCAB[${id}] 缺失`);
  }
});

test('FALLBACK_DETAILS: 对话轮 role 严格取 user / assistant', () => {
  for (const turns of Object.values(FALLBACK_DETAILS)) {
    for (const t of turns) assert.ok(['user', 'assistant'].includes(t.role), `非法 role: ${t.role}`);
  }
});

test('RECAST_RULES: 4 条规则，test/fix/why 三字段齐备且 fix 真正改写', () => {
  assert.equal(RECAST_RULES.length, 4);
  for (const r of RECAST_RULES) {
    assert.ok(r.test instanceof RegExp);
    assert.equal(typeof r.fix, 'function');
    assert.ok(r.why.length > 4);
  }
  assert.equal(RECAST_RULES[0].fix('je veux un thé'), 'Je voudrais un thé');
  assert.equal(RECAST_RULES[1].fix('je suis aller au musée'), 'Je suis allé au musée');
  assert.equal(RECAST_RULES[2].fix('le gare'), 'la gare');
});

test('FALLBACK_PROFILE: stats 全 0 兜底（TASK-0047：不拿假数字冒充）', () => {
  assert.equal(FALLBACK_PROFILE.xp, 0);
  assert.equal(FALLBACK_PROFILE.streak_days, 0);
  for (const v of Object.values(FALLBACK_PROFILE.stats)) assert.equal(v, 0);
});

test('TODAY / NOW_ISO: 日期格式契约', () => {
  assert.match(TODAY, /^\d{4}-\d{2}-\d{2}$/);
  assert.match(NOW_ISO, /^\d{4}-\d{2}-\d{2}T/);
});

test('state: 初始结构契约（离线可用、pron/grammar 子态就绪）', () => {
  assert.equal(state.online, true);
  assert.deepEqual(state.scenes, []);
  assert.equal(state.profile, null);
  assert.equal(state.read.available, true);
  assert.equal(state.pron.detailsLoaded, false);
  assert.ok(state.pron.ruleById instanceof Map);
  assert.ok(state.pron.wordToRules instanceof Map);
  assert.equal(state.grammar.available, true);
  assert.equal(state.grammar.bannerDismissed, false);
});
