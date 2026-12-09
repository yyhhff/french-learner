// TASK-0117 补充防护：safeNext 拒绝 login.html 自指，防 login→login 循环。
// auth.js 顶层有 window 守卫但依赖 store.js；这里把 store.js 重定向到 fake，
// 再对已导出的 redirectToLogin 做 location.replace spy，验证 next 参数契约。
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const authSrc = readFileSync(join(HERE, '..', 'js', 'auth.js'), 'utf8');

test('TASK-0117 补充契约: safeNext 用 pathname 判定并拦截 login.html 自指', () => {
  assert.match(authSrc, /new URL\(next, location\.origin\)\.pathname/, '必须解析 pathname 再判定');
  assert.match(authSrc, /test\(pathname\)\) return '\/'/, 'pathname 命中 login.html 必须回落 /');
});

const FAKE_STORE = `
export function esc(s){ return String(s); }
export function notify(){}
export const state = {};
`;

const tmp = mkdtempSync(join(tmpdir(), 'yaya-auth-safe-next-'));
writeFileSync(join(tmp, 'store.mjs'), FAKE_STORE);
const patched = authSrc.replace(/from '\.\/store\.js'/, "from './store.mjs'");
assert.notEqual(patched, authSrc, 'auth.js 的 store.js import 路径变了，请同步本测试的重写规则');
const authPath = join(tmp, 'auth.mjs');
writeFileSync(authPath, patched);
after(() => {
  try { rmSync(tmp, { recursive: true, force: true }); } catch (e) { /* 清理失败不影响断言 */ }
});

globalThis.document = { cookie: '', addEventListener() {}, readyState: 'complete' };
const m = await import(pathToFileURL(authPath).href);

// redirectToLogin 在非登录页才会构造 /login.html?next=...；spy location.replace 取回 next。
function redirect(nextValue) {
  const replaced = [];
  globalThis.location = {
    origin: 'https://example.test',
    pathname: '/review',
    search: '',
    replace(to) { replaced.push(to); }
  };
  m.redirectToLogin(nextValue);
  assert.equal(replaced.length, 1, 'redirectToLogin 应触发一次 location.replace');
  return new URL(replaced[0], 'https://example.test').searchParams.get('next');
}

test('safeNext: next 指向 login.html 时回落 /（含 query/子路径变体）', () => {
  assert.equal(redirect('/login.html'), '/');
  assert.equal(redirect('/login.html?next=%2Freview'), '/');
  assert.equal(redirect('/sub/login.html'), '/');
});

test('safeNext: 正常站内路径保持原样，不误伤 goto', () => {
  assert.equal(redirect('/review'), '/review');
  assert.equal(redirect('/?tab=2'), '/?tab=2');
  assert.equal(redirect('/review.html?sharecode=abc'), '/review.html?sharecode=abc');
});

test('safeNext: 原有协议相对 / 相对路径 / 空值防御仍在', () => {
  assert.equal(redirect('//evil.test'), '/');
  assert.equal(redirect('relative'), '/');
  // 空值由 redirectToLogin 回落到当前路径（此处 location.pathname='/review'），属既有行为。
  assert.equal(redirect(''), '/review');
  assert.equal(redirect(null), '/review');
});
