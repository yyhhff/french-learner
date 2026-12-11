/* 呀呀法语 YaYa French — Service Worker（TASK-0090 v4.1 轮3 B1 PWA）
 *
 * 零构建手写 SW（不用 workbox）。三策略：
 *   1) 同源静态资源（css/js/图片）  → cache-first：styles.css?v=N 版本号即缓存键，版本升级换 URL 即换缓存；
 *                                     js 无版本参数，发版时把 CACHE 升版（v1→v2）触发全量刷新。
 *   2) /api/*（GET）               → network-first：动态数据（health/proxy/场景/听力清单）不落缓存，每次走真实网络；
 *                                     网络失败返回 503 JSON（{code:503,message} 信封，走 app 既有 apiRequest/notify 降级路径）。
 *   3) HTML navigation            → network-first + cache fallback：离线时显示缓存的壳。
 * 不缓存（直接透传网络，不读不写）：音频大文件（destination=audio、/api/listen/line-audio/、.mp3）、
 *   /api/tts（返回音频流）、/api/asr（上传音频请求体大）；非 GET（POST 对话/收词/转写）一律不拦。
 * 缓存版本：改 JS/HTML 结构需让客户端刷新时，把 CACHE 名升级（yaya-cache-v1 → v2），activate 自动删旧版本。
 * 作用域：本文件位于 frontend/ 由 backend/app.py StaticFiles(html=True) 挂载于根路径（mount "/"），
 *   /sw.js 即根作用域，全站可控制。
 * 非安全上下文（局域网 http://192.168.x.x）下 navigator.serviceWorker 不存在，注册脚本静默降级（见 index.html），
 *   局域网行为与 v4.0 完全一致（诚实降级，不伪造离线功能）。
 */
const CACHE = 'yaya-cache-v19'; /* TASK-0137：可恢复健康检查（有界重试 + 后台自恢复），升版强制刷新（历史镜像同步） */

/* 核心壳：addAll 任一失败会阻断 install，只放最稳的六个入口（auth.js 放这里保证强预缓存） */
const SHELL_CORE = ['/', '/index.html', '/login.html', '/styles.css?v=43', '/js/main.js?v=14', '/js/auth.js'];

/* JS 模块图：main.js 静态 import 的视图模块清单（auth.js 属核心壳，放在上面的 SHELL_CORE 里）。
 * 单个失败不阻断 install（Promise.allSettled 兜底）；且首次在线访问时 fetch 拦截的
 * cache-first 也会逐一补缓存——预缓存是快路径，运行时缓存是兜底，双保险。 */
const SHELL_JS = [
  '/js/api.js', '/js/health.js' /* TASK-0137 可恢复健康检查 */, '/js/store.js',
  '/js/views/a1-path.js', '/js/views/assessment.js', '/js/views/audio.js', '/js/views/chat.js',
  '/js/views/exam.js', '/js/views/feedback.js', '/js/views/grammar.js', '/js/views/growth.js',
  '/js/views/listen.js', '/js/views/miccheck.js', '/js/views/onboarding.js', '/js/views/pron.js', '/js/views/pron_coach.js',
  '/js/views/reading.js', '/js/views/review.js', '/js/views/shadow.js', '/js/views/speaking.js',
  '/js/views/today.js', '/js/views/vn.js', '/js/views/word-popover.js', '/js/vn_engine.js',
  '/js/vn_semantic.js'  /* TASK-0125 P7 语义判定（默认总开关关闭，预缓存仅为发布就位） */
];

/* ---------- install：预缓存核心壳 ---------- */
self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(SHELL_CORE);
    await Promise.allSettled(SHELL_JS.map((u) => cache.add(u)));
    await self.skipWaiting();
  })());
});

/* ---------- activate：清旧版本缓存 + 立即接管 ---------- */
self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

/* ---------- fetch：三策略分流 ---------- */

/* 音频与大文件端点：一律透传网络，不读缓存不写缓存（诚实不缓存） */
function isBypass(req, url) {
  if (req.destination === 'audio') return true;
  return /\/api\/tts|\/api\/asr|\/api\/listen\/line-audio\//.test(url.pathname)
    || /\.mp3$/.test(url.pathname);
}

/* 静态资源 cache-first：命中直接回；未命中拉网络并写缓存（只写 ok 响应） */
async function cacheFirst(req) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(req);
  if (hit) return hit;
  const fresh = await fetch(req);
  if (fresh && fresh.ok) cache.put(req, fresh.clone()).catch(() => {});
  return fresh;
}

/* /api/* network-first：动态数据不缓存，health/proxy 每次走真实网络；
 * 离线时返回结构化 503 信封，前端 apiRequest 按 {code,message} 走既有 notify 降级（不崩页面） */
async function networkFirstApi(req) {
  try {
    return await fetch(req);
  } catch (e) {
    return new Response(
      JSON.stringify({ code: 503, message: '当前离线，这个功能需要联网后再试～', data: null }),
      { status: 503, headers: { 'Content-Type': 'application/json; charset=utf-8' } }
    );
  }
}

/* HTML navigation network-first + cache fallback：在线拿新壳顺手更新缓存，离线回缓存壳 */
async function networkFirstNavigation(req) {
  const cache = await caches.open(CACHE);
  try {
    const fresh = await fetch(req);
    try { cache.put(req, fresh.clone()); } catch (e) { /* 忽略写缓存失败 */ }
    return fresh;
  } catch (e) {
    const hit = (await cache.match(req, { ignoreSearch: true }))
      || (await cache.match('/')) || (await cache.match('/index.html'));
    if (hit) return hit;
    throw e; /* 从未缓存过壳（首次访问即离线的极端情况）：交还浏览器默认离线错误 */
  }
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;                 /* POST/PUT（对话/收词/ASR 上传）不拦 */
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;  /* 跨域不拦 */
  if (isBypass(req, url)) return;                   /* 音频 / tts / asr：透传 */
  if (req.mode === 'navigate') {                    /* HTML：network-first + cache fallback */
    event.respondWith(networkFirstNavigation(req));
    return;
  }
  if (url.pathname.startsWith('/api/')) {           /* 动态数据：network-first 不落缓存 */
    event.respondWith(networkFirstApi(req));
    return;
  }
  event.respondWith(cacheFirst(req));               /* 其余同源静态：cache-first */
});
