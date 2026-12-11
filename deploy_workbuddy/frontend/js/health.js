// TASK-0137 · 可恢复健康检查：有界重试 + 状态机 + 后台恢复探测。
// 纯逻辑模块，零 DOM 副作用，可在 node:test 里直接 import。
// 设计要点：单次/少量网络抖动不置离线；连续失败到阈值才降级；
// 恢复后由调用方 setOnline() 拉回真实数据；定时器/事件监听可清理，init 重入不叠加循环。

export const HEALTH_PROBE_ATTEMPTS = 3;          // 单次健康判定的最大请求数
export const HEALTH_RETRY_DELAY_MS = 700;        // 重试间隔（短，不影响首屏体感）
export const HEALTH_RECOVER_INTERVAL_MS = 20000; // 离线后的固定恢复轮询间隔
export const HEALTH_OFFLINE_AFTER_FAILURES = 3;  // 连续失败几次才允许离线
export const HEALTH_ONLINE_AFTER_SUCCESSES = 1;  // 恢复只需一次完整探测成功

const DEFAULT_SLEEP = (ms) => new Promise(resolve => setTimeout(resolve, ms));

/** /api/health 返回 null/undefined/false 视为失败；其余（对象/true）视为健康。 */
export function isHealthyPayload(payload){
  return payload != null && payload !== false;
}

/**
 * 纯状态机：'success' 清零失败计数；'failure' 累加失败计数，
 * 只有连续失败达到 offlineAfterFailures 才翻到离线。
 * 返回新对象，不改 prev（便于单测断言）。
 */
export function nextHealthState(prev, outcome, cfg = {}){
  const limit = Math.max(1, Number(cfg.offlineAfterFailures) || HEALTH_OFFLINE_AFTER_FAILURES);
  const recover = Math.max(1, Number(cfg.onlineAfterSuccesses) || HEALTH_ONLINE_AFTER_SUCCESSES);
  const p = prev || { online:true, consecutiveFailures:0, consecutiveSuccesses:0 };
  if(outcome === 'success'){
    const consecutiveSuccesses = (p.consecutiveSuccesses || 0) + 1;
    return {
      online: p.online || consecutiveSuccesses >= recover,
      consecutiveFailures: 0,
      consecutiveSuccesses
    };
  }
  const consecutiveFailures = (p.consecutiveFailures || 0) + 1;
  return {
    online: !!p.online && consecutiveFailures < limit,
    consecutiveFailures,
    consecutiveSuccesses: 0
  };
}

/**
 * 是否需要触发调用方的上线/下线回调。
 * 除状态机自身翻转外，还对比业务侧 state.online（appOnline），
 * 这样别处直接调用 setOffline() 也能在下次健康成功时被自动拉回。
 */
export function shouldTransition(prevOnline, nextOnline, appOnline){
  if(nextOnline !== prevOnline) return true;
  if(appOnline === true && nextOnline === false) return true;
  if(appOnline === false && nextOnline === true) return true;
  return false;
}

/**
 * 有界重试：任一成功立即返回 true；全部失败才返回 false。
 * sleep 可注入，单测零等待；真实环境用短间隔避免抖动期打满请求。
 */
export async function probeWithRetry(probe, opts = {}){
  const attempts = Math.max(1, Number(opts.attempts) || HEALTH_PROBE_ATTEMPTS);
  const delayMs = Math.max(0, Number(opts.delayMs) || 0);
  const sleep = opts.sleep || DEFAULT_SLEEP;
  for(let i = 0; i < attempts; i++){
    let ok = false;
    try{
      ok = isHealthyPayload(await probe());
    }catch(e){
      // 网络抖动：吞掉，继续下一次
    }
    // 每次请求都上报给状态机：单次失败不清离线，连续失败达阈值才离线。
    if(typeof opts.onAttempt === 'function') opts.onAttempt(ok ? 'success' : 'failure');
    if(ok) return true;
    if(i < attempts - 1 && delayMs > 0) await sleep(delayMs);
  }
  return false;
}

/**
 * 健康监控器：启动探测用 checkNow()，之后 start() 开后台轮询 + visibilitychange 即时重试。
 * start()/dispose() 幂等；重复 init 只保留一个定时器与一个事件监听。
 */
export function createHealthWatch(opts = {}){
  if(typeof opts.probe !== 'function') throw new TypeError('createHealthWatch 需要 probe 函数');
  const cfg = {
    attempts: opts.attempts ?? HEALTH_PROBE_ATTEMPTS,
    retryDelayMs: opts.retryDelayMs ?? HEALTH_RETRY_DELAY_MS,
    intervalMs: opts.intervalMs ?? HEALTH_RECOVER_INTERVAL_MS,
    machine: {
      offlineAfterFailures: opts.offlineAfterFailures ?? HEALTH_OFFLINE_AFTER_FAILURES,
      onlineAfterSuccesses: opts.onlineAfterSuccesses ?? HEALTH_ONLINE_AFTER_SUCCESSES
    }
  };
  const timerApi = opts.timers || globalThis;
  const doc = opts.documentObj ?? globalThis.document;
  const sleep = opts.sleep;
  const onTransition = typeof opts.onTransition === 'function' ? opts.onTransition : () => {};
  const getAppOnline = typeof opts.getAppOnline === 'function' ? opts.getAppOnline : () => null;
  const runRetry = typeof opts.probeWithRetry === 'function' ? opts.probeWithRetry : probeWithRetry;

  let current = { online:true, consecutiveFailures:0, consecutiveSuccesses:0 };
  let timer = null;
  let started = false;
  let disposed = false;
  let inFlight = false;

  async function checkNow(){
    if(disposed || inFlight) return { ...current };
    inFlight = true;
    try{
      const prev = current;
      let next = prev;
      let observed = 0;
      const onAttempt = (outcome) => { observed++; next = nextHealthState(next, outcome, cfg.machine); };
      const ok = await runRetry(opts.probe, { attempts:cfg.attempts, delayMs:cfg.retryDelayMs, sleep, onAttempt });
      if(observed === 0) next = nextHealthState(prev, ok ? 'success' : 'failure', cfg.machine);
      current = next;
      if(shouldTransition(prev.online, current.online, getAppOnline())){
        await onTransition(current.online, current);
      }
      return { ...current };
    }finally{
      inFlight = false;
    }
  }

  function tick(){ Promise.resolve(checkNow()).catch(() => {}); }

  function onVisible(){
    if(!doc) return;
    if(doc.visibilityState === 'visible' || doc.hidden === false) tick();
  }

  function start(){
    if(disposed || started) return;
    started = true;
    timer = timerApi.setInterval(tick, cfg.intervalMs);
    if(doc && typeof doc.addEventListener === 'function') doc.addEventListener('visibilitychange', onVisible);
  }

  function stop(){
    started = false;
    if(timer != null && typeof timerApi.clearInterval === 'function') timerApi.clearInterval(timer);
    timer = null;
    if(doc && typeof doc.removeEventListener === 'function') doc.removeEventListener('visibilitychange', onVisible);
  }

  /** 业务侧强制降级时同步监控器状态，避免下次健康成功被误判为「状态未变」而错过恢复。 */
  function forceOffline(){
    current = {
      online:false,
      consecutiveFailures: Math.max(current.consecutiveFailures, cfg.machine.offlineAfterFailures),
      consecutiveSuccesses:0
    };
  }

  function dispose(){
    stop();
    disposed = true;
  }

  return {
    checkNow, tick, start, stop, dispose, forceOffline,
    getState: () => ({ ...current }),
    isRunning: () => started
  };
}
