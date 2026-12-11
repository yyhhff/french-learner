import assert from 'node:assert/strict';
import { test } from 'node:test';

let session = null;
let invited = false;
let getUserCalls = 0;
let lastMessages = [];
let lastVerifyParams = null;
// TASK-0132：真实 SDK 的 llm.models.list() 返回裸数组，不是 {data,error}。
// mock 必须如实返回裸数组，才能锁住 llmText 的正确解包（改回 {data} 解构则本测试红）。
let modelsResult = [{ id: 'test-model', disabled: false }];
let lastModel = null;

const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
  clear: () => store.clear()
};

const fake = {
  auth: {
    async getSession() { return { data: session, error: null }; },
    // 真实 SDK：session.user 不含 email；getUser 走 /auth/v1/user/me 在 relay 下必 401。
    // 本测试要断言 email 链路**从不**调用它。
    async getUser() { getUserCalls += 1; return { data: null, error: { kind: 'unauthenticated', status: 401 } }; },
    async signOut() { session = null; return { error: null }; },
    async sendOtp({ email }) {
      return { data: { verificationId: 'v1', isExistingUser: true, email }, error: null };
    },
    async verifyOtp(params) {
      lastVerifyParams = params;
      // 验码成功后 SDK 的 session.user 依然不含 email。
      session = { user: { id: 'uid-1' } };
      return { data: session, error: null };
    }
  },
  database: {
    async rpc() { return { data: invited, error: null }; }
  },
  llm: {
    models: {
      async list() { return modelsResult; }
    },
    chat: {
      completions: {
        create: async function* ({ model, messages }) {
          lastModel = model;
          lastMessages = messages;
          yield { choices: [{ delta: { role: 'assistant', content: '' } }] };
          yield { choices: [{ delta: { content: 'Bonjour' } }] };
          yield { choices: [{ delta: { content: ' !' } }] };
        }
      }
    }
  }
};

globalThis.window = {
  YAYA_CLOUD_CONFIG: {
    endpoint: 'https://example.test',
    oauthRelayBaseUrl: 'https://relay.test',
    publishableKey: 'pk-test'
  }
};
let lastSdkConfig = null;
globalThis.WorkBuddyCloud = {
  createWorkBuddyCloud: (config) => { lastSdkConfig = config; return fake; }
};

const m = await import(`../js/cloud.js?t=${Date.now()}`);

assert.deepEqual(await m.requireInvitedUser(), { ok: false, reason: 'login' });

// 未持久化邮箱时（例如旧会话）返回 no-email，主入口会重定向到登录页重新验码。
session = { user: { id: 'uid-1' } };
assert.equal(session.user.email, undefined);
assert.equal((await m.requireInvitedUser()).reason, 'no-email');

// 验码成功链路：pending.email → rememberCloudEmail(uid 绑定) → 刷新后 sessionEmail/闸门读到邮箱。
m.rememberCloudEmail(session, '  Invited@Example.com ');
const saved = JSON.parse(store.get('yaya_cloud_email'));
assert.deepEqual(saved, { uid: 'uid-1', email: 'invited@example.com' });
assert.equal(m.sessionEmail(session), 'invited@example.com'); // 同步读取，返回字符串不是 Promise
assert.equal(m.sessionEmail(), 'invited@example.com');        // 无参也能用
assert.equal(typeof m.sessionEmail(session), 'string');
invited = false;
assert.equal((await m.requireInvitedUser()).reason, 'not-invited');
invited = true;
const gate = await m.requireInvitedUser();
assert.equal(gate.ok, true);
assert.equal(gate.email, 'invited@example.com');
assert.ok(m.cloudUidNumber('uid-1') > 0);

// 多用户串号防护：uid 不匹配读不到别人的邮箱。
assert.equal(m.sessionEmail({ user: { id: 'other-uid' } }), '');
assert.equal((await m.requireInvitedUser()).ok, true);

// 发码返回不暴露 isExistingUser；SDK 内部仍能拿到该位以选择 signIn/signUp。
const pending = await m.sendEmailCode('invited@example.com');
assert.deepEqual(Object.keys(pending).sort(), ['email', 'verificationId']);
assert.equal(pending.isExistingUser, undefined);
assert.equal(await m.verifyEmailCode(pending, '123456'), session);
assert.equal(lastVerifyParams.isExistingUser, true);

// 退出登录清空本地邮箱，避免下一个账号串号。
await m.signOut();
assert.equal(store.size, 0);
assert.equal(store.has('yaya_cloud_email'), false);
assert.equal(m.sessionEmail({ user: { id: 'uid-1' } }), '');

// 全链路不应触发 getUser（它经 relay 必 401）。
assert.equal(getUserCalls, 0);

const text = await m.llmText({ system: '你是法语老师', prompt: '重述这句话' });
assert.equal(text, 'Bonjour !');
assert.equal(lastMessages[0].role, 'system');
assert.equal(lastMessages[1].role, 'user');
// TASK-0132 契约锁：裸数组（含 disabled 标记）必须取到正确 model.id 并传给 create；
// 旧代码把裸数组解构成 {data} 会拿到 undefined → 这里必红，防回归。
assert.equal(lastModel, 'test-model');

// TASK-0132 降级路径：models.list() 返回空数组 → 抛"暂时没有可用的模型"，不崩在 .find。
modelsResult = [];
await assert.rejects(
  () => m.llmText({ system: 'x', prompt: 'y' }),
  /暂时没有可用的模型/
);
modelsResult = [{ id: 'test-model', disabled: false }];

// disabled:true 的模型被跳过，取下一个可用模型。
modelsResult = [{ id: 'off', disabled: true }, { id: 'on' }];
await m.llmText({ system: 'x', prompt: 'y' });
assert.equal(lastModel, 'on'); // disabled 字段服务端未显式给出时 model.id 仍可用
modelsResult = [{ id: 'test-model', disabled: false }];

// TASK-0133：语义判定传模型偏好时按优先级选；偏好全缺失回退原首模型；
// 不传 model 的聊天/翻译路径行为完全不变（仍取首个可用模型）。
modelsResult = [{ id: 'auto' }, { id: 'deepseek-v4.1-flash' }, { id: 'hy4flash-free' }];
await m.llmText({ system: 'x', prompt: 'y', model: ['deepseek-v4.1-flash', 'fast-model'] });
assert.equal(lastModel, 'deepseek-v4.1-flash');
await m.llmText({ system: 'x', prompt: 'y', model: ['not-available'] });
assert.equal(lastModel, 'auto'); // 偏好缺失 → 回退原首模型
await m.llmText({ system: 'x', prompt: 'y' });
assert.equal(lastModel, 'auto'); // 未传偏好 → 原有行为不变
modelsResult = [{ id: 'test-model', disabled: false }];

// ===== TASK-0119：relay fetch 包装器行为级用例 =====
// getCloud() 已被上面的闸门用例触发，SDK 应收到我们注入的 fetch 包装器。
assert.ok(lastSdkConfig && typeof lastSdkConfig.fetch === 'function', 'SDK 应收到 fetch 包装器');
const relayFetch = lastSdkConfig.fetch;
const relayBase = 'https://example.test';
const captured = [];
const nativeFetch = globalThis.fetch;

function stubFetch(input, init) {
  captured.push({ input, init });
  return Promise.resolve({ ok: true, status: 200 });
}

test('relay 非 auth 路径把 Authorization 移入自定义头并删除原 Authorization', async () => {
  globalThis.fetch = stubFetch;
  try {
    await relayFetch(relayBase + '/.cloud/database/rest/rpc/is_invited', {
      method: 'POST',
      headers: {
        Authorization: 'Bearer sdk-token-123',
        'Content-Type': 'application/json',
        'x-wb-webapp-access-key': 'pk-test'
      }
    });
    const last = captured[captured.length - 1];
    const h = new Headers(last.init.headers);
    assert.equal(h.get('authorization'), null);
    assert.equal(h.get('x-yaya-cloud-token'), 'sdk-token-123');
    assert.equal(h.get('content-type'), 'application/json');
    assert.equal(h.get('x-wb-webapp-access-key'), 'pk-test');
    assert.equal(last.init.method, 'POST');
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('relay 非 auth 路径兼容 Headers 对象入参', async () => {
  globalThis.fetch = stubFetch;
  try {
    const sdkHeaders = new Headers({ Authorization: 'Bearer sdk-token-789' });
    sdkHeaders.set('x-wb-webapp-access-key', 'pk-test');
    await relayFetch(relayBase + '/.cloud/database/rest/rpc/is_invited', { headers: sdkHeaders });
    const last = captured[captured.length - 1];
    const h = new Headers(last.init.headers);
    assert.equal(h.get('authorization'), null);
    assert.equal(h.get('x-yaya-cloud-token'), 'sdk-token-789');
    assert.equal(h.get('x-wb-webapp-access-key'), 'pk-test');
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('auth 路径不动 Authorization', async () => {
  globalThis.fetch = stubFetch;
  try {
    await relayFetch(relayBase + '/.cloud/auth/v1/verification', {
      headers: { Authorization: 'Bearer sdk-token-123' }
    });
    const last = captured[captured.length - 1];
    const h = new Headers(last.init.headers);
    assert.equal(h.get('authorization'), 'Bearer sdk-token-123');
    assert.equal(h.get('x-yaya-cloud-token'), null);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('非 relay 外部 URL 不动', async () => {
  globalThis.fetch = stubFetch;
  try {
    await relayFetch('https://relay.test/oauth/token', {
      headers: { Authorization: 'Bearer ext-token' }
    });
    const last = captured[captured.length - 1];
    const h = new Headers(last.init.headers);
    assert.equal(h.get('authorization'), 'Bearer ext-token');
    assert.equal(h.get('x-yaya-cloud-token'), null);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('relay 非 auth 路径兼容 Request 对象输入', async () => {
  globalThis.fetch = stubFetch;
  try {
    const req = new Request(relayBase + '/.cloud/database/rest/rpc/is_invited', {
      headers: { Authorization: 'Bearer sdk-token-456' }
    });
    await relayFetch(req);
    const last = captured[captured.length - 1];
    assert.ok(last.input instanceof Request);
    const h = new Headers(last.input.headers);
    assert.equal(h.get('authorization'), null);
    assert.equal(h.get('x-yaya-cloud-token'), 'sdk-token-456');
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('relay 非 auth 路径无 Authorization 时不写自定义头', async () => {
  globalThis.fetch = stubFetch;
  try {
    await relayFetch(relayBase + '/.cloud/llm/v1/chat/completions', {
      headers: { Accept: 'text/event-stream' }
    });
    const last = captured[captured.length - 1];
    const h = new Headers(last.init.headers);
    assert.equal(h.get('authorization'), null);
    assert.equal(h.get('x-yaya-cloud-token'), null);
    assert.equal(h.get('accept'), 'text/event-stream');
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

console.log('cloud.test.mjs: all checks passed');
