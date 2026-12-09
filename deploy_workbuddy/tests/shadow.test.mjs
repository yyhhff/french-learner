// views/shadow.js：跟读六档评分纯函数链测试（TASK-0099）。
// levDistance / stringSim / ipaEq / scoreShadow / shadowFeedback / pronShadowSection 全部无 DOM。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  IPA_CONFUSABLE_PAIRS, SHADOW_R_HIGH,
  ipaEq, levDistance, pronShadowSection, scoreShadow, shadowFeedback, stringSim
} from '../js/views/shadow.js';

/* ---------- ipaEq：易混音位记 0 距离 ---------- */

test('ipaEq: 完全相同为真；不在混淆表的音对为假', () => {
  assert.equal(ipaEq('a', 'a'), true);
  assert.equal(ipaEq('a', 'b'), false);
  assert.equal(ipaEq('ɔ', 'œ'), false);
});

test('ipaEq: 混淆表内（ɛ̃↔œ̃、j↔i）双向为真', () => {
  assert.equal(ipaEq('ɛ̃', 'œ̃'), true);
  assert.equal(ipaEq('œ̃', 'ɛ̃'), true);
  assert.equal(ipaEq('j', 'i'), true);
  assert.equal(ipaEq('i', 'j'), true);
});

test('IPA_CONFUSABLE_PAIRS 契约: 二元组结构', () => {
  assert.ok(IPA_CONFUSABLE_PAIRS.every(g => g.length === 2));
});

/* ---------- levDistance：Levenshtein（可注入等价函数） ---------- */

test('levDistance: 空串与相等', () => {
  assert.equal(levDistance('', 'abc'), 3);
  assert.equal(levDistance('abc', ''), 3);
  assert.equal(levDistance('', ''), 0);
  assert.equal(levDistance('same', 'same'), 0);
});

test('levDistance: 经典距离与默认严格比较', () => {
  assert.equal(levDistance('kitten', 'sitting'), 3);
  assert.equal(levDistance('kɔʁ', 'kœʁ'), 1); // 无 eq：ɔ≠œ 记 1
});

test('levDistance: 注入 ipaEq 后按码元比较——单码元混淆对（j↔i）记 0；多码元组合序列（ɛ̃↔œ̃）失效记 1', () => {
  // 现状固化（潜在缺陷 D-2，见交付报告）：levDistance 逐 UTF-16 码元取 a[i-1]/b[j-1] 喂给 eq，
  // 而 IPA_CONFUSABLE_PAIRS 里的 'ɛ̃'/'œ̃' 是「辅音+组合符」两个码元的序列，永远整串对不上 → 该混淆对实际不生效；
  // 单码元混淆对 j↔i 正常生效。
  assert.equal(levDistance('j', 'i', ipaEq), 0);
  assert.equal(levDistance('ɛ̃', 'œ̃', ipaEq), 1);
  assert.equal(levDistance('kɔʁ', 'kœʁ', (x, y) => true), 0); // 自由替换注入仍正常
});

/* ---------- stringSim：1 - 距离/较长串长 ---------- */

test('stringSim: 全同 1.0、全异 0、部分相似按长度折算', () => {
  assert.equal(stringSim('abc', 'abc'), 1);
  assert.equal(stringSim('abc', 'xyz'), 0);
  assert.ok(Math.abs(stringSim('abc', 'abd') - 2 / 3) < 1e-9);
});

test('stringSim: 双空串不除零（L=max(len)||1）', () => {
  assert.equal(stringSim('', ''), 1);
});

/* ---------- scoreShadow：六档评分（按序短路） ---------- */

test('scoreShadow: 归一化全等 → EXACT（标点/大小写/重音噪声不影响）', () => {
  assert.deepEqual(scoreShadow('Bonjour !', 'bonjour', {}), { band: 'EXACT' });
  assert.deepEqual(scoreShadow('Cœur', 'coeur!', {}), { band: 'EXACT' });
});

test('scoreShadow: lowConfidence 最高优先（比空转写还先判）', () => {
  assert.deepEqual(scoreShadow('bonjour', '', { lowConfidence: true }), { band: 'UNSURE', why: 'lowconf' });
});

test('scoreShadow: 空转写 → UNSURE/empty；录音过短 → UNSURE/short', () => {
  assert.deepEqual(scoreShadow('bonjour', '', {}), { band: 'UNSURE', why: 'empty' });
  assert.deepEqual(scoreShadow('bonjour', 'bonjour', { durationMs: 1500 }), { band: 'UNSURE', why: 'short' });
});

test('scoreShadow: 相似度 ≥ 0.8 → CLOSE（携带 sim）', () => {
  const r = scoreShadow('bonjour', 'bonjor', {}); // 距离 1/7 → sim≈0.857
  assert.equal(r.band, 'CLOSE');
  assert.ok(r.sim >= SHADOW_R_HIGH);
});

test('scoreShadow: 相似度不足但有 IPA 词典 → 按音素距离 CLOSE_SOUND(≤1) / RETRY(>1)', () => {
  const ipaMap = new Map([['coeur', 'kœʁ'], ['keur', 'kœʁ'], ['kkur', 'aaʁ']]);
  assert.deepEqual(scoreShadow('cœur', 'keur', { ipaMap }), { band: 'CLOSE_SOUND', dist: 0 });
  assert.deepEqual(scoreShadow('cœur', 'kkur', { ipaMap }), { band: 'RETRY', dist: 2 });
});

test('scoreShadow: 相似度不足且词典查无 → UNSURE/nodict（携带 sim）', () => {
  const r = scoreShadow('cœur', 'xyz', {});
  assert.equal(r.band, 'UNSURE');
  assert.equal(r.why, 'nodict');
  assert.ok(r.sim != null);
});

test('scoreShadow: 录音过短优先于 EXACT（时间口径先于文本口径，现状固化）', () => {
  // 短路顺序：lowconf → empty → short → EXACT；过短录音即使念对也是 UNSURE
  assert.equal(scoreShadow('bonjour', 'bonjour', { durationMs: 1000 }).why, 'short');
});

/* ---------- shadowFeedback：六档 → 三档话术（绝不判错） ---------- */

test('shadowFeedback: 三个 ok 档不提自评，RETRY/兜底档给「我觉得读对了」入口', () => {
  assert.equal(shadowFeedback('EXACT').cls, 'ok');
  assert.equal(shadowFeedback('CLOSE').self, false);
  assert.equal(shadowFeedback('CLOSE_SOUND').self, false);
  const retry = shadowFeedback('RETRY');
  assert.equal(retry.cls, 'retry');
  assert.equal(retry.self, true);
  const unsure = shadowFeedback('UNSURE');
  assert.equal(unsure.cls, 'unsure');
  assert.equal(unsure.self, true);
  assert.equal(shadowFeedback('未知档位').cls, 'unsure'); // switch default 兜底
  for (const fb of [shadowFeedback('EXACT'), shadowFeedback('RETRY'), shadowFeedback('UNSURE')]) {
    assert.ok(fb.msg.length > 4);
  }
});

/* ---------- pronShadowSection：跟读区块 HTML（纯字符串，无 DOM） ---------- */

test('pronShadowSection: 单音模式（或无规则）→ 只给口型练习说明，不出录音按钮', () => {
  assert.ok(pronShadowSection(null).includes('口型练习'));
  assert.ok(pronShadowSection({ shadow_mode: 'syllable' }).includes('口型练习'));
  assert.ok(!pronShadowSection({ shadow_mode: 'syllable' }).includes('pronShadowBtn'));
});

test('pronShadowSection: 句子模式 → 跟读目标 + 录音/状态/反馈挂点齐备', () => {
  const html = pronShadowSection({ shadow_text_fr: 'Bonjour le monde' });
  assert.ok(html.includes('<b>Bonjour le monde</b>'));
  assert.ok(html.includes('pronShadowBtn') && html.includes('pronShadowStatus') && html.includes('pronShadowFeedback'));
});
