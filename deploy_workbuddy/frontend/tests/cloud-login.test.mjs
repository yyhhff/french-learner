// TASK-0117 返工：登录页死循环根治 + isInvited 误报文案的行为回归测试。
// cloud-login.js 是带顶层副作用（boot()）的入口模块，直接从仓库路径 import 会
// 拉起真实 cloud.js 并污染全局。这里把源码里的 './cloud.js' 重定向到临时目录的
// fake cloud.mjs，再用最小 DOM mock 驱动 boot() 与按钮回调，做真实行为断言
// （不只是源码文本断言）。两个测试目录各放一份完全相同的镜像。
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const LOGIN_SRC_PATH = join(HERE, '..', 'js', 'cloud-login.js');
const loginSrc = readFileSync(LOGIN_SRC_PATH, 'utf8');

/* ---------- 源码契约：关键语句存在且顺序正确（行为测试更权威，此处给出精确定位） ---------- */

test('TASK-0117 返工契约: boot 校验缓存 + 先持久化再判名单 + 三段文案齐备', () => {
  assert.match(loginSrc, /sessionEmail\(existing\)/, 'boot 必须用 sessionEmail(existing) 校验本地缓存');
  assert.match(loginSrc, /await signOut\(\)\.catch/, '残缺态 signOut 失败也必须继续渲染表单');
  assert.match(loginSrc, /验证码不对或已过期，重新试一次吧～/, '验码失败原文案必须保留');
  assert.match(loginSrc, /暂时无法确认邀请资格，请稍后再试～/, '名单查询失败必须有独立文案');
  assert.match(loginSrc, /这个邮箱不在邀请名单里，暂时不能进入呀呀。/, '未受邀分支文案不得改动');
  const iRemember = loginSrc.indexOf('rememberCloudEmail(session, email);');
  const iInvited = loginSrc.indexOf('isInvited(email);');
  assert.ok(iRemember > 0 && iInvited > 0 && iRemember < iInvited,
    'rememberCloudEmail 必须在 isInvited 之前，否则名单 RPC 抛错会留下残缺态');
});

test('TASK-0118 契约: 验码成功复用 verifyOtp 返回的 session，getSession 仅作缺失兜底', () => {
  const iVerify = loginSrc.indexOf('session = await verifyEmailCode(active, token);');
  const iRemember = loginSrc.indexOf('rememberCloudEmail(session, email);');
  assert.ok(iVerify > 0 && iRemember > iVerify, '必须用 verifyEmailCode 的返回值绑定邮箱');
  assert.match(loginSrc, /if \(!session\) \{\s*session = await getSession\(\)\.catch\(\(\) => null\);\s*\}/,
    'getSession 只允许在 session 缺失时兜底，且必须吞掉异常');
  assert.match(loginSrc, /if \(existing && sessionEmail\(existing\) && !sessionError\)/,
    '只有无错误的完整登录态才允许跳转');
  assert.equal((loginSrc.match(/await getSession\(\)/g) || []).length, 2,
    '成功路径不得再调 getSession；只允许 boot 与缺失兜底两处');
});

/* ---------- 最小 DOM / 云服务 mock ---------- */

const FAKE_CLOUD = `
export async function getSession() { return globalThis.__cloudTest.api.getSession(); }
export function sessionEmail(session) { return globalThis.__cloudTest.api.sessionEmail(session); }
export function rememberCloudEmail(session, email) { return globalThis.__cloudTest.api.rememberCloudEmail(session, email); }
export async function sendEmailCode(email) { return globalThis.__cloudTest.api.sendEmailCode(email); }
export async function verifyEmailCode(pending, token) { return globalThis.__cloudTest.api.verifyEmailCode(pending, token); }
export async function isInvited(email) { return globalThis.__cloudTest.api.isInvited(email); }
export async function signOut() { return globalThis.__cloudTest.api.signOut(); }
export function loadPendingOtp(email) { return globalThis.__cloudTest.api.loadPendingOtp(email); }
export function clearPendingOtp() { return globalThis.__cloudTest.api.clearPendingOtp(); }
`;

const tmp = mkdtempSync(join(tmpdir(), 'yaya-cloud-login-'));
writeFileSync(join(tmp, 'cloud.mjs'), FAKE_CLOUD);
const patched = loginSrc.replace(/from '\.\/cloud\.js(?:\?v=\d+)?'/, "from './cloud.mjs'");
assert.notEqual(patched, loginSrc, 'cloud-login.js 的 import 路径变了，请同步本测试的重写规则');
const patchedPath = join(tmp, 'cloud-login.mjs');
writeFileSync(patchedPath, patched);
after(() => {
  try { rmSync(tmp, { recursive: true, force: true }); } catch (e) { /* 清理失败不影响断言 */ }
});

let instance = 0;

function makePendingStorage(initial) {
  const map = new Map();
  if (initial) {
    map.set('yaya_pending_otp', JSON.stringify({
      email: initial.email,
      verificationId: initial.verificationId || 'v-restored',
      isExistingUser: initial.isExistingUser !== false,
      issuedAt: initial.issuedAt ?? Date.now()
    }));
  }
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    has: (k) => map.has(k)
  };
}

function makeNode(tag, byId) {
  const node = {
    tagName: String(tag).toUpperCase(),
    children: [],
    className: '',
    textContent: '',
    value: '',
    disabled: false,
    htmlFor: '',
    type: '',
    inputMode: '',
    autocomplete: '',
    placeholder: '',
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

function makeCtx(options = {}) {
  const byId = new Map();
  const card = makeNode('div', byId);
  card.className = 'auth-card';
  const pendingStorage = makePendingStorage(options.pending);
  globalThis.sessionStorage = pendingStorage;
  const state = {
    session: options.session ?? null,
    cache: options.cache ?? null, // { uid, email }
    invited: options.invited ?? true,
    verifyThrows: !!options.verifyThrows,
    verifyReturnsNull: !!options.verifyReturnsNull,
    getSessionThrows: options.getSessionThrows || null,
    invitedThrows: !!options.invitedThrows,
    order: [],
    signOutCalls: 0,
    getSessionCalls: 0,
    rememberCalls: 0,
    pendingClears: 0,
    replaced: []
  };
  const api = {
    async getSession() {
      state.order.push('getSession');
      state.getSessionCalls += 1;
      if (state.getSessionThrows) throw state.getSessionThrows;
      return state.session;
    },
    sessionEmail(session) {
      state.order.push('sessionEmail');
      const cached = state.cache;
      if (!cached) return '';
      const uid = session && session.user && session.user.id;
      if (uid && String(cached.uid) !== String(uid)) return '';
      return cached.email || '';
    },
    rememberCloudEmail(session, email) {
      state.order.push('rememberCloudEmail');
      state.rememberCalls += 1;
      const uid = session && session.user && session.user.id;
      if (!uid) return; // 与真实 cloud.js 一致：没有 uid 就不写缓存
      state.cache = { uid, email };
    },
    async sendEmailCode(email) {
      state.order.push('sendEmailCode');
      return { email, verificationId: 'v1' };
    },
    async verifyEmailCode(pending, token) {
      state.order.push('verifyEmailCode');
      if (state.verifyThrows) throw new Error('bad otp');
      if (state.verifyReturnsNull) return null;
      state.session = { user: { id: 'uid-1' } };
      return state.session;
    },
    async isInvited(email) {
      state.order.push('isInvited');
      if (state.invitedThrows) throw new Error('rpc unavailable');
      return state.invited;
    },
    async signOut() {
      state.order.push('signOut');
      state.signOutCalls += 1;
      state.session = null;
      state.cache = null;
      return {};
    },
    loadPendingOtp(email) {
      state.order.push('loadPendingOtp');
      const raw = pendingStorage.getItem('yaya_pending_otp');
      if (!raw) return null;
      const saved = JSON.parse(raw);
      if (String(saved.email).trim().toLowerCase() !== String(email).trim().toLowerCase()) {
        pendingStorage.removeItem('yaya_pending_otp');
        return null;
      }
      return saved;
    },
    clearPendingOtp() {
      state.order.push('clearPendingOtp');
      state.pendingClears += 1;
      pendingStorage.removeItem('yaya_pending_otp');
    }
  };
  globalThis.__cloudTest = { api, pendingStorage };
  globalThis.document = {
    createElement(tag) { return makeNode(tag, byId); },
    querySelector(sel) { return sel === '.auth-card' ? card : null; },
    getElementById(id) { return byId.get(id) || null; }
  };
  globalThis.location = {
    search: options.search || '',
    replace(to) { state.replaced.push(to); }
  };
  return { state, card, byId, location: globalThis.location };
}

async function loadLogin() {
  const url = pathToFileURL(patchedPath).href + `?v=${++instance}`;
  await import(url);
  // boot() 是顶层异步调用；fake API 全部立即 resolve，setImmediate 足以让微任务落定。
  await new Promise((resolve) => setImmediate(resolve));
}

function message(ctx) {
  const box = ctx.byId.get('authMsg');
  return box ? box.textContent : '';
}

function findButton(ctx, text) {
  return ctx.card.children.find((n) => n.tagName === 'BUTTON' && n.textContent === text);
}

function sendButton(ctx) {
  return ctx.card.children.find(
    (n) => n.tagName === 'BUTTON' && /^(获取验证码|重新发送)/.test(n.textContent)
  );
}

async function submitCode(ctx, email = 'invited@example.com', token = '123456') {
  const sendBtn = sendButton(ctx);
  const verifyBtn = findButton(ctx, '登录，继续学');
  assert.ok(sendBtn && verifyBtn, '登录表单未渲染完整');
  ctx.byId.get('cloudEmail').value = email;
  await sendBtn.listeners.click();
  ctx.byId.get('cloudCode').value = token;
  await verifyBtn.listeners.click();
  await new Promise((resolve) => setImmediate(resolve));
}

/* ---------- 行为断言 ---------- */

test('boot: session 存在但无本地邮箱缓存 → 不跳转、signOut、渲染登录表单（打断死循环）', async () => {
  const ctx = makeCtx({ session: { user: { id: 'uid-1' } }, cache: null });
  await loadLogin();
  assert.deepEqual(ctx.state.replaced, [], '残缺态绝不能跳首页，否则又被 no-email 踢回登录页');
  assert.equal(ctx.state.signOutCalls, 1, '必须清掉残缺 session');
  assert.ok(ctx.byId.has('cloudEmail'), '必须渲染登录表单让用户重新验码');
  assert.ok(ctx.byId.has('cloudCode'), '验证码输入框必须存在');
});

test('boot: session 存在且邮箱缓存 uid 匹配 → 跳 next，不清 session、不渲染表单', async () => {
  const ctx = makeCtx({
    session: { user: { id: 'uid-1' } },
    cache: { uid: 'uid-1', email: 'invited@example.com' },
    search: '?next=%2Freview'
  });
  await loadLogin();
  assert.deepEqual(ctx.state.replaced, ['/review'], '完整登录态保持原跳转行为');
  assert.equal(ctx.state.signOutCalls, 0);
  assert.equal(ctx.byId.has('cloudEmail'), false, '跳转态不应渲染登录表单');
});

test('boot: 缓存 uid 与 session 不匹配 → 视为残缺态，signOut 并重渲染', async () => {
  const ctx = makeCtx({
    session: { user: { id: 'uid-new' } },
    cache: { uid: 'uid-old', email: 'invited@example.com' }
  });
  await loadLogin();
  assert.deepEqual(ctx.state.replaced, []);
  assert.equal(ctx.state.signOutCalls, 1);
  assert.ok(ctx.byId.has('cloudEmail'));
});

test('验码成功 + isInvited 抛错: rememberCloudEmail 在前且缓存已写入，文案不再误报验证码错', async () => {
  const ctx = makeCtx({ session: null, invitedThrows: true });
  await loadLogin();
  await submitCode(ctx);
  const order = ctx.state.order;
  const iRemember = order.indexOf('rememberCloudEmail');
  const iInvited = order.indexOf('isInvited');
  assert.ok(iRemember >= 0 && iInvited >= 0 && iRemember < iInvited,
    `调用顺序错误: ${order.join(' -> ')}`);
  assert.equal(ctx.state.rememberCalls, 1);
  assert.deepEqual(ctx.state.cache, { uid: 'uid-1', email: 'invited@example.com' },
    '名单 RPC 失败也不能丢掉邮箱缓存');
  assert.equal(message(ctx), '暂时无法确认邀请资格，请稍后再试～');
  assert.doesNotMatch(message(ctx), /验证码不对/, '不得再误报验证码错');
  assert.deepEqual(ctx.state.replaced, []);
});

test('isInvited 抛错: 保留 session 供刷新重试，按钮恢复可用', async () => {
  const ctx = makeCtx({ session: null, invitedThrows: true });
  await loadLogin();
  const signOutsAfterBoot = ctx.state.signOutCalls; // boot 清理旧会话，与验码分支无关
  await submitCode(ctx);
  assert.equal(message(ctx), '暂时无法确认邀请资格，请稍后再试～');
  assert.equal(ctx.state.signOutCalls, signOutsAfterBoot, '名单查询失败不应额外 signOut');
  assert.ok(ctx.state.session, 'session 必须保留，刷新后可走云端权威判定');
  assert.equal(findButton(ctx, '登录，继续学').disabled, false, '按钮应恢复可用');
});

test('verifyEmailCode 失败: 保留原文案，不写缓存、不查名单、不清 session', async () => {
  const ctx = makeCtx({ session: null, verifyThrows: true });
  await loadLogin();
  const signOutsAfterBoot = ctx.state.signOutCalls;
  await submitCode(ctx);
  assert.equal(message(ctx), '验证码不对或已过期，重新试一次吧～');
  assert.equal(ctx.state.rememberCalls, 0);
  assert.equal(ctx.state.order.includes('isInvited'), false);
  assert.equal(ctx.state.signOutCalls, signOutsAfterBoot, '验码失败分支本身不得再 signOut');
});

test('isInvited 返回 false: signOut + 原「不在邀请名单」文案，不跳转', async () => {
  const ctx = makeCtx({ session: null, invited: false });
  await loadLogin();
  const signOutsAfterBoot = ctx.state.signOutCalls;
  await submitCode(ctx);
  assert.equal(message(ctx), '这个邮箱不在邀请名单里，暂时不能进入呀呀。');
  assert.equal(ctx.state.signOutCalls, signOutsAfterBoot + 1, '未受邀分支必须额外 signOut 一次');
  assert.equal(ctx.state.cache, null, 'signOut 必须清掉刚写入的邮箱缓存，否则 boot 会再跳首页形成新循环');
  assert.deepEqual(ctx.state.replaced, []);
});

test('全流程成功: 先写邮箱缓存，再跳 next', async () => {
  const ctx = makeCtx({ session: null, invited: true, search: '?next=%2Freview' });
  await loadLogin();
  const signOutsAfterBoot = ctx.state.signOutCalls;
  await submitCode(ctx);
  assert.equal(ctx.state.rememberCalls, 1);
  assert.deepEqual(ctx.state.replaced, ['/review']);
  assert.equal(ctx.state.signOutCalls, signOutsAfterBoot, '成功路径不得额外 signOut');
});

/* ---------- TASK-0118：旧会话 invalid_grant 修复的行为回归 ---------- */

test('boot: getSession 抛 invalid_grant → signOut 清残留、渲染表单、不跳转', async () => {
  const grantError = Object.assign(new Error('the session is invalid, expired or issued for another client'), {
    error: 'invalid_grant'
  });
  const ctx = makeCtx({
    session: { user: { id: 'uid-stale' } },
    cache: { uid: 'uid-stale', email: 'invited@example.com' },
    getSessionThrows: grantError,
    search: '?next=%2Freview'
  });
  await loadLogin();
  assert.equal(ctx.state.getSessionCalls, 1);
  assert.equal(ctx.state.signOutCalls, 1, '取 session 抛错也必须清掉 SDK 残留 session 与本地邮箱缓存');
  assert.equal(ctx.state.cache, null, '本地 email 缓存必须一并清掉');
  assert.deepEqual(ctx.state.replaced, [], '抛错态绝不能跳首页');
  assert.ok(ctx.byId.has('cloudEmail'), '必须渲染登录表单重新验码');
  assert.ok(ctx.byId.has('cloudCode'));
});

test('验码成功: 直接用 verifyEmailCode 返回的 session 绑定邮箱，不再调用 getSession', async () => {
  const ctx = makeCtx({ session: null });
  await loadLogin();
  const getSessionAfterBoot = ctx.state.getSessionCalls;
  await submitCode(ctx);
  assert.equal(ctx.state.getSessionCalls, getSessionAfterBoot,
    '验码成功路径不得再调 getSession，否则会触发旧会话续期的 invalid_grant');
  assert.deepEqual(ctx.state.cache, { uid: 'uid-1', email: 'invited@example.com' },
    '邮箱必须绑定到 verifyEmailCode 返回的 session.user.id');
  assert.equal(ctx.state.rememberCalls, 1);
  assert.deepEqual(ctx.state.replaced, ['/']);
});

test('verifyEmailCode 未返回 session: 兜底 getSession 并绑定其 user.id', async () => {
  const ctx = makeCtx({ session: null, verifyReturnsNull: true });
  await loadLogin();
  ctx.state.session = { user: { id: 'uid-fallback' } };
  await submitCode(ctx);
  assert.equal(ctx.state.getSessionCalls, 2, '只在 session 缺失时兜底读一次');
  assert.deepEqual(ctx.state.cache, { uid: 'uid-fallback', email: 'invited@example.com' });
  assert.deepEqual(ctx.state.replaced, ['/']);
});

test('兜底 getSession 抛 invalid_grant: 异常被吞掉，不误报登录不可用', async () => {
  const ctx = makeCtx({ session: null, verifyReturnsNull: true });
  await loadLogin();
  ctx.state.getSessionThrows = new Error('invalid_grant');
  await submitCode(ctx);
  assert.equal(ctx.state.getSessionCalls, 2);
  assert.equal(ctx.state.rememberCalls, 1, 'session 缺失也要调用 rememberCloudEmail（内部安全跳过）');
  assert.equal(ctx.state.cache, null);
  assert.deepEqual(ctx.state.replaced, ['/']);
  assert.doesNotMatch(message(ctx), /登录暂时不可用/, '兜底异常不能被外层 catch 误报');
});

test('回归: 真错码 / isInvited 失败 / 未受邀 signOut 三处文案与行为不变', async () => {
  const badCode = makeCtx({ session: null, verifyThrows: true });
  await loadLogin();
  await submitCode(badCode);
  assert.equal(message(badCode), '验证码不对或已过期，重新试一次吧～');
  assert.equal(badCode.state.rememberCalls, 0);
  assert.equal(badCode.state.order.includes('isInvited'), false);

  const rpcFail = makeCtx({ session: null, invitedThrows: true });
  await loadLogin();
  await submitCode(rpcFail);
  assert.equal(message(rpcFail), '暂时无法确认邀请资格，请稍后再试～');
  assert.ok(rpcFail.state.cache, 'RPC 失败也必须保留先写入的邮箱缓存');

  const notInvited = makeCtx({ session: null, invited: false });
  await loadLogin();
  const signOutsAfterBoot = notInvited.state.signOutCalls;
  await submitCode(notInvited);
  assert.equal(message(notInvited), '这个邮箱不在邀请名单里，暂时不能进入呀呀。');
  assert.equal(notInvited.state.signOutCalls, signOutsAfterBoot + 1);
  assert.deepEqual(notInvited.state.replaced, []);
});
