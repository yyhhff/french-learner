// views/audio.js：ASR 热词/上下文组装 与 MediaRecorder mime 选择 纯逻辑测试（TASK-0099）。
// buildAsrHints/buildAsrContext 只读 state（注入还原）；pickMimeType 需 window/MediaRecorder 桩；
// checkAsr 首调缓存——用「真→改假→仍真」钉缓存语义，再用查询串新模块实例钉失败路径。
import test from 'node:test';
import assert from 'node:assert/strict';
import { buildAsrContext, buildAsrHints, checkAsr, pickMimeType } from '../js/views/audio.js';
import { state } from '../js/store.js'; // audio.js 内部使用的同一 state 实例

const LOG_BACKUP = state.chatLog;
const CARDS_BACKUP = state.cards;
test.after(() => { state.chatLog = LOG_BACKUP; state.cards = CARDS_BACKUP; });

/* ---------- buildAsrHints：热词（去单字母、小写去重、限 40） ---------- */

test('buildAsrHints: 对话 + 生词卡取词，省文符拆分、单字母丢弃、小写去重、按插入序拼接', () => {
  state.chatLog = [{ fr: "J'ai mangé" }, { fr: 'Bonjour monde' }];
  state.cards = [{ word: 'café' }, { word: 'café' }]; // 重复卡 → 去重
  assert.equal(buildAsrHints(), 'ai mangé bonjour monde café');
});

test('buildAsrHints: 40 词上限（避免长提示稀释偏置）', () => {
  // 注意：add() 按 [^\p{L}]+ 切词——数字会被当分隔符，夹具必须全字母
  const L = 'abcdefghijklmnopqrstuvwxyz';
  state.chatLog = [];
  state.cards = Array.from({ length: 45 }, (_, i) => ({ word: L[i % 26] + 'q' + L[Math.floor(i / 26)] }));
  const hints = buildAsrHints();
  assert.equal(hints.split(' ').length, 40);
  assert.ok(hints.startsWith('aqa'));
  assert.ok(!hints.includes('oqb')); // 第 41~45 个词被截断
});

test('buildAsrHints: 空态安全（无对话无卡 → 空串）', () => {
  state.chatLog = [];
  state.cards = [];
  assert.equal(buildAsrHints(), '');
});

/* ---------- buildAsrContext：前一句整句作 ASR 上下文 ---------- */

test('buildAsrContext: 取最后一条非空 fr，限 200 字符', () => {
  state.chatLog = [{ fr: '' }, { fr: 'a'.repeat(300) }, { fr: 'Dernière phrase.' }];
  assert.equal(buildAsrContext(), 'Dernière phrase.');
  state.chatLog = [{ fr: 'b'.repeat(300) }];
  assert.equal(buildAsrContext().length, 200);
});

test('buildAsrContext: 全空对话 → 空串', () => {
  state.chatLog = [{ fr: '' }, { fr: null }];
  assert.equal(buildAsrContext(), '');
  state.chatLog = [];
  assert.equal(buildAsrContext(), '');
});

/* ---------- pickMimeType：按候选序选第一个支持的容器 ---------- */

const REAL_WINDOW = globalThis.window;
const REAL_MR = globalThis.MediaRecorder;
test.after(() => {
  if (REAL_WINDOW === undefined) delete globalThis.window; else globalThis.window = REAL_WINDOW;
  if (REAL_MR === undefined) delete globalThis.MediaRecorder; else globalThis.MediaRecorder = REAL_MR;
});

test('pickMimeType: 候选序命中第一个支持的（webm opus 优先）', () => {
  globalThis.window = globalThis;
  globalThis.MediaRecorder = { isTypeSupported: t => t.startsWith('audio/webm') };
  assert.equal(pickMimeType(), 'audio/webm;codecs=opus');
});

test('pickMimeType: 全不支持 → 空串（调用方回退无参数构造）', () => {
  globalThis.window = globalThis;
  globalThis.MediaRecorder = { isTypeSupported: () => false };
  assert.equal(pickMimeType(), '');
});

test('pickMimeType: 浏览器无 MediaRecorder → 空串（window.MediaRecorder 短路）', () => {
  globalThis.window = globalThis;
  delete globalThis.MediaRecorder;
  assert.equal(pickMimeType(), '');
});

/* ---------- checkAsr：首调探测 + 结果缓存 ---------- */

const REAL_FETCH = globalThis.fetch;
test.after(() => { globalThis.fetch = REAL_FETCH; });

test('checkAsr: 首调成功 → true；再调即使探测端点挂了也吃缓存 → true', async () => {
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ code: 0, data: { available: true } }) });
  assert.equal(await checkAsr(), true);
  globalThis.fetch = async () => { throw new TypeError('fetch failed'); };
  assert.equal(await checkAsr(), true); // asrAvailable 已缓存，不再发请求
});

test('checkAsr: 全新模块实例（查询串隔离）+ 探测网络失败 → false', async () => {
  globalThis.fetch = async () => { throw new TypeError('fetch failed'); };
  const fresh = await import('../js/views/audio.js?probe=fail');
  assert.equal(await fresh.checkAsr(), false);
});

test('checkAsr: 全新模块实例 + 业务错误信封（code!==0 → null）→ 视为不可用 false', async () => {
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ code: 1, message: 'down' }) });
  const fresh = await import('../js/views/audio.js?probe=bizerr');
  assert.equal(await fresh.checkAsr(), false);
});
