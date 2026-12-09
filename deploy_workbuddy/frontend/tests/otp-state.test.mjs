// TASK-0120：验码态持久化 / 限流不清凭证 / 60 秒防抖的行为级集成测试。
// 直接加载真实 cloud.js + cloud-login.js（临时目录里保留原相对 import），
// 只替换底层云 SDK 与 DOM，避免 fake 与实现各写一套逻辑而漏掉真实断点。
// 两个 tests 目录各放一份完全相同的镜像。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, '..', 'js');
const tmp = mkdtempSync(join(tmpdir(), 'yaya-otp-state-'));
writeFileSync(join(tmp, 'package.json'), '{"type":"module"}');
writeFileSync(join(tmp, 'cloud.js'), readFileSync(join(SRC, 'cloud.js')));
const loginSrc = readFileSync(join(SRC, 'cloud-login.js'), 'utf8');
writeFileSync(join(tmp, 'cloud-login.js'), loginSrc);
process.on('exit', () => {
  try { rmSync(tmp, { recursive: true, force: true }); } catch (e) { /* 清理失败不影响断言 */ }
});

const OTP_KEY = 'yaya_pending_otp';
const EMAIL = 'invited@example.com';

function makeStore(seed) {
  const map = new Map();
  if (seed) map.set(OTP_KEY, JSON.stringify(seed));
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    has: (k) => map.has(k),
    raw: (k) => map.get(k) || null
  };
}

let state = null;
let sessionStore = null;
let localStore = null;

const sdk = {
  auth: {
    async getSession() { state.getSessionCalls += 1; return { data: state.session, error: null }; },
    async sendOtp({ email }) {
      state.sendCalls += 1;
      if (state.sendError) throw state.sendError;
      return { data: { verificationId: 'v-live', isExistingUser: true, email }, error: null };
    },
    async verifyOtp(params) {
      state.verifyCalls += 1;
      state.verifyParams = params;
      if (state.verifyError) throw state.verifyError;
      state.session = { user: { id: 'uid-1' } };
      return { data: state.session, error: null };
    },
    async signOut() { state.signOutCalls += 1; state.session = null; return { error: null }; }
  },
  database: { async rpc() { return { data: state.invited, error: null }; } },
  llm: {
    models: { async list() { return { data: [], error: null }; } },
    chat: { completions: { create: async function* () { /* 本任务不测 LLM */ } } }
  }
};

globalThis.WorkBuddyCloud = { createWorkBuddyCloud: () => sdk };

function makeNode(tag, byId) {
  const node = {
    tagName: String(tag).toUpperCase(),
    children: [],
    className: '',
    textContent: '',
    value: '',
    disabled: false,
    listeners: {},
    setAttribute() {},
    append(...kids) { this.children.push(...kids); },
    appendChild(kid) { this.children.push(kid); return kid; },
    prepend(kid) { this.children.unshift(kid); return kid; },
    replaceChildren(...kids) { this.children = kids; },
    addEventListener(type, fn) { this.listeners[type] = fn; }
  };
  let id = '';
  Object.defineProperty(node, 'id', {
    get() { return id; },
    set(v) { id = String(v); byId.set(id, node); }
  });
  return node;
}

function reset(options = {}) {
  state = {
    session: options.session || null,
    invited: options.invited !== false,
    sendError: options.sendError || null,
    verifyError: options.verifyError || null,
    verifyParams: null,
    verifyCalls: 0,
    sendCalls: 0,
    getSessionCalls: 0,
    signOutCalls: 0,
    replaced: [],
    unloadHandlers: {}
  };
  sessionStore = makeStore(options.pending);
  localStore = makeStore(null);
  globalThis.sessionStorage = sessionStore;
  globalThis.localStorage = localStore;
  const byId = new Map();
  const card = makeNode('div', byId);
  card.className = 'auth-card';
  globalThis.document = {
    createElement(tag) { return makeNode(tag, byId); },
    querySelector(sel) { return sel === '.auth-card' ? card : null; },
    getElementById(id) { return byId.get(id) || null; }
  };
  globalThis.location = {
    search: options.search || '',
    replace(to) { state.replaced.push(to); }
  };
  globalThis.window = {
    YAYA_CLOUD_CONFIG: {
      endpoint: 'https://example.test',
      oauthRelayBaseUrl: 'https://relay.test',
      publishableKey: 'pk-test'
    },
    addEventListener(type, fn) { state.unloadHandlers[type] = fn; }
  };
  return { card, byId, sendBtn: null, verifyBtn: null };
}

let instance = 0;
async function loadLogin(ctx) {
  await import(pathToFileURL(join(tmp, 'cloud-login.js')).href + `?v=${++instance}`);
  await new Promise((resolve) => setImmediate(resolve));
  ctx.sendBtn = ctx.card.children.find(
    (n) => n.tagName === 'BUTTON' && /^(获取验证码|重新发送)/.test(n.textContent)
  );
  ctx.verifyBtn = ctx.card.children.find((n) => n.tagName === 'BUTTON' && n.textContent === '登录，继续学');
  assert.ok(ctx.sendBtn && ctx.verifyBtn, '登录表单必须渲染完整');
  return ctx;
}

function message(ctx) {
  const box = ctx.byId.get('authMsg');
  return box ? box.textContent : '';
}

function validPending(overrides = {}) {
  return {
    email: EMAIL,
    verificationId: 'v-restored',
    isExistingUser: false,
    issuedAt: Date.now(),
    ...overrides
  };
}

/* ---------- 行为断言 ---------- */

test('发码成功：把 verificationId / isExistingUser 写入 sessionStorage，并解锁输入', async () => {
  const ctx = reset();
  await loadLogin(ctx);
  assert.equal(ctx.byId.get('cloudCode').disabled, true, '未发码前验证码框保持禁用');
  ctx.byId.get('cloudEmail').value = EMAIL;
  await ctx.sendBtn.listeners.click();
  assert.equal(state.sendCalls, 1);
  const saved = JSON.parse(sessionStore.raw(OTP_KEY));
  assert.equal(saved.email, EMAIL);
  assert.equal(saved.verificationId, 'v-live');
  assert.equal(saved.isExistingUser, true);
  assert.ok(saved.issuedAt > 0);
  assert.equal(ctx.byId.get('cloudCode').disabled, false, '发码成功后验证码框解锁');
  assert.equal(ctx.verifyBtn.disabled, false, '发码成功后登录按钮解锁');
});

test('429 失败后不清空已有凭证，输入仍可用', async () => {
  const ctx = reset({
    pending: validPending({ verificationId: 'v-kept' }),
    sendError: Object.assign(new Error('rate_limited'), { status: 429 })
  });
  await loadLogin(ctx);
  // 邮箱框空着时无从判断归属，保持禁用；填入凭据对应邮箱后按邮箱恢复解锁。
  assert.equal(ctx.byId.get('cloudCode').disabled, true);
  ctx.byId.get('cloudEmail').value = EMAIL;
  ctx.byId.get('cloudEmail').listeners.input();
  assert.equal(ctx.byId.get('cloudCode').disabled, false, '已有凭证时按当前邮箱解锁');
  await ctx.sendBtn.listeners.click();
  assert.match(message(ctx), /验证码发送失败/);
  assert.equal(JSON.parse(sessionStore.raw(OTP_KEY)).verificationId, 'v-kept', '429 不得清掉旧凭证');
  assert.equal(ctx.byId.get('cloudCode').disabled, false, '限流失败后仍可继续填码');
  assert.equal(ctx.verifyBtn.disabled, false, '限流失败后登录按钮仍可用');
});

test('改邮箱按新邮箱重判：按钮文案与解锁状态随之变化', async () => {
  const ctx = reset({ pending: validPending() });
  await loadLogin(ctx);
  assert.equal(ctx.sendBtn.textContent, '获取验证码');
  ctx.byId.get('cloudEmail').value = EMAIL;
  ctx.byId.get('cloudEmail').listeners.input();
  assert.equal(ctx.sendBtn.textContent, '重新发送', '有本邮箱凭证时提示可重发');
  assert.equal(ctx.byId.get('cloudCode').disabled, false);
  ctx.byId.get('cloudEmail').value = 'other@example.com';
  ctx.byId.get('cloudEmail').listeners.input();
  assert.equal(ctx.sendBtn.textContent, '获取验证码');
  assert.equal(ctx.byId.get('cloudCode').disabled, true, '新邮箱无凭证必须重新锁住');
  assert.equal(sessionStore.has(OTP_KEY), false, '不匹配的凭证被清除');
});

test('loadPendingOtp: 超过 15 分钟返回 null 并清除凭证', async () => {
  reset({ pending: validPending({ issuedAt: Date.now() - 16 * 60 * 1000 }) });
  const cloud = await import(pathToFileURL(join(tmp, 'cloud.js')).href + `?v=${++instance}`);
  assert.equal(cloud.loadPendingOtp(EMAIL), null);
  assert.equal(sessionStore.has(OTP_KEY), false, '过期凭证必须清除，不能留给下一次登录');
});

test('loadPendingOtp: 邮箱不匹配返回 null 并清除凭证', async () => {
  reset({ pending: validPending() });
  const cloud = await import(pathToFileURL(join(tmp, 'cloud.js')).href + `?v=${++instance}`);
  assert.equal(cloud.loadPendingOtp('other@example.com'), null);
  assert.equal(sessionStore.has(OTP_KEY), false, '串号凭证必须清除');
  assert.equal(cloud.loadPendingOtp(EMAIL), null);
});

test('验码提交从 sessionStorage 恢复，不依赖内存 pending；成功后清除凭证', async () => {
  const ctx = reset({ pending: validPending({ verificationId: 'v-restored', isExistingUser: false }) });
  await loadLogin(ctx);
  ctx.byId.get('cloudEmail').value = EMAIL;
  ctx.byId.get('cloudCode').value = '123456';
  await ctx.verifyBtn.listeners.click();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(state.sendCalls, 0, '刷新回来不需要重新发码');
  assert.equal(state.verifyCalls, 1);
  assert.equal(state.verifyParams.email, EMAIL);
  assert.equal(state.verifyParams.verificationId, 'v-restored', '必须使用持久化凭证');
  assert.equal(state.verifyParams.isExistingUser, false, 'isExistingUser 必须从恢复对象透传');
  assert.equal(sessionStore.has(OTP_KEY), false, '验码成功后凭证一次性消费');
  assert.deepEqual(state.replaced, ['/']);
});

test('验码明确失败：保留凭证让用户重输码', async () => {
  const ctx = reset({
    pending: validPending({ verificationId: 'v-kept' }),
    verifyError: Object.assign(new Error('bad otp'), { status: 400 })
  });
  await loadLogin(ctx);
  ctx.byId.get('cloudEmail').value = EMAIL;
  ctx.byId.get('cloudCode').value = '000000';
  await ctx.verifyBtn.listeners.click();
  assert.match(message(ctx), /验证码不对或已过期/);
  assert.equal(JSON.parse(sessionStore.raw(OTP_KEY)).verificationId, 'v-kept', '错码不清除凭证');
  assert.equal(ctx.verifyBtn.disabled, false, '失败后按钮恢复可重试');
});

test('发码按钮：点击后 60 秒倒计时，逐秒刷新文案，结束恢复可用', async () => {
  const ctx = reset();
  await loadLogin(ctx);
  ctx.byId.get('cloudEmail').value = EMAIL;
  const realSetInterval = globalThis.setInterval;
  const realClearInterval = globalThis.clearInterval;
  const realNow = Date.now;
  let tick = null;
  let cleared = 0;
  let now = realNow();
  globalThis.setInterval = (fn) => { tick = fn; return { unref() {} }; };
  globalThis.clearInterval = () => { cleared += 1; };
  Date.now = () => now;
  try {
    await ctx.sendBtn.listeners.click();
    assert.equal(ctx.sendBtn.disabled, true, '点击后立刻禁用，杜绝重复发码');
    assert.equal(ctx.sendBtn.textContent, '重新发送 (60s)');
    now += 30000;
    tick();
    assert.equal(ctx.sendBtn.textContent, '重新发送 (30s)');
    now += 30000;
    tick();
    assert.equal(ctx.sendBtn.textContent, '重新发送');
    assert.equal(ctx.sendBtn.disabled, false, '倒计时结束恢复按钮');
    assert.ok(cleared > 0, '结束后必须清掉 interval');
  } finally {
    globalThis.setInterval = realSetInterval;
    globalThis.clearInterval = realClearInterval;
    Date.now = realNow;
  }
});

test('页面卸载清理倒计时 interval', async () => {
  const ctx = reset();
  await loadLogin(ctx);
  ctx.byId.get('cloudEmail').value = EMAIL;
  const realSetInterval = globalThis.setInterval;
  const realClearInterval = globalThis.clearInterval;
  let cleared = 0;
  globalThis.setInterval = () => ({ unref() {} });
  globalThis.clearInterval = () => { cleared += 1; };
  try {
    await ctx.sendBtn.listeners.click();
    assert.equal(ctx.sendBtn.disabled, true);
    assert.equal(typeof state.unloadHandlers.pagehide, 'function');
    state.unloadHandlers.pagehide();
    assert.ok(cleared > 0, 'pagehide 必须停表，避免卸载后回调操作已销毁 DOM');
    state.unloadHandlers.beforeunload();
    assert.equal(cleared, 1, '重复卸载不应重复 clearInterval');
  } finally {
    globalThis.setInterval = realSetInterval;
    globalThis.clearInterval = realClearInterval;
  }
});
