// TASK-0116 S9 · 云 shim VN 路由单测（零网络：fake SDK + fetch 桩）。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

let lastToast = '';
globalThis.document = {
  getElementById: () => ({
    set textContent(v) { lastToast = v; },
    get textContent() { return lastToast; },
    classList: { add() {}, remove() {} }
  }),
  addEventListener() {}, removeEventListener() {}
};
globalThis.window = { YAYA_CLOUD_CONFIG: { endpoint: 'https://example.test', publishableKey: 'pk-test' } };
// TASK-0117：email 由验码后持久化的本地缓存提供（getUser 走 relay 必 401）。
globalThis.localStorage = {
  getItem: (k) => (k === 'yaya_cloud_email'
    ? JSON.stringify({ uid: 'uid-1', email: 'invited@example.com' }) : null),
  setItem() {}, removeItem() {}, clear() {}
};

const tables = {
  vn_runs: [{
    id: 'run-1', run_id: 'run-1', owner_id: 'uid-1', status: 'running', step_no: 1,
    content_version: '1.0.0-p4', affinity_config_version: '1.0.0-p4',
    state_json: { level: { chloe: 2 }, affinity: { chloe: 5 }, tick: 1, prng_state: 7, flags: [], step_no: 1 }
  }],
  vn_trace: [{ run_id: 'run-1', owner_id: 'uid-1', idempotency_key: 'idem-1' }],
  xp_events: []
};
const rpcCalls = [];
const selectCalls = [];
const rpcResults = {
  vn_start: { run_id: 'run-2', content_version: '1.0.0-p4', affinity_config_version: '1.0.0-p4' },
  vn_reset: null,
  vn_simulate_admin: { seed: 'vn-sim', trace: [] },
  vn_step_atomic: { code: 0, step_no: 2, replayed: false, state_json: {}, flags_set: [], xp_granted: 3 }
};

function makeQuery(table, op, seedRows) {
  const s = { eqs: [], countRequested: false, single: false };
  const api = {
    select(cols) { selectCalls.push({ table, cols }); return api; },
    eq(key, value) { s.eqs.push([key, value]); return api; },
    not() { return api; }, lte() { return api; }, gte() { return api; },
    order() { return api; }, range() { return api; }, limit() { return api; },
    count() { s.countRequested = true; return api; },
    setUpdate(row) { s.updateRow = row; return api; },
    async maybeSingle() {
      s.single = true;
      const result = execute();
      return { data: result.data[0] || null, error: null };
    },
    then(resolve, reject) { return Promise.resolve(execute()).then(resolve, reject); }
  };
  function execute() {
    let rows = (seedRows || tables[table] || []).slice();
    rows = rows.filter(row => s.eqs.every(([k, v]) => row[k] === v));
    if (op === 'update' && s.updateRow) for (const row of rows) Object.assign(row, s.updateRow);
    if (op === 'delete') tables[table] = tables[table].filter(row => !rows.includes(row));
    return { data: rows, error: null, count: s.countRequested ? rows.length : null };
  }
  return api;
}

const fake = {
  auth: {
    async getSession() { return { data: { user: { id: 'uid-1', email: 'invited@example.com' } }, error: null }; },
    async getAccessToken() { return 'cloud-token'; },
    async signOut() { return { error: null }; }
  },
  database: {
    rpc: async (name, params) => {
      rpcCalls.push({ name, params });
      return { data: rpcResults[name], error: null };
    },
    from(table) {
      return {
        select(cols) { return makeQuery(table, 'select').select(cols); },
        insert(row) {
          tables[table] = tables[table] || [];
          const saved = { ...row, id: String(tables[table].length + 1), owner_id: 'uid-1' };
          tables[table].push(saved);
          return makeQuery(table, 'insert', [saved]);
        },
        update(row) { return makeQuery(table, 'update').setUpdate(row); },
        delete() { return makeQuery(table, 'delete'); }
      };
    }
  },
  llm: {
    models: { async list() { return { data: [{ id: 'test-model', disabled: false }], error: null }; } },
    chat: { completions: { create: async function* () { yield { choices: [{ delta: { content: '{}' } }] }; } } }
  }
};
globalThis.WorkBuddyCloud = { createWorkBuddyCloud: () => fake };

const { apiRequest } = await import('../js/api.js');
const { STATIC_DATA } = await import('../js/generated/static-data.js');

const realFetch = globalThis.fetch;
let lastReq = null;
function mockFetch(handler) {
  globalThis.fetch = async (url, opts) => { lastReq = { url, opts }; return handler(url, opts); };
}
test.after(() => { globalThis.fetch = realFetch; });
const jsonRes = (obj) => ({ ok: true, json: async () => obj });

test('defs：命中 STATIC_DATA.vnDefs，零 fetch，双版本键原样保留', async () => {
  mockFetch(() => { throw new Error('/api/vn/defs 不应请求后端'); });
  const defs = await apiRequest('/api/vn/defs');
  assert.equal(lastReq, null);
  assert.deepEqual(defs, STATIC_DATA.vnDefs);
  assert.ok(defs.content_version && defs.affinity_config_version);
  assert.equal(defs.turn_min.bibliotheque, 4);
  assert.equal(defs.turn_min.nuit_deadline, 2);
});

test('start/reset/simulate：RPC 名与参数个数/类型严格一致', async () => {
  mockFetch(() => { throw new Error('VN start/reset/simulate 不应落后端'); });
  const started = await apiRequest('/api/vn/start', { method: 'POST',
    body: { seed: 123, content_version: '1.0.0-p4', affinity_config_version: '1.0.0-p4' } });
  assert.equal(started.run_id, 'run-2');
  const start = rpcCalls.at(-1);
  assert.equal(start.name, 'vn_start');
  assert.deepEqual(Object.keys(start.params).sort(),
    ['p_affinity_config_version', 'p_content_version', 'p_seed', 'p_state_json']);
  assert.equal(typeof start.params.p_seed, 'number');
  assert.equal(start.params.p_state_json.content_version, '1.0.0-p4');

  // 真实 SQL 函数只返回 run_id(uuid) 字符串，shim 必须补成前端可消费的同形投影
  rpcResults.vn_start = 'run-3';
  const started2 = await apiRequest('/api/vn/start', { method: 'POST', body: { seed: 9 } });
  assert.equal(started2.run_id, 'run-3');
  assert.ok(started2.scene.event_id);
  assert.deepEqual(started2.scene.choices, [started2.scene.event_id + ':continue']);
  rpcResults.vn_start = { run_id: 'run-2', content_version: '1.0.0-p4', affinity_config_version: '1.0.0-p4' };

  await apiRequest('/api/vn/reset', { method: 'POST', body: { run_id: 'run-2' } });
  const reset = rpcCalls.at(-1);
  assert.equal(reset.name, 'vn_reset');
  assert.deepEqual(Object.keys(reset.params), ['p_run_id']);

  await apiRequest('/api/vn/simulate', { method: 'POST', body: { seed: 42, ticks: 7 } });
  const sim = rpcCalls.at(-1);
  assert.equal(sim.name, 'vn_simulate_admin');
  assert.deepEqual(Object.keys(sim.params).sort(), ['p_seed', 'p_ticks']);
  assert.equal(typeof sim.params.p_seed, 'string');
  assert.equal(sim.params.p_seed, '42');
  assert.equal(typeof sim.params.p_ticks, 'number');
});

test('state：走 selectRows(vn_runs/vn_trace)，owner_id 用 session.user.id，按契约投影', async () => {
  mockFetch(() => { throw new Error('/api/vn/state 不应落后端'); });
  selectCalls.length = 0;
  const state = await apiRequest('/api/vn/state?run_id=run-1');
  assert.equal(state.run_id, 'run-1');
  assert.equal(state.step_no, 1);
  assert.equal(state.trace_count, 1);
  assert.deepEqual(Object.keys(state.state_json).sort(), [
    'affinity', 'choices', 'content_version', 'affinity_config_version', 'flags',
    'fired', 'level', 'locks', 'prng_state', 'scene_event_id', 'step_no', 'tick', 'world'
  ].sort());
  assert.ok(selectCalls.some(c => c.table === 'vn_runs'));
  assert.ok(selectCalls.some(c => c.table === 'vn_trace'));
});

test('step：命中 rpcCall(vn_step_atomic)，无 fetch / 无 Bearer，参数只映射契约 9 项', async () => {
  const apiSrc = readFileSync(new URL('../js/api.js', import.meta.url), 'utf8');
  assert.ok(!apiSrc.includes('Bearer') && !apiSrc.includes('getAccessToken'), '云 api.js 仍残留 Bearer 注入');
  const xpBefore = tables.xp_events.length;
  rpcCalls.length = 0;
  lastReq = null;
  mockFetch(() => { throw new Error('/api/vn/step 不应落后端 fetch'); });
  const result = await apiRequest('/api/vn/step', { method: 'POST', body: {
    run_id: 'run-1', choice_id: 'boulangerie_pain:continue',
    dialogue_turn_ids: ['1', '2', '3', '4'],
    user_text_evidence: { text: 'Je voudrais du pain', channel: 'speech', pattern_id: 'boulangerie_pain' },
    idempotency_key: 'idem-2', client_version: 'p4-s9-1',
    content_version: '1.0.0-p4', affinity_config_version: '1.0.0-p4', step_no: 1,
    // 自报判定字段必须被 9 项白名单清洗掉
    affinity: { chloe: 99 }, xp_granted: 999, passed: true, flags_set: ['bought_bread']
  } });
  assert.equal(result.step_no, 2);
  assert.equal(lastReq, null);
  assert.equal(rpcCalls.length, 1);
  const call = rpcCalls[0];
  assert.equal(call.name, 'vn_step_atomic');
  assert.deepEqual(Object.keys(call.params).sort(), [
    'p_run_id', 'p_owner_id', 'p_idempotency_key', 'p_step_no',
    'p_content_version', 'p_affinity_config_version', 'p_event_id',
    'p_state_json', 'p_response_json', 'p_dialogue_turn_ids', 'p_choice_id'
  ].sort());
  assert.equal(call.params.p_run_id, 'run-1');
  assert.equal(call.params.p_choice_id, 'boulangerie_pain:continue');
  assert.deepEqual(call.params.p_dialogue_turn_ids, ['1', '2', '3', '4']);
  // 四个 SQL 内部占位：owner/event/state/response 均不由客户端提供
  assert.equal(call.params.p_owner_id, '');
  // 真机 41001 根因：客户端 step_no 是「已完成步号」，RPC 认领的是 next；事件取证据 pattern_id。
  assert.equal(call.params.p_step_no, 2);
  assert.equal(call.params.p_event_id, 'boulangerie_pain');
  assert.deepEqual(call.params.p_state_json, {});
  assert.deepEqual(call.params.p_response_json, {});
  assert.equal(call.params.affinity, undefined);
  assert.equal(call.params.xp_granted, undefined);
  assert.equal(call.params.passed, undefined);
  assert.equal(tables.xp_events.length, xpBefore);
});

test('step：rpc 返回 jsonb 字符串时防御性解析', async () => {
  rpcResults.vn_step_atomic = '{"code":0,"step_no":3,"replayed":true}';
  rpcCalls.length = 0;
  mockFetch(() => { throw new Error('不应落后端'); });
  const result = await apiRequest('/api/vn/step', { method: 'POST', body: { run_id: 'run-1' } });
  assert.equal(result.step_no, 3);
  assert.equal(result.replayed, true);
  rpcResults.vn_step_atomic = { code: 0, step_no: 2, replayed: false, state_json: {}, flags_set: [], xp_granted: 3 };
});

test('通用后端请求不注入任何 VN 专属 Header', async () => {
  mockFetch(() => jsonRes({ code: 0, data: { status: 'ok' } }));
  await apiRequest('/api/health');
  assert.equal(lastReq.opts.headers.Authorization, undefined);
});
