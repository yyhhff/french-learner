// 入口模块源码契约测试（TASK-0099）。
// main.js / sw.js 是带顶层副作用的入口（window.* 挂载 / self.addEventListener），
// 无法在 node:test 里安全 import——本文件不改产品代码，改为**读源码文本**固化两个纯映射结构：
//   1) main.js 移动端导航：M_SWITCH_FNS 的每个 key 必须能派生出 M_VIEW_IDS 里的视图 id，且数量 1:1；
//   2) sw.js 预缓存清单：SHELL_CORE / SHELL_JS 列出的路径必须真实存在于磁盘，
//      且 js/views/ 下每个模块都被清单覆盖（新增视图忘登记 SW 即红）。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url)); // frontend/tests
const FRONTEND = join(HERE, '..');

/* ---------- main.js：移动端导航映射契约（TASK-0090 轮1） ---------- */

const mainSrc = readFileSync(join(FRONTEND, 'js', 'main.js'), 'utf8');

function extractMViewIds(src) {
  const m = src.match(/const M_VIEW_IDS = \[([^\]]*)\]/);
  assert.ok(m, 'main.js 中找不到 const M_VIEW_IDS 结构（结构变更请同步本契约测试）');
  return [...m[1].matchAll(/'([^']+)'/g)].map(x => x[1]);
}

function extractMSwitchFnsKeys(src) {
  const m = src.match(/const M_SWITCH_FNS = \{([\s\S]*?)\};/);
  assert.ok(m, 'main.js 中找不到 const M_SWITCH_FNS 结构');
  // key: switchFnName 形式，值域限定为 switch* 函数，避免误捕其他对象
  return [...m[1].matchAll(/([a-zA-Z]+)\s*:\s*(switch[A-Za-z]+)\b/g)].map(x => ({ view: x[1], fn: x[2] }));
}

test('main.js 导航: M_VIEW_IDS 与 M_SWITCH_FNS 数量 1:1（无孤儿视图/孤儿入口）', () => {
  const viewIds = extractMViewIds(mainSrc);
  const switchFns = extractMSwitchFnsKeys(mainSrc);
  assert.equal(viewIds.length, switchFns.length,
    `视图 ${viewIds.length} 个 vs 导航入口 ${switchFns.length} 个——mGo 新增视图必须双侧同步`);
  assert.equal(new Set(viewIds).size, viewIds.length, 'M_VIEW_IDS 有重复 id');
  assert.equal(new Set(switchFns.map(s => s.view)).size, switchFns.length, 'M_SWITCH_FNS 有重复 key');
});

test('main.js 导航: 每个 M_SWITCH_FNS key 都能派生出对应的 view id（view+首字母大写；miccheck 例外见下）', () => {
  const viewIds = new Set(extractMViewIds(mainSrc));
  // 现状固化（潜在缺陷 D-3）：mGo 用 view+首字母大写派生目标 id，
  // 'miccheck' 派生为 'viewMiccheck'，而清单里是驼峰 'viewMicCheck'——
  // 该 key 下 mGo 的兜底隐藏会把 11 个视图全部隐藏（含目标），最终靠
  // switchMicCheckView 自管点亮 viewMicCheck 兜回，行为正确但派生 id 是死的。
  const EXPECTED_MISMATCH = { miccheck: 'viewMiccheck' }; // 派生 id → 清单实际 id
  let mismatch = 0;
  for (const { view, fn } of extractMSwitchFnsKeys(mainSrc)) {
    const derived = 'view' + view.charAt(0).toUpperCase() + view.slice(1);
    if (viewIds.has(derived)) continue;
    mismatch++;
    assert.ok(EXPECTED_MISMATCH[view] && EXPECTED_MISMATCH[view] === derived,
      `M_SWITCH_FNS.${view}（${fn}）派生出 ${derived}，但 M_VIEW_IDS 中不存在，且不在已知例外清单中`);
  }
  assert.ok(mismatch <= 1, `派生 id 与 M_VIEW_IDS 不匹配的 key 有 ${mismatch} 个（基线仅允许 miccheck 1 个）`);
});

test('main.js 导航: 当前基线为 12 个视图（today/chat/read/listen/assessment/exam/growth/roadmap/proncoach/speaking/miccheck/vn）', () => {
  assert.deepEqual(extractMViewIds(mainSrc).sort(), [
    'viewAssessment', 'viewChat', 'viewExam', 'viewGrowth', 'viewListen',
    'viewMicCheck', 'viewProncoach', 'viewRead', 'viewRoadmap', 'viewSpeaking', 'viewToday', 'viewVn'
  ]);
  const keys = extractMSwitchFnsKeys(mainSrc).map(s => s.view).sort();
  assert.deepEqual(keys, [
    'assessment', 'chat', 'exam', 'growth', 'listen',
    'miccheck', 'proncoach', 'read', 'roadmap', 'speaking', 'today', 'vn'
  ]);
});

/* ---------- sw.js：预缓存清单漂移检测 ---------- */

const swSrc = readFileSync(join(FRONTEND, 'sw.js'), 'utf8');

function extractArrayVar(src, name) {
  const m = src.match(new RegExp(`const ${name} = \\[([\\s\\S]*?)\\];`));
  assert.ok(m, `sw.js 中找不到 const ${name}`);
  return [...m[1].matchAll(/'([^']+)'/g)].map(x => x[1]);
}

test('sw.js: 缓存名版本化（yaya-cache-vN），styles 版本参数格式合法', () => {
  const cache = swSrc.match(/const CACHE = '([^']+)'/);
  assert.ok(cache, 'sw.js 中找不到 CACHE 常量');
  assert.match(cache[1], /^yaya-cache-v\d+$/);
  const shell = extractArrayVar(swSrc, 'SHELL_CORE');
  const styles = shell.find(u => u.startsWith('/styles.css'));
  assert.ok(styles && /^\/styles\.css\?v=\d+$/.test(styles), 'SHELL_CORE 中 styles.css 必须带 ?v=N 版本参数');
});

test('sw.js: SHELL_CORE 核心壳四个入口真实存在（任一 404 会阻断 SW install）', () => {
  const shell = extractArrayVar(swSrc, 'SHELL_CORE');
  for (const entry of shell) {
    const rel = entry === '/' ? 'index.html' : entry.split('?')[0].replace(/^\//, '');
    assert.ok(existsSync(join(FRONTEND, rel)), `SHELL_CORE 条目 ${entry} 在磁盘上不存在`);
  }
  assert.ok(shell.includes('/'), "SHELL_CORE 必须含根路径 '/'");
  assert.ok(shell.some((e) => e.split('?')[0] === '/js/main.js'), 'SHELL_CORE 必须含入口 js/main.js');
});

test('sw.js: SHELL_JS 列出的每个模块在磁盘上存在（防改名/删除后 SW install 拉空）', () => {
  const shellJs = extractArrayVar(swSrc, 'SHELL_JS');
  assert.ok(shellJs.length >= 20, `SHELL_JS 仅 ${shellJs.length} 项，疑似清单被误删`);
  for (const entry of shellJs) {
    assert.ok(entry.startsWith('/js/'), `SHELL_JS 条目 ${entry} 不在 /js/ 下`);
    assert.ok(existsSync(join(FRONTEND, entry.split('?')[0].replace(/^\//, ''))), `SHELL_JS 条目 ${entry} 在磁盘上不存在`);
  }
});

test('sw.js: js/views/ 下每个模块都被 SHELL_JS 覆盖（新增视图未登记预缓存 → 本测试红）', () => {
  const shellJs = new Set(extractArrayVar(swSrc, 'SHELL_JS'));
  const viewsDir = join(FRONTEND, 'js', 'views');
  const actual = readdirSync(viewsDir).filter(f => f.endsWith('.js')).map(f => `/js/views/${f}`);
  const missing = actual.filter(p => !shellJs.has(p));
  assert.deepEqual(missing, [], `以下视图模块未登记进 sw.js SHELL_JS 预缓存清单: ${missing.join(', ')}`);
  // SHELL_JS 只装 views 模块 + VN 纯函数（main.js 在 SHELL_CORE，store/api 由运行时 cache-first 兜底）
  // TASK-0125 P7：新增 /js/vn_semantic.js（语义判定纯函数，默认开关关闭）。
  // TASK-0137：新增 /js/health.js（可恢复健康检查纯函数，main.js 启动依赖，进预缓存避免首次网络依赖）。
  const extra = [...shellJs].filter(p => !actual.includes(p)
    && !['/js/api.js', '/js/store.js', '/js/vn_engine.js', '/js/vn_semantic.js', '/js/health.js'].includes(p));
  assert.deepEqual(extra, [], `SHELL_JS 含磁盘上不存在的多余条目: ${extra.join(', ')}`);
});

/* ---------- TASK-0117：email 链路不得再依赖必 401 的 getUser ---------- */
const cloudSrc = readFileSync(join(FRONTEND, 'js', 'cloud.js'), 'utf8');
const loginSrc = readFileSync(join(FRONTEND, 'js', 'cloud-login.js'), 'utf8');
const apiSrc = readFileSync(join(FRONTEND, 'js', 'api.js'), 'utf8');

test('TASK-0117: sessionEmail 同步读本地缓存，email 链路零 getUser', () => {
  assert.match(cloudSrc, /export function sessionEmail\(session\) \{/, 'sessionEmail 必须是同步函数');
  assert.doesNotMatch(cloudSrc, /\.auth\.getUser\(/, 'cloud.js 不得调用 getUser（/auth/ 被剥 Bearer 必 401）');
  assert.match(cloudSrc, /const CLOUD_EMAIL_KEY = 'yaya_cloud_email';/, 'localStorage key 必须是 yaya_cloud_email');
  assert.match(cloudSrc, /forgetCloudEmail\(\);/, 'signOut 必须清本地邮箱防串号');
  assert.doesNotMatch(apiSrc, /await sessionEmail\(/, 'sessionEmail 同步，api.js 不应再 await');
});

test('TASK-0117: 验码后用已验证邮箱判邀请并持久化，不再从 session 取邮箱', () => {
  // TASK-0120: pending 改为按邮箱解析出的 active（内存态或 sessionStorage 恢复态）。
  assert.match(loginSrc, /const email = active\.email;/, '必须用已通过验证码验证的 active.email');
  assert.match(loginSrc, /isInvited\(email\)/, '必须用该邮箱做云端邀请判定');
  assert.match(loginSrc, /rememberCloudEmail\(session, email\)/, '必须持久化到 localStorage');
  assert.doesNotMatch(loginSrc, /\.auth\.getUser\(/, '登录页不得调用 getUser（/auth/ 被剥 Bearer 必 401）');
  assert.doesNotMatch(loginSrc, /session\.user\.email/, '不得从 session.user 取邮箱（SDK token 不含 email）');
  // 返工补充：boot 用 sessionEmail(existing) 只校验本地缓存是否匹配 uid（判定残缺态、
  // 打断死循环），不参与邀请判定，与「email 链路零 getUser」并不冲突。
  assert.match(loginSrc, /sessionEmail\(existing\)/, 'boot 必须用 sessionEmail(existing) 校验本地邮箱缓存');
});
