// TASK-0136 · 真机 41001 回归：云端 RPC 返回字符串 step_no，vn.js 必须显式转数字。
// 零构建 node:test：纯函数直测 + vnStep 走 fake cloud RPC 的端到端状态同步（零网络）。
import test from 'node:test';
import assert from 'node:assert/strict';

globalThis.document = {
  getElementById: () => null, // vnRender 无挂载点即提前返回，不影响状态机
  addEventListener() {}, removeEventListener() {}
};
globalThis.window = {
  YAYA_CLOUD_CONFIG: { endpoint: 'https://example.test', publishableKey: 'pk-test' },
  notify() {}
};

const rpcCalls = [];
let stepResult = { code: 0, step_no: '1', replayed: false, state_json: {}, flags_set: [], xp_granted: 0 };
const fake = {
  auth: {
    async getSession() { return { data: { user: { id: 'uid-1' } }, error: null }; },
    async getAccessToken() { return 'cloud-token'; },
    async signOut() { return { error: null }; }
  },
  database: {
    rpc: async (name, params) => {
      rpcCalls.push({ name, params });
      return { data: stepResult, error: null };
    },
    from() { throw new Error('/api/vn/step 不应走表查询'); }
  },
  llm: {
    models: { async list() { return { data: [], error: null }; } },
    chat: { completions: { create: async function* () {} } }
  }
};
globalThis.WorkBuddyCloud = { createWorkBuddyCloud: () => fake };

const { normalizeStepNo, vnStep } = await import('../js/views/vn.js');

/* ---------- 纯函数：数字/数字串接受，非法值返回 null（调用方不置位） ---------- */

test('normalizeStepNo：数字字符串 "1" → 数字 1', () => {
  assert.equal(normalizeStepNo('1'), 1);
  assert.equal(typeof normalizeStepNo('1'), 'number');
});

test('normalizeStepNo：数字 1 → 1', () => {
  assert.equal(normalizeStepNo(1), 1);
});

test('normalizeStepNo：非负整数边界（0 / "12" / 带空白）', () => {
  assert.equal(normalizeStepNo(0), 0);
  assert.equal(normalizeStepNo('12'), 12);
  assert.equal(normalizeStepNo(' 7 '), 7);
});

test('normalizeStepNo：非法值返回 null（"abc" / null / undefined / 空串 / 负数 / 小数 / 布尔）', () => {
  for (const bad of ['abc', null, undefined, '', '   ', '-1', '1.5', 1.5, -1, NaN, Infinity, true, {}, []]) {
    assert.equal(normalizeStepNo(bad), null, `非法输入 ${String(bad)} 应返回 null`);
  }
});

/* ---------- 端到端：vnStep 同步后的 step_no 决定下一次 RPC 认领步号 ---------- */

function freshVn(step_no = 0) {
  window.state = { vn: {
    run_id: 'run-1', step_no,
    scene: { event_id: 'boulangerie_pain', choices: [] },
    defs: {}, pendingTurnIds: [], lastUserText: 'Je voudrais du pain', channel: 'text'
  } };
  return window.state.vn;
}
const ok = (step_no) => ({ code: 0, step_no, replayed: false, state_json: {}, flags_set: [], xp_granted: 0 });

test('vnStep：RPC step_no="1" → v.step_no 同步为数字 1，下一幕认领 step 2（不再 41001）', async () => {
  const v = freshVn(0);
  stepResult = ok('1');
  await vnStep();
  assert.equal(v.step_no, 1);
  assert.equal(typeof v.step_no, 'number');
  assert.equal(rpcCalls.at(-1).params.p_step_no, 1);

  v.lastUserText = 'Encore une phrase';
  await vnStep();
  assert.equal(rpcCalls.at(-1).params.p_step_no, 2, '第二步必须认领 step 2，旧 bug 会重复认领 1');
});

test('vnStep：RPC 非法 step_no（"abc" / null / undefined）→ 保持原值不置位', async () => {
  const v = freshVn(4);
  for (const bad of ['abc', null, undefined]) {
    stepResult = ok(bad);
    v.lastUserText = 'Bonjour';
    await vnStep();
    assert.equal(v.step_no, 4, `step_no=${String(bad)} 不应覆盖原值`);
  }
});
