// api.js shim 单测：fetch 桩 + WorkBuddyCloud SDK 桩，全部离线。
import test from 'node:test';
import assert from 'node:assert/strict';

let lastToast = '';
globalThis.document = {
  getElementById: () => ({
    set textContent(v) { lastToast = v; },
    get textContent() { return lastToast; },
    classList: { add() {}, remove() {} }
  }),
  addEventListener() {}, removeEventListener() {}
};
globalThis.window = {
  YAYA_CLOUD_CONFIG: {
    endpoint: 'https://example.test',
    publishableKey: 'pk-test'
  }
};
// TASK-0117：email 由验码后持久化的本地缓存提供（getUser 走 relay 必 401）。
globalThis.localStorage = {
  getItem: (k) => (k === 'yaya_cloud_email'
    ? JSON.stringify({ uid: 'uid-1', email: 'invited@example.com' }) : null),
  setItem() {}, removeItem() {}, clear() {}
};

const tables = {
  users: [{ id: '42', owner_id: 'uid-1', username: 'YaYa', email: 'invited@example.com', cefr_level: 'A2', target_level: 'B2', xp: 0, streak_days: 0, last_active_date: null, created_at: '2026-01-01T00:00:00Z' }],
  scenes: [{ id: 'cafe', title: '咖啡馆', sort_order: 1 }, { id: 'gare', title: '车站', sort_order: 2 }],
  word_cards: [{ id: '7', owner_id: 'uid-1', word: 'bonjour', meaning: '你好', created_at: '2026-12-01T00:00:00Z', source_scene_id: 'cafe' }],
  review_logs: [{ id: '9', owner_id: 'uid-1', card_id: 7, repetitions: 2, total_reviews: 4, ease_factor: 2.5, interval_days: 3, next_due: '2020-01-01T00:00:00Z', word_cards: { id: '7', word: 'bonjour', meaning: '你好' } }],
  dialogue_turns: [
    { id: '1', owner_id: 'uid-1', scene_id: 'cafe', fr: '一个', created_at: '2026-12-01T00:00:00Z' },
    { id: '2', owner_id: 'uid-1', scene_id: 'cafe', fr: '两个', created_at: '2026-12-02T00:00:00Z' }
  ],
  pronunciation_progress: [],
  grammar_error_log: [],
  feedback: [],
  input_texts: [],
  input_lines: [],
  input_words: [],
  listening_logs: [],
  skill_profile: [],
  skill_events: [],
  xp_events: [],
  achievements: [],
  families: []
};

const rpcCalls = [];
const rpcResults = {
  collect_input_words: { text_id: 't1', collected: 2, already_existed: 0, skipped: 0 },
  complete_reading: { first_time: true, read_count: 1 },
  upsert_pron_progress: { rule_id: 'ph_alpha_01', stage: 'seen', practice_count: 1, self_assessed: false, last_practiced_at: '2026-12-07T00:00:00Z' },
  log_grammar_error: 3
};

let nextId = 100;
function makeQuery(table, op, seedRows) {
  const s = { eqs: [], notNull: [], lte: [], gte: [], orders: [], range: null, limit: null, countRequested: false };
  const api = {
    select() { return api; },
    eq(key, value) { s.eqs.push([key, value]); return api; },
    not(key, cmp, value) { if (cmp === 'is' && value === null) s.notNull.push(key); return api; },
    lte(key, value) { s.lte.push([key, value]); return api; },
    gte(key, value) { s.gte.push([key, value]); return api; },
    order(key, opts) { s.orders.push([key, opts && opts.ascending === false]); return api; },
    range(from, to) { s.range = [from, to]; return api; },
    limit(n) { s.limit = n; return api; },
    count() { s.countRequested = true; return api; },
    setUpdate(row) { s.updateRow = row; return api; },
    async maybeSingle() {
      const result = execute();
      return { data: result.data[0] || null, error: null };
    },
    then(resolve, reject) { return Promise.resolve(execute()).then(resolve, reject); }
  };
  function execute() {
    let rows = (seedRows || tables[table] || []).slice();
    if (op === 'update' || op === 'delete') {
      rows = rows.filter((row) => s.eqs.every(([k, v]) => row[k] === v));
      if (op === 'update') {
        for (const row of rows) Object.assign(row, s.updateRow);
      } else {
        tables[table] = tables[table].filter((row) => !rows.includes(row));
      }
    } else {
      rows = rows.filter((row) => s.eqs.every(([k, v]) => row[k] === v)
        && s.notNull.every((k) => row[k] != null)
        && s.lte.every(([k, v]) => row[k] <= v)
        && s.gte.every(([k, v]) => row[k] >= v));
    }
    for (const [key, desc] of s.orders.slice().reverse()) {
      rows.sort((a, b) => (a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : 0) * (desc ? -1 : 1));
    }
    const total = rows.length;
    if (s.range) rows = rows.slice(s.range[0], s.range[1] + 1);
    if (s.limit) rows = rows.slice(0, s.limit);
    return { data: rows, error: null, count: s.countRequested ? total : null };
  }
  return api;
}

let llmTextValue = '{}';
const fake = {
  auth: {
    async getSession() { return { data: { user: { id: 'uid-1', email: 'invited@example.com' } }, error: null }; },
    async signOut() { return { error: null }; }
  },
  database: {
    rpc: async (name, params) => { rpcCalls.push({ name, params }); return { data: rpcResults[name], error: null }; },
    from(table) {
      return {
        select(cols) { return makeQuery(table, 'select'); },
        insert(row) {
          const saved = { ...row, id: row.id || String(++nextId), owner_id: 'uid-1' };
          tables[table] = tables[table] || [];
          tables[table].push(saved);
          return makeQuery(table, 'insert', [saved]);
        },
        update(row) { return makeQuery(table, 'update').setUpdate(row); },
        delete() { return makeQuery(table, 'delete'); }
      };
    }
  },
  llm: {
    // TASK-0132：真实 SDK 的 models.list() 返回裸数组，非 {data,error}。
    models: { async list() { return [{ id: 'test-model', disabled: false }]; } },
    chat: { completions: { create: async function* () {
      yield { choices: [{ delta: { content: llmTextValue } }] };
    } } }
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

test('apiRequest: B 端点仍透传后端，返回 data 本体', async () => {
  mockFetch(() => jsonRes({ code: 0, data: { status: 'ok' } }));
  assert.deepEqual(await apiRequest('/api/health'), { status: 'ok' });
  assert.equal(lastReq.opts.method, 'GET');
  assert.equal(lastReq.opts.headers['Content-Type'], 'application/json');
});

test('apiRequest: 业务错误返回 null + 温和提示', async () => {
  mockFetch(() => jsonRes({ code: 4001, message: '这句话太长啦' }));
  lastToast = '';
  assert.equal(await apiRequest('/api/scenes/recommend'), null);
  assert.equal(lastToast, '这句话太长啦');
});

test('apiRequest: 信封异常仍抛错', async () => {
  mockFetch(() => jsonRes({ ok: true }));
  await assert.rejects(apiRequest('/api/health'), /格式异常/);
});

test('TASK-0123 剧情线路线图：只展示用户可感知内容，无地基/任务号/技术词', async () => {
  mockFetch(() => { throw new Error('不应请求后端'); });
  const roadmap = await apiRequest('/api/roadmap');
  const vn = roadmap.vn_items;
  assert.ok(Array.isArray(vn) && vn.length === 4, '剧情线应为 4 个可感知节点（1 可玩 + 3 规划）');
  assert.equal(vn.filter(r=>r.status==='done').length, 1);
  assert.equal(vn.filter(r=>r.status==='active').length, 0);
  assert.equal(vn.filter(r=>r.status==='planned').length, 3);
  assert.equal(roadmap.vn_done_count, 1);
  const blob = JSON.stringify(vn);
  assert.ok(!/TASK-\d+|SQL|RPC|golden|xp_events|content_version|定稿|判分规则|存档/.test(blob), '剧情线不得含开发地基/任务号/技术黑话');
  assert.ok(!/序章|第[一二三四五六七]章/.test(blob), '不得用章节式命名误导为可玩章节');
  for(const r of vn){
    if(r.status==='planned') assert.equal(r.date, null, `${r.title} planned 不应有日期`);
    for(const k of ['version','title','theme','desc','features']) assert.ok(k in r, `${r.title} 缺字段 ${k}`);
  }
});

test('静态投影：roadmap / 定级题 / 考卷 / 语法卡 / 读音规则 / 反馈方向', async () => {
  mockFetch(() => { throw new Error('不应请求后端'); });
  const roadmap = await apiRequest('/api/roadmap');
  assert.equal(roadmap.total, STATIC_DATA.roadmapDefs.length);
  const questions = await apiRequest('/api/assessment/questions');
  assert.equal(questions.total, questions.questions.length);
  assert.ok(!JSON.stringify(questions).includes('answer_idx'));
  const detail = await apiRequest('/api/exam/papers/delf_b2_01');
  assert.ok(Array.isArray(detail.questions));
  assert.ok(!JSON.stringify(detail).includes('rubric_zh'));
  assert.equal((await apiRequest('/api/grammar/cards')).total, STATIC_DATA.grammarCards.length);
  assert.equal((await apiRequest('/api/pronunciation/rules?group=鼻化元音')).length > 0, true);
  assert.equal((await apiRequest('/api/feedback/categories'))[0].code, 'chat');
  assert.equal((await apiRequest('/api/pron-coach/focus-tags')).tags.length, 5);
});

test('云表：user_id 补位、owner_id 不下发、BIGINT 转 Number', async () => {
  const cards = await apiRequest('/api/cards');
  assert.equal(cards[0].id, 7);
  assert.ok(cards[0].user_id > 0);
  assert.equal('owner_id' in cards[0], false);
  const history = await apiRequest('/api/chat/history?scene_id=cafe&limit=2');
  assert.deepEqual(history.items.map((r) => r.id), [1, 2]);
  assert.equal(history.has_more, true);
});

test('A-RPC：收藏 / 首读 / 发音进度走 rpc，不做裸写', async () => {
  rpcCalls.length = 0;
  await apiRequest('/api/input/texts/t1/collect', { method: 'POST', body: { words: ['bonjour'] } });
  await apiRequest('/api/input/texts/t1/complete', { method: 'POST' });
  const progress = await apiRequest('/api/pronunciation/progress', { method: 'POST', body: { rule_id: 'ph_alpha_01', stage: 'seen', self_assessed: true } });
  assert.deepEqual(rpcCalls.map((c) => c.name), ['collect_input_words', 'complete_reading', 'upsert_pron_progress']);
  assert.equal(rpcCalls[2].params.p_self_assessed, 1);
  assert.equal(rpcCalls[0].params.p_text_id, 't1');
  assert.equal(progress.self_assessed, false);
  assert.equal((await apiRequest('/api/pronunciation/progress')).total_rules, STATIC_DATA.pronRules.length);
});

test('C：chat 云模式字段 + 计数字在请求前 + shim 自写云表', async () => {
  llmTextValue = JSON.stringify({
    ai_text: 'Bonjour !', cn: '你好！', recast_of: 'Je bois du thé',
    error_tag: 'article', new_words: []
  });
  let sent = null;
  let rpcBeforeFetch = false;
  rpcCalls.length = 0;
  tables.skill_events.length = 0;
  tables.xp_events.length = 0;
  mockFetch(() => {
    sent = lastReq;
    rpcBeforeFetch = rpcCalls.some((c) => c.name === 'log_grammar_error');
    return jsonRes({ code: 0, data: { ai_text: 'Bonjour !', recast_of: 'Je bois du thé', error_tag: 'article' } });
  });
  const data = await apiRequest('/api/chat', { method: 'POST', body: { scene_id: 'cafe', user_text: 'je bois du thé' } });
  assert.equal(data.ai_text, 'Bonjour !');
  assert.equal(sent.opts.method, 'POST');
  const body = JSON.parse(sent.opts.body);
  assert.equal(body.cloud_shim, true);
  assert.equal(body.error_count, 3);
  assert.equal(body.llm_text, 'Bonjour !');
  assert.equal(body.llm_cn, '你好！');
  assert.equal(body.llm_error_tag, 'article');
  assert.equal(rpcBeforeFetch, true);
  assert.deepEqual(rpcCalls.map((c) => c.name), ['log_grammar_error']);
  assert.deepEqual(tables.skill_events.map((e) => [e.skill, e.delta]), [
    ['speaking', 55], ['fluency', 65], ['grammar', 45]
  ]);
  assert.equal(tables.xp_events.length, 1);
  assert.equal(tables.xp_events[0].amount, 3);
  assert.equal(tables.users[0].xp, 3);
});

test('C：translate 传 llm_translations 数组', async () => {
  llmTextValue = '["你好","再见"]';
  mockFetch(() => jsonRes({ code: 0, data: { translations: ['你好', '再见'] } }));
  const data = await apiRequest('/api/translate', { method: 'POST', body: { texts: ['salut', 'ciao'] } });
  assert.deepEqual(data.translations, ['你好', '再见']);
  assert.deepEqual(JSON.parse(lastReq.opts.body).llm_translations, ['你好', '再见']);
});

test('B：cards review 注入 state，shim 写回 review_logs/events/xp', async () => {
  tables.skill_events.length = 0;
  tables.xp_events.length = 0;
  mockFetch(() => jsonRes({ code: 0, data: {
    next_due: '2026-12-10T00:00:00Z', interval_days: 2,
    state: { repetitions: 3, ease_factor: 2.5, interval_days: 2, next_due: '2026-12-10T00:00:00Z', total_reviews: 5 }
  } }));
  const res = await apiRequest('/api/cards/7/review', { method: 'POST', body: { rating: 4 } });
  assert.equal(res.interval_days, 2);
  assert.equal('state' in res, false);
  const sentBody = JSON.parse(lastReq.opts.body);
  assert.deepEqual(sentBody.state, {
    repetitions: 2, ease_factor: 2.5, interval_days: 3,
    next_due: '2020-01-01T00:00:00Z', total_reviews: 4
  });
  assert.equal(tables.review_logs[0].total_reviews, 5);
  assert.equal(tables.skill_events.length, 2);
  assert.equal(tables.xp_events[0].amount, 2);
});

test('B：profile/skills 用 GET query JSON，云侧 upsert skill_profile', async () => {
  mockFetch(() => jsonRes({ code: 0, data: { items: [{
    skill: 'speaking', level_estimate: 'A2', score: 65, prev_score: null, trend: 'flat', updated_at: '2026-12-07T00:00:00Z'
  }], event_count: 3 } }));
  tables.skill_events.push({ skill: 'speaking', delta: 65, source: 'chat' });
  const res = await apiRequest('/api/profile/skills');
  assert.equal(res.event_count, 3);
  assert.equal(new URL(lastReq.url, 'https://example.test').searchParams.has('events'), true);
  assert.equal(tables.skill_profile.length, 1);
});

test('B：achievements / today 用 query JSON 注入纯计算数据', async () => {
  mockFetch(() => jsonRes({ code: 0, data: {
    items: [], unlocked_count: 1, new_codes: ['first_steps'], new_unlocked: ['legacy_alias']
  } }));
  const ach = await apiRequest('/api/achievements');
  assert.equal(ach.new_codes[0], 'first_steps');
  assert.equal(new URL(lastReq.url, 'https://example.test').searchParams.has('stats'), true);
  assert.equal(tables.achievements.length, 1);
  mockFetch(() => jsonRes({ code: 0, data: { tasks: [], xp: {}, streak: {}, yaya: {} } }));
  const today = await apiRequest('/api/today');
  assert.deepEqual(Object.keys(today).sort(), ['streak', 'tasks', 'xp', 'yaya']);
  assert.equal(new URL(lastReq.url, 'https://example.test').searchParams.has('xp_events_today'), true);
});

test('云表：反馈写入与汇总', async () => {
  mockFetch(() => { throw new Error('不应请求后端'); });
  const res = await apiRequest('/api/feedback', { method: 'POST', body: { category: 'chat', content: '  很好  ' } });
  assert.equal(typeof res.id, 'number');
  const summary = await apiRequest('/api/feedback/summary');
  assert.equal(summary.total, 1);
  assert.equal(summary.recent[0].content, '很好');
  assert.equal(summary.by_category.length, 6);
});
