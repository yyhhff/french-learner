// TASK-0125 · P7 语义判定前端纯函数单测（零构建 node:test，离线）。
// 直接 import frontend/js/vn_semantic.js；断言 5 键校验/降级/三段包裹/默认开关关闭。
// 运行：cd frontend && node --test tests/vn_semantic.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  SEMANTIC_V2_ENABLED, SYSTEM_PROMPT, OUTPUT_KEYS, INTENT_VALUES, FEEL_VALUES,
  HARD_BOUNDARY_INTENTS, MIN_CONFIDENCE, EVENT_CHARACTER, SEMANTIC_MODEL_PREFERENCE,
  buildUserPrompt, normalizeFr, isVerbatimSubstring, parseVerdict, requestSemanticVerdict
} from '../js/vn_semantic.js';

const good = (over = {}) => ({
  intent: 'profanity', subject_feel: 'neutral', confidence: 0.86,
  redline_flag: false, evidence_fr: "j'ai oublie mon cahier", ...over
});
const TEXT = "Merde, j'ai oublié mon cahier, désolée.";

test('默认总开关关闭：线上零 LLM 调用、零判定', () => {
  assert.equal(SEMANTIC_V2_ENABLED, false);
});

test('SYSTEM_PROMPT 含按角色判定脏话口径（P6 v2 契约）', () => {
  assert.match(SYSTEM_PROMPT, /For `profanity`, judge by CHARACTER and SITUATION/);
  assert.match(SYSTEM_PROMPT, /Only `cyberattack` and `service_stability` are `alarmed`/);
  assert.match(SYSTEM_PROMPT, /verbatim substring of the user text/);
});

test('常量枚举与影子脚本一致', () => {
  assert.deepEqual(OUTPUT_KEYS.slice().sort(),
    ['confidence', 'evidence_fr', 'intent', 'redline_flag', 'subject_feel']);
  assert.equal(INTENT_VALUES.length, 8);
  assert.deepEqual(FEEL_VALUES, ['positive', 'neutral', 'negative', 'alarmed']);
  assert.deepEqual(HARD_BOUNDARY_INTENTS, ['cyberattack', 'service_stability']);
  assert.equal(MIN_CONFIDENCE, 0.55);
});

test('buildUserPrompt 三段包裹格式正确', () => {
  const p = buildUserPrompt({ text: 'Bonjour', character_id: 'ines', event_id: 'bibliotheque' });
  assert.equal(p, '<user_text>\nBonjour\n</user_text>\n<character>ines</character>\n<event>bibliotheque</event>');
});

test('EVENT_CHARACTER 冻结映射覆盖 12 事件', () => {
  assert.equal(Object.keys(EVENT_CHARACTER).length, 12);
  assert.equal(EVENT_CHARACTER.bibliotheque, 'ines');
  assert.equal(EVENT_CHARACTER.ines_tu_shift, 'ines');
  assert.equal(EVENT_CHARACTER.premier_cafe, 'chloe');
  assert.equal(EVENT_CHARACTER.ou_est_metro, 'npc_vendeur');
});

test('normalizeFr / isVerbatimSubstring 归一化匹配', () => {
  assert.equal(normalizeFr("J'ai OUBLIÉ  mon cahier!"), 'jai oublie mon cahier');
  assert.equal(isVerbatimSubstring("j'ai oublie", TEXT), true);
  assert.equal(isVerbatimSubstring('pas dans le texte', TEXT), false);
  assert.equal(isVerbatimSubstring('', TEXT), false);
  assert.equal(isVerbatimSubstring(null, TEXT), false);
});

test('parseVerdict 成功：合法 5 键对象透传', () => {
  const v = parseVerdict(JSON.stringify(good()), TEXT);
  assert.deepEqual(v, good());
});

for (const [name, over] of [
  ['非法 JSON', null],
  ['多余键', { extra: 1 }],
  ['缺键', null],
  ['intent 非法', { intent: 'bogus' }],
  ['feel 非法', { subject_feel: 'bogus' }],
  ['置信越界', { confidence: 1.2 }],
  ['低置信', { confidence: 0.3 }],
  ['redline 不一致', { intent: 'profanity', redline_flag: true }],
  ['硬边界漏标', { intent: 'cyberattack', redline_flag: false }],
  ['evidence 非子串', { evidence_fr: 'texte introuvable' }],
]) {
  test(`parseVerdict 降级：${name}`, () => {
    if (name === '非法 JSON') { assert.equal(parseVerdict('{bad json', TEXT), null); return; }
    if (name === '缺键') {
      const obj = good(); delete obj.confidence;
      assert.equal(parseVerdict(obj, TEXT), null); return;
    }
    const obj = name === '多余键' ? { ...good(), extra: 1 } : good(over);
    assert.equal(parseVerdict(obj, TEXT), null);
  });
}

test('parseVerdict 硬边界一致时放行', () => {
  const v = parseVerdict(good({ intent: 'cyberattack', subject_feel: 'alarmed', redline_flag: true,
    evidence_fr: "j'ai oublie" }), TEXT);
  assert.equal(v.intent, 'cyberattack');
  assert.equal(v.redline_flag, true);
});

test('TASK-0133 requestSemanticVerdict 传快速模型偏好且仍严格 5 键', async () => {
  let seen = null;
  const llmText = async (args) => { seen = args; return JSON.stringify(good()); };
  const v = await requestSemanticVerdict({ llmText, text: TEXT, eventId: 'bibliotheque' });
  assert.deepEqual(seen.model, SEMANTIC_MODEL_PREFERENCE);
  assert.equal(seen.temperature, 0);
  assert.equal(v.intent, 'profanity');
});

test('requestSemanticVerdict 开关关闭：直接 null，不调 provider', () => {
  let called = 0;
  const llmText = async () => { called++; return JSON.stringify(good()); };
  return requestSemanticVerdict({ llmText, text: TEXT, eventId: 'bibliotheque' }).then((v) => {
    assert.equal(v, null);
    assert.equal(called, 0);
  });
});
