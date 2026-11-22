// api.js apiRequest：统一 {code,data,message} 信封解析测试（TASK-0099）。
// fetch 用桩替换（node:test 每文件独立进程，互不污染）；
// notify() 走最小 document 桩（仅暴露 #toast 需要的 textContent/classList）。
import test from 'node:test';
import assert from 'node:assert/strict';

// ---- 最小 DOM 桩（notify 需要）----
let lastToast = '';
globalThis.document = {
  getElementById: () => ({
    set textContent(v) { lastToast = v; },
    get textContent() { return lastToast; },
    classList: { add() {}, remove() {} }
  }),
  addEventListener() {}, removeEventListener() {}
};

const { apiRequest } = await import('../js/api.js');

// ---- fetch 桩 ----
const realFetch = globalThis.fetch;
let lastReq = null;
function mockFetch(handler) {
  globalThis.fetch = async (url, opts) => { lastReq = { url, opts }; return handler(url, opts); };
}
test.after(() => { globalThis.fetch = realFetch; });

const jsonRes = obj => ({ ok: true, json: async () => obj });

test('apiRequest: code=0 → 返回 data；默认 GET + JSON 头', async () => {
  lastReq = null;
  mockFetch(() => jsonRes({ code: 0, data: { hello: 'world' } }));
  const data = await apiRequest('/api/scenes');
  assert.deepEqual(data, { hello: 'world' });
  assert.equal(lastReq.opts.method, 'GET');
  assert.equal(lastReq.opts.headers['Content-Type'], 'application/json');
  assert.equal(lastReq.opts.body, undefined);
});

test('apiRequest: body 对象 → JSON 序列化 + method 透传', async () => {
  mockFetch(() => jsonRes({ code: 0, data: null }));
  const data = await apiRequest('/api/chat', { method: 'POST', body: { scene_id: 'cafe', user_text: 'salut' } });
  assert.equal(data, null); // data 缺省 → null
  assert.equal(lastReq.opts.method, 'POST');
  assert.equal(lastReq.opts.body, JSON.stringify({ scene_id: 'cafe', user_text: 'salut' }));
});

test('apiRequest: 业务错误 code!==0 → 返回 null 并温和 toast 服务端 message', async () => {
  mockFetch(() => jsonRes({ code: 4001, message: '这句话太长啦', data: null }));
  lastToast = '';
  const data = await apiRequest('/api/chat', { method: 'POST', body: {} });
  assert.equal(data, null);       // 不抛异常（不触发降级）
  assert.equal(lastToast, '这句话太长啦');
});

test('apiRequest: 业务错误缺 message → 兜底温和文案', async () => {
  mockFetch(() => jsonRes({ code: 500, message: '' }));
  lastToast = '';
  const data = await apiRequest('/api/cards');
  assert.equal(data, null);
  assert.equal(lastToast, '操作没成功，稍后再试一下～');
});

test('apiRequest: 响应非 JSON → 抛「服务返回了无法解析的内容」', async () => {
  mockFetch(() => ({ ok: true, json: async () => { throw new SyntaxError('bad json'); } }));
  await assert.rejects(apiRequest('/api/health'), /无法解析/);
});

test('apiRequest: 信封缺数字 code / json 为空 → 抛「服务响应格式异常」', async () => {
  mockFetch(() => jsonRes({ ok: true }));       // 无 code
  await assert.rejects(apiRequest('/api/x'), /格式异常/);
  mockFetch(() => jsonRes({ code: '0' }));      // code 非数字
  await assert.rejects(apiRequest('/api/x'), /格式异常/);
  mockFetch(() => jsonRes(null));               // json 本身为 null
  await assert.rejects(apiRequest('/api/x'), /格式异常/);
});

test('apiRequest: 网络层异常（fetch reject）→ 原样向上抛，由调用方降级', async () => {
  mockFetch(() => { throw new TypeError('fetch failed'); });
  await assert.rejects(apiRequest('/api/health'), TypeError);
});
