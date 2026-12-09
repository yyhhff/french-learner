// views/exam.js：题型名映射与作答完成判定纯逻辑测试（TASK-0099）。
// examAnswerDone 只读导出的 examState（注入还原）；其余 exam.js 导出均为 DOM/异步处理器。
import test from 'node:test';
import assert from 'node:assert/strict';
import { EXAM_DISCLAIMER, examAnswerDone, examState, examTypeName } from '../js/views/exam.js';

const ANSWERS_BACKUP = examState.answers;
test.after(() => { examState.answers = ANSWERS_BACKUP; });

test('examTypeName: 三题型中文映射', () => {
  assert.equal(examTypeName('choice'), '单项选择');
  assert.equal(examTypeName('writing'), '书面表达');
  assert.equal(examTypeName('speaking'), '口语表达');
});

test('examTypeName: 未知题型兜底归为口语表达', () => {
  assert.equal(examTypeName('mystery'), '口语表达');
  assert.equal(examTypeName(undefined), '口语表达');
});

test('examAnswerDone: 选择题 — answers[id]!=null 即完成（0 是合法选项，不算未答）', () => {
  examState.answers = {};
  const q = { type: 'choice', id: 'q1' };
  assert.equal(examAnswerDone(q), false);
  examState.answers['q1'] = 0; // 选了第一个选项
  assert.equal(examAnswerDone(q), true);
  examState.answers['q1'] = 2;
  assert.equal(examAnswerDone(q), true);
});

test('examAnswerDone: 主观题 — 非空字符串（trim 后）才算完成', () => {
  const q = { type: 'writing', id: 'q2' };
  examState.answers = { q2: '' };
  assert.equal(examAnswerDone(q), false);
  examState.answers = { q2: '   ' };
  assert.equal(examAnswerDone(q), false);
  examState.answers = { q2: 'Je pense que…' };
  assert.equal(examAnswerDone(q), true);
  examState.answers = { q2: 42 }; // 非字符串 → 未完成
  assert.equal(examAnswerDone(q), false);
});

test('examState 初始契约: 含 papers/answers/index/submitting 关键字段', () => {
  for (const k of ['papers', 'answers', 'index', 'submitting']) assert.ok(k in examState);
  assert.deepEqual(examState.papers, []);
});

test('EXAM_DISCLAIMER: 诚实声明（非官方真题）', () => {
  assert.ok(EXAM_DISCLAIMER.includes('非 DELF/TCF 官方真题'));
});
