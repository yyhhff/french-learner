// views/miccheck.js：micJudge 三态判定纯逻辑测试（TASK-0099）。
// miccheck.js 模块顶层有 document.addEventListener / el('viewMicCheck') 副作用，
// node:test 每文件独立进程 → 先给最小 document 桩再动态 import 即可加载；
// 被测的 micJudge 本身不触碰 document。
// 注意：micNorm 是模块私有函数（未 export），无法直接测——其归一化行为
// （pronKey + 去非字母数字 + 空白压缩）经由 micJudge 的全等/重叠分支间接覆盖。
// micJudge 的 warn 文案分支依赖模块私有 mic.heard（默认 false），据此断言附加提示。
import test from 'node:test';
import assert from 'node:assert/strict';

globalThis.document = {
  getElementById: () => null,   // _micViewEl → null，MutationObserver 兜底分支自动跳过
  addEventListener() {}, removeEventListener() {}
};
const { micJudge } = await import('../js/views/miccheck.js');

/* ---------- micJudge：三态判定（全等 / 词重叠 ≥0.6 / warn） ---------- */

test('micJudge: 归一化全等 → ok（转写原文透传）', () => {
  const r = micJudge('Le ciel est bleu.', 'le ciel est bleu');
  assert.equal(r.state, 'ok');
  assert.equal(r.title.includes('收音正常'), true);
  assert.equal(r.transcript, 'le ciel est bleu');
});

test('micJudge: 词重叠率 ≥0.6 → ok（4 词认出 3 = 0.75）', () => {
  const r = micJudge('Le ciel est bleu', 'le ciel bleu');
  assert.equal(r.state, 'ok');
  assert.ok(r.detail.includes('4 个词里认出了 3 个'));
});

test('micJudge: 重叠率 0.6 边界（5 词认出 3 = 0.6，含边界）→ ok', () => {
  const r = micJudge('un deux trois quatre cinq', 'un deux trois');
  assert.equal(r.state, 'ok');
});

test('micJudge: 重叠不足 → warn，且未检过电平（heard=false）附带静音提示', () => {
  const r = micJudge('Le ciel est bleu', 'bonjour monde');
  assert.equal(r.state, 'warn');
  assert.equal(r.title.includes('识别不准'), true);
  assert.ok(r.detail.includes('电平条没动过')); // 模块私有 mic.heard 初始 false
});

test('micJudge: 空转写（服务没听清）→ warn', () => {
  const r = micJudge('Merci, bonne journée !', '');
  assert.equal(r.state, 'warn');
  assert.equal(r.transcript, '');
});

test('micJudge: 目标句归一化为空的双空串 → 走全等 ok 分支（现状快照，潜在边界缺陷，见交付报告缺陷清单）', () => {
  const r = micJudge('???', '???');
  assert.equal(r.state, 'ok');
});
