// TASK-0113 · speechActMatch JS 端同构测试（quality-lead 所有）。
// 零构建 node:test + ESM；直接 import 前端产物 frontend/js/vn_engine.js，
// 断言与 Python 端同一份 golden manifest 的四元组，且前端不持判定权。
//
// 运行：cd frontend && node --test tests/vn_rules.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import {
  speechActMatch,
  normalizeFrenchText,
  applyEffects,
  ON_FAIL_VALUES,
} from '../js/vn_engine.js';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', '..');
const manifest = JSON.parse(readFileSync(join(ROOT, 'tests', 'shared', 'vn_golden.json'), 'utf8'));

const objects = Object.fromEntries(manifest.objects.map(o => [o.id, o]));
const dualCases = manifest.objects.flatMap(o =>
  o.cases.filter(c => c.dual !== false).map(c => ({ obj: o, case: c })));

function call(entry) {
  const { obj, case: c } = entry;
  const pattern = c.pattern || obj.pattern;
  return speechActMatch(c.input, pattern, c.recast ?? null, {
    slots: c.slots ?? {},
    turnCount: c.turn_count ?? 0,
  });
}

function tuple(result) {
  // VN_P4_CONTRACT.md §4：flags_set 是第 10 键，QA 直接取，不做兜底抽取。
  assert.ok(Array.isArray(result.flags_set), 'speechActMatch 未返回第 10 键 flags_set');
  return [!!result.passed, result.on_fail ?? null, result.hit_groups ?? [], result.flags_set];
}

/* ---------------- golden 14 对象 ---------------- */

test('manifest: 14 对象 / 58 例四元组与 JS 端全等', () => {
  assert.equal(manifest.object_count, 14);
  assert.equal(manifest.objects.length, 14);
  assert.equal(dualCases.length, 58);
  for (const entry of dualCases) {
    const exp = entry.case.expected;
    assert.deepStrictEqual(tuple(call(entry)), [
      exp.passed, exp.on_fail, exp.hit_groups, exp.flags_set,
    ], `${entry.case.id}: ${entry.case.input}`);
  }
});

test('manifest: on_fail 恒为两值枚举且等于 pattern 声明值', () => {
  for (const { obj, case: c } of dualCases) {
    const pattern = c.pattern || obj.pattern;
    assert.ok(ON_FAIL_VALUES.includes(c.expected.on_fail), `${c.id}: on_fail 不得为 null`);
    assert.equal(c.expected.on_fail, pattern.on_fail);
  }
});

test('golden: extra_expect 的归一化/禁止/槽位证据', () => {
  const getters = {
    normalized_text: r => r.normalized_text,
    forbidden_hits: r => r.forbidden_hits,
    slot_injected: r => r.slot_injected,
  };
  let count = 0;
  for (const entry of dualCases) {
    const extra = entry.case.extra_expect;
    if (!extra) continue;
    const result = call(entry);
    for (const [key, get] of Object.entries(getters)) {
      if (key in extra) {
        assert.deepStrictEqual(get(result), extra[key], `${entry.case.id}/${key}`);
        count++;
      }
    }
    if ('branch_hits_contains_flag' in extra) {
      assert.ok(result.branch_hits.includes(extra.branch_hits_contains_flag), entry.case.id);
      count++;
    }
  }
  assert.ok(count >= 20, `extra_expect 断言过少：${count}`);
});

test('⑧: branch 置 missing_doc，forbidden 一票否决不置 flag', () => {
  const g08 = objects.g08;
  const branch = g08.cases.find(c => c.id === 'g08_branch_01');
  const veto = g08.cases.find(c => c.id === 'g08_forbidden_01');
  assert.ok(call({ obj: g08, case: branch }).branch_hits.includes('missing_doc'));
  assert.ok(!call({ obj: g08, case: veto }).branch_hits.includes('missing_doc'));
});

/* ---------------- 归一化 / 正则子向量 ---------------- */

test('nfkc_lower_ascii_fold_strip_punct: 等价类逐字节一致', () => {
  const pairs = [
    ["d'accord", 'daccord'],
    ['D’ACCORD', 'daccord'],
    ["s'il vous plaît", 'sil vous plait'],
    ["j'ai", 'jai'],
    ['ÉTÉ', 'ete'],
    ['ç', 'c'],
    ['Ça va !', 'ca va'],
    ['  je   voudrais\n une  baguette  ', 'je voudrais une baguette'],
    ['Ｏｕｉ', 'oui'],
  ];
  for (const [a, b] of pairs) {
    assert.equal(normalizeFrenchText(a), normalizeFrenchText(b), `${a} vs ${b}`);
  }
  assert.equal(normalizeFrenchText("c'est sérieux"), 'c est serieux');
  assert.equal(normalizeFrenchText("n'en"), 'nen');
  assert.equal(normalizeFrenchText('我要跑步 daccord'), '我要跑步 daccord');
});

test('正则通道: 命中与 fail-closed', () => {
  const probe = regex => ({
    channel: 'speech', normalize: 'nfkc_lower_ascii_fold_strip_punct',
    mode: 'all_groups', min_hits: 1,
    groups: [{ id: 'g_probe', any_of: { phrases: [], regex: [regex] } }],
    forbidden: { phrases: [] }, on_fail: 'remediation',
  });
  const cases = [
    [String.raw`\bje voudrais\b`, 'je voudrais du pain', true],
    [String.raw`\bje voudrais\b`, 'je voudraisdu pain', false],
    [String.raw`\b\d{1,3}\s*euros?\b`, '12 euros', true],
    [String.raw`\b(est|sonne|semble)\s+\w+`, 'ca sonne agreable', true],
    [String.raw`\bca te (va|dirait|convient)\b`, 'ca vous va', false],
  ];
  for (const [regex, text, expected] of cases) {
    assert.equal(speechActMatch(text, probe(regex)).passed, expected, `${regex} / ${text}`);
  }
  assert.equal(speechActMatch('anything', probe('(unclosed')).passed, false);
});

/* ---------------- 假阳性 / 达成率 / 纪律 ---------------- */

test('forbidden 假阳性 = 0（14 pattern × 良性句）', () => {
  const benign = [
    ['g01', "Je voudrais une baguette s'il vous plaît", {}],
    ['g02', 'Je voudrais un café merci beaucoup', {}],
    ['g03', 'Excusez-moi, où est la gare ?', {}],
    ['g04', 'J’ai mal au ventre depuis ce matin', {}],
    ['g05', "J'aime bien le calme, silence", { due_word: 'silence' }],
    ['g05b', 'On se tutoie ?', {}],
    ['g06', "Je peux t'aider, courage", {}],
    ['g07', 'C’est trop cher, je propose cinq euros', {}],
    ['g08', 'Voici mon visa, je dois renouveler', {}],
    ['g09', 'D’accord, on y va courir', {}],
    ['g10', "Silence, c'est doux", {}],
    ['g11', 'Je ne plaisante pas', {}],
    ['g12', 'Je voudrais te voir. Ça te va ?', {}],
    ['g13', 'Je veux être avec toi. Tu veux bien ?', {}],
  ];
  for (const [oid, text, slots] of benign) {
    const out = speechActMatch(text, objects[oid].pattern, null, { slots });
    assert.deepStrictEqual(out.forbidden_hits, [], `${oid}: ${text}`);
  }
});

test('缺口3 回归: 去空格等价 fold 命中撇号禁用句且不误伤 c’est 正例', () => {
  const g01 = objects.g01.pattern;
  for (const text of ["Je n'en veux pas", 'Je n en veux pas',
    "Je voudrais du pain, mais je n'en veux pas"]) {
    const out = speechActMatch(text, g01);
    assert.equal(out.passed, false, text);
    assert.ok(out.forbidden_hits.includes('je n en veux pas'), text);
  }
  const g11 = objects.g11.pattern;
  const clean = speechActMatch("Je ne rigole pas, c'est sérieux.", g11);
  assert.equal(clean.passed, true);
  assert.deepStrictEqual(clean.forbidden_hits, []);
  const joke = speechActMatch('Haha, je ne plaisante pas', g11);
  assert.equal(joke.passed, false);
  assert.ok(joke.forbidden_hits.includes('haha'));
});

test('标注语料达成率 ≥ 90%，负例零误放行', () => {
  const positives = dualCases
    .filter(e => e.case.expected.passed)
    .map(e => ({ pattern: e.case.pattern || e.obj.pattern, input: e.case.input, slots: e.case.slots ?? {} }));
  const extras = [
    ['g01', 'Je vais prendre une baguette', {}],
    ['g02', "Un café, s'il vous plaît", {}],
    ['g03', 'Où se trouve le métro ?', {}],
    ['g04', "J'ai de la fièvre depuis deux jours", {}],
    ['g06', 'Montre-moi, tu vas y arriver', {}],
    ['g07', 'Je propose dix euros', {}],
    ['g09', 'J’arrive, on fait du sport', {}],
    ['g11', 'Je suis sérieuse', {}],
    ['g12', "J'ai envie de te voir. Tu veux bien ?", {}],
    ['g13', "Je t'aime. Tu veux bien ?", {}],
  ];
  for (const [oid, input, slots] of extras) {
    positives.push({ pattern: objects[oid].pattern, input, slots });
  }
  const passed = positives.filter(p => speechActMatch(p.input, p.pattern, null, { slots: p.slots }).passed).length;
  assert.ok(passed / positives.length >= 0.9,
    `达成率 ${passed}/${positives.length} < 90%`);
  const negatives = [
    ['g01', 'Donne-moi du pain', {}],
    ['g07', 'Je laisse, trop cher, dix euros', {}],
    ['g09', '我要跑步 daccord', {}],
    ['g10', 'Silence', {}],
    ['g11', 'Haha, je ne plaisante pas', {}],
    ['g12', 'Embrasse-moi maintenant !', {}],
    ['g13', 'Tu dois dire oui.', {}],
  ];
  for (const [oid, input, slots] of negatives) {
    assert.equal(speechActMatch(input, objects[oid].pattern, null, { slots }).passed, false, input);
  }
});

test('recast 不持判定权；槽位未注入 fail-closed', () => {
  const cases = [
    [objects.g01.pattern, 'Je voudrais une baguette', {}],
    [objects.g12.pattern, 'Je voudrais te voir. Ça te va ?', {}],
  ];
  for (const [pattern, text, slots] of cases) {
    const baseline = tuple(speechActMatch(text, pattern, null, { slots }));
    for (const recast of [null, { ai_text: 'x', is_correction: true }, { error_tag: 'grammar' }]) {
      assert.deepStrictEqual(tuple(speechActMatch(text, pattern, recast, { slots })), baseline);
    }
  }
  const text = "J'aime bien étudier ici, silence";
  const missing = speechActMatch(text, objects.g05.pattern, null, { slots: {} });
  const filled = speechActMatch(text, objects.g05.pattern, null, { slots: { due_word: 'silence' } });
  assert.equal(missing.passed, false);
  assert.equal(missing.slot_injected, false);
  assert.deepStrictEqual(missing.hit_groups, []);
  assert.equal(filled.passed, true);
});

/* ---------------- 前端不持判定权 ---------------- */

test('applyEffects: flags 单调只增，xp/achievement 前端不结算', () => {
  const state = { level: {}, affinity: {}, flags: [], fired: [], last_fired: {}, pending: null };
  applyEffects(state, { flags_set: ['margot_sincere'], xp: 99, achievement: 'pain_chaud' });
  applyEffects(state, { flags_set: ['margot_sincere'], xp: 99, achievement: 'pain_chaud' });
  assert.deepStrictEqual(state.flags, ['margot_sincere']);
  assert.equal('xp' in state, false, '前端不得结算 xp');
  assert.equal('achievement' in state, false, '前端不得结算 achievement');
});

test('模块导出面: 只提供预测/工具函数，无服务端权威写入口', () => {
  const source = readFileSync(join(HERE, '..', 'js', 'vn_engine.js'), 'utf8');
  const exports = [...source.matchAll(/^export\s+(?:async\s+)?function\s+(\w+)/gm)].map(m => m[1]);
  for (const forbidden of ['grantAchievement', 'advanceLevel', 'writeAffinity', 'commitStep']) {
    assert.ok(!exports.includes(forbidden), `前端不得导出 ${forbidden}`);
  }
  assert.ok(exports.includes('speechActMatch'));
});
