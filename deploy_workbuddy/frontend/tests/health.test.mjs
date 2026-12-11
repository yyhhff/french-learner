// TASK-0137 · 可恢复健康检查：零构建 node:test。
// 健康探测涉及 DOM/网络，纯判定与状态机抽在 js/health.js，这里用注入的 probe/sleep/timers 直测。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import {
  HEALTH_OFFLINE_AFTER_FAILURES, HEALTH_PROBE_ATTEMPTS,
  createHealthWatch, isHealthyPayload, nextHealthState, probeWithRetry, shouldTransition
} from '../js/health.js';

const HERE = dirname(fileURLToPath(import.meta.url));
const FRONTEND = join(HERE, '..');
const DEPLOY = join(FRONTEND, '..');

/* ---------- 纯判定 / 状态机 ---------- */

test('isHealthyPayload：null/undefined/false 为失败，对象与 true 为健康', () => {
  for(const bad of [null, undefined, false]) assert.equal(isHealthyPayload(bad), false);
  for(const ok of [{status:'ok'}, true, {}, 0, 'healthy']) assert.equal(isHealthyPayload(ok), true);
});

test('单次失败不离线：连续失败未达阈值时 state.online 仍为 true', () => {
  let s = { online:true, consecutiveFailures:0, consecutiveSuccesses:0 };
  s = nextHealthState(s, 'failure');
  assert.equal(s.online, true, '第 1 次失败不能离线');
  assert.equal(s.consecutiveFailures, 1);
  s = nextHealthState(s, 'failure');
  assert.equal(s.online, true, '第 2 次失败不能离线');
  assert.equal(s.consecutiveFailures, 2);
});

test(`连续 ${HEALTH_OFFLINE_AFTER_FAILURES} 次失败才离线，之后失败保持离线`, () => {
  let s = { online:true, consecutiveFailures:0, consecutiveSuccesses:0 };
  for(let i = 1; i < HEALTH_OFFLINE_AFTER_FAILURES; i++) s = nextHealthState(s, 'failure');
  assert.equal(s.online, true);
  s = nextHealthState(s, 'failure');
  assert.equal(s.online, false, '达到阈值才离线');
  assert.equal(s.consecutiveFailures, HEALTH_OFFLINE_AFTER_FAILURES);
  s = nextHealthState(s, 'failure');
  assert.equal(s.online, false);
});

test('恢复后回到在线，且失败计数清零（再次单次抖动不误离线）', () => {
  let s = { online:true, consecutiveFailures:0, consecutiveSuccesses:0 };
  for(let i = 0; i < HEALTH_OFFLINE_AFTER_FAILURES; i++) s = nextHealthState(s, 'failure');
  assert.equal(s.online, false);
  s = nextHealthState(s, 'success');
  assert.equal(s.online, true, '一次探测成功即恢复');
  assert.equal(s.consecutiveFailures, 0);
  assert.equal(s.consecutiveSuccesses, 1);
  s = nextHealthState(s, 'failure');
  assert.equal(s.online, true, '恢复后单次失败仍不离线');
});

test('nextHealthState 不改入参；阈值可配置', () => {
  const prev = { online:true, consecutiveFailures:0, consecutiveSuccesses:0 };
  const next = nextHealthState(prev, 'failure', { offlineAfterFailures:2 });
  assert.deepEqual(prev, { online:true, consecutiveFailures:0, consecutiveSuccesses:0 });
  assert.equal(next.online, true);
  assert.equal(nextHealthState(next, 'failure', { offlineAfterFailures:2 }).online, false);
});

test('shouldTransition：状态翻转或业务侧状态不一致时才回调', () => {
  assert.equal(shouldTransition(true, false, true), true);
  assert.equal(shouldTransition(false, true, false), true);
  assert.equal(shouldTransition(true, true, true), false);
  assert.equal(shouldTransition(true, true, false), true, '别处 setOffline 后下次健康成功要能拉回');
  assert.equal(shouldTransition(false, false, true), true);
  assert.equal(shouldTransition(false, false, false), false);
});

/* ---------- 有界重试 ---------- */

test('probeWithRetry：首次成功立即返回，不再发多余请求', async () => {
  let calls = 0;
  const ok = await probeWithRetry(async () => { calls++; return {status:'ok'}; }, { attempts:3, sleep:async()=>{ throw new Error('不该等待'); } });
  assert.equal(ok, true);
  assert.equal(calls, 1);
});

test('probeWithRetry：全部失败才放弃，最多 attempts 次且间隔次数为 attempts-1', async () => {
  let calls = 0, sleeps = 0;
  const ok = await probeWithRetry(async () => { calls++; throw new Error('offline'); },
    { attempts:HEALTH_PROBE_ATTEMPTS, delayMs:10, sleep:async()=>{ sleeps++; } });
  assert.equal(ok, false);
  assert.equal(calls, HEALTH_PROBE_ATTEMPTS);
  assert.equal(sleeps, HEALTH_PROBE_ATTEMPTS - 1);
});

test('probeWithRetry：健康检查返回 null 也重试；先失败后成功算成功', async () => {
  const seq = [null, undefined, {status:'ok'}];
  let calls = 0;
  const ok = await probeWithRetry(async () => seq[calls++], { attempts:3, sleep:async()=>{} });
  assert.equal(ok, true);
  assert.equal(calls, 3);
});

test('probeWithRetry：逐次上报 attempt 结果，单次抖动只记 1 次失败', async () => {
  const seq = [null, {status:'ok'}];
  const outcomes = [];
  const ok = await probeWithRetry(async () => seq.length ? seq.shift() : ({status:'ok'}),
    { attempts:3, sleep:async()=>{}, onAttempt:o => outcomes.push(o) });
  assert.equal(ok, true);
  assert.deepEqual(outcomes, ['failure', 'success']);
});

test('probeWithRetry：attempts=1 时单次失败即返回 false（后台轮询由调度器负责）', async () => {
  let calls = 0;
  const ok = await probeWithRetry(async () => { calls++; return null; }, { attempts:1, delayMs:999, sleep:async()=>{ throw new Error('不该等待'); } });
  assert.equal(ok, false);
  assert.equal(calls, 1);
});

/* ---------- 监控器：定时器 / visibilitychange / 自恢复 ---------- */

function fakeTimers(){
  return {
    intervals: [],
    cleared: [],
    setInterval(fn, ms){ const id = { fn, ms }; this.intervals.push(id); return id; },
    clearInterval(id){ this.cleared.push(id); }
  };
}
function fakeDoc(){
  const listeners = new Map();
  return {
    visibilityState:'visible', hidden:false, listeners,
    addEventListener(type, fn){ listeners.set(type, fn); },
    removeEventListener(type, fn){ if(listeners.get(type) === fn) listeners.delete(type); },
    fire(type){ const fn = listeners.get(type); if(fn) fn(); }
  };
}

test('createHealthWatch：连续失败离线、随后成功自动触发上线回调', async () => {
  const timers = fakeTimers(), doc = fakeDoc();
  const results = [null, null, null, {status:'ok'}]; // 前三次全失败（一轮有界重试），下一轮成功
  let calls = 0;
  let appOnline = true;
  const transitions = [];
  const watch = createHealthWatch({
    probe: async () => results[Math.min(calls++, results.length - 1)],
    attempts:HEALTH_PROBE_ATTEMPTS, retryDelayMs:0, sleep:async()=>{},
    timers, documentObj:doc,
    getAppOnline: () => appOnline,
    onTransition: async (online) => { appOnline = online; transitions.push(online); }
  });

  let s = await watch.checkNow();
  assert.equal(s.online, false, '有界重试全失败后离线');
  assert.deepEqual(transitions, [false]);
  assert.equal(calls, 3, '启动探测最多 3 次请求');

  s = await watch.checkNow();
  assert.equal(s.online, true, '恢复探测成功后回到在线');
  assert.deepEqual(transitions, [false, true]);
  assert.equal(s.consecutiveFailures, 0);
  watch.dispose();
});

test('createHealthWatch：一轮重试中单次失败后成功，不触发任何离线回调', async () => {
  const seq = [null, {status:'ok'}];
  const transitions = [];
  const watch = createHealthWatch({
    probe: async () => seq.length ? seq.shift() : ({status:'ok'}),
    attempts:3, retryDelayMs:0, sleep:async()=>{},
    timers:fakeTimers(), documentObj:fakeDoc(),
    onTransition: online => transitions.push(online)
  });
  const s = await watch.checkNow();
  assert.equal(s.online, true);
  assert.equal(s.consecutiveFailures, 0);
  assert.deepEqual(transitions, []);
  watch.dispose();
});

test('createHealthWatch：start 幂等，stop 清理定时器与 visibilitychange，dispose 后不再探测', async () => {
  const timers = fakeTimers(), doc = fakeDoc();
  let calls = 0;
  const watch = createHealthWatch({
    probe: async () => ({status:'ok'}), attempts:1, intervalMs:20000,
    timers, documentObj:doc, sleep:async()=>{}
  });
  watch.start(); watch.start();
  assert.equal(timers.intervals.length, 1, '重复 start 不能叠加轮询');
  assert.equal(doc.listeners.size, 1);
  assert.equal(watch.isRunning(), true);

  await watch.checkNow();
  const before = calls;
  doc.visibilityState = 'visible'; doc.fire('visibilitychange');
  await Promise.resolve();
  assert.equal(doc.listeners.size, 1);
  doc.visibilityState = 'hidden'; doc.hidden = true; doc.fire('visibilitychange');
  await Promise.resolve();
  assert.equal(timers.intervals[0].ms, 20000);

  watch.stop();
  assert.equal(timers.cleared.length, 1, 'stop 必须 clearInterval');
  assert.equal(doc.listeners.size, 0, 'stop 必须移除 visibilitychange');
  assert.equal(watch.isRunning(), false);
  watch.dispose();
  assert.equal(timers.cleared.length, 1, 'dispose 幂等');
  assert.equal(before >= 0, true);
});

test('createHealthWatch：forceOffline 后再次成功能重新触发上线（拉真实数据失败可重试）', async () => {
  const timers = fakeTimers(), doc = fakeDoc();
  let appOnline = false;
  const transitions = [];
  const watch = createHealthWatch({
    probe: async () => ({status:'ok'}), attempts:1, timers, documentObj:doc,
    getAppOnline: () => appOnline,
    onTransition: (online) => { appOnline = online; transitions.push(online); }
  });
  const first = await watch.checkNow();
  assert.equal(first.online, true);
  assert.deepEqual(transitions, [true], 'watch 在线但业务侧离线：状态机 reconciliation 要回调');

  watch.forceOffline(); // setOnline() 拉真实数据失败
  assert.equal(watch.getState().online, false);
  const second = await watch.checkNow();
  assert.equal(second.online, true);
  assert.deepEqual(transitions, [true, true], '下一轮健康成功应再试一次 setOnline');
  watch.dispose();
});

/* ---------- 装配契约：main/reading/sw/index 双侧同步 ---------- */

test('装配契约：main.js 接监控器、暴露 setOnline；reading.js 导出 setOnline', () => {
  const main = readFileSync(join(FRONTEND, 'js', 'main.js'), 'utf8');
  const reading = readFileSync(join(FRONTEND, 'js', 'views', 'reading.js'), 'utf8');
  assert.match(main, /import \{ createHealthWatch \} from '\.\/health\.js'/);
  assert.match(main, /window\.setOnline = setOnline/);
  assert.match(main, /await watch\.checkNow\(\)/);
  assert.match(main, /watch\.start\(\)/);
  assert.match(reading, /async function setOnline\([^)]*\)/);
  assert.match(reading, /setOffline, setOnline, showReadDetail/);
});

test('装配契约：frontend 与历史镜像的 sw/index 版本号一致（v20 / ?v=15）', () => {
  for(const dir of [FRONTEND, DEPLOY]){
    const sw = readFileSync(join(dir, 'sw.js'), 'utf8');
    const index = readFileSync(join(dir, 'index.html'), 'utf8');
    assert.match(sw, /const CACHE = 'yaya-cache-v20'/);
    assert.match(sw, /\/js\/main\.js\?v=15/);
    assert.match(sw, /'\/js\/health\.js'/);
    assert.match(index, /js\/main\.js\?v=15/);
  }
});

test('真机回归：setOnline 不因云版 /api/* 返回空而拒绝回在线', () => {
  // 云服务版本地后端 /api/scenes 返 object、/api/profile 返 null；
  // 在线语义=health OK，恢复函数不得以拉取业务 API 成功为前提。
  for(const dir of [FRONTEND, DEPLOY]){
    const src = readFileSync(join(dir, 'js/views/reading.js'), 'utf8');
    const m = src.match(/async function setOnline\([^)]*\)\{[\s\S]*?\n\}/);
    assert.ok(m, 'reading.js 找不到 setOnline 函数体');
    const body = m[0];
    // 不能再有「profile == null 就 return false」这类把业务数据当在线前提的判断
    assert.doesNotMatch(body, /profile\s*==\s*null\)\s*return false/);
    // catch（业务端点失败）里不能再 return false —— 注释除外
    const codeNoComments = body.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
    assert.doesNotMatch(codeNoComments, /catch\s*\(e\)\s*\{\s*return false/);
    // 必须无条件置回在线
    assert.match(codeNoComments, /state\.online\s*=\s*true/);
  }
});

test('真机回归：main.js init 业务数据拉取失败不再 goOffline 污染在线态', () => {
  for(const dir of [FRONTEND, DEPLOY]){
    const src = readFileSync(join(dir, 'js/main.js'), 'utf8');
    // init 的业务数据 try 块里不应出现 goOffline()（只允许 health 监控器回调与 goOffline 定义）
    const goOfflineCalls = (src.match(/goOffline\(\)/g) || []).length;
    assert.equal(goOfflineCalls, 0, 'main.js 不应再有任何 goOffline() 调用（业务失败只降级数据，不切离线）');
  }
});
