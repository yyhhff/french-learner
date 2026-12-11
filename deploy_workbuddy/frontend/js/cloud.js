// WorkBuddy 云服务统一入口：Auth / Database / LLM 共享一个客户端。
// SDK 在 index.html / login.html 以 CDN 脚本加载；Node 单测下允许缺 SDK，调用时才报错。
let client = null;

// 发布站点/分享网关会在入站请求里注入「属于另一个 client」的 Authorization 会话头。
// 对非 auth 的 relay 请求，把 SDK 自己签发的 Bearer token 搬到自定义头，
// 让后端 relay 只认这枚 token 重建 Authorization；auth 与外部 OAuth 请求保持原样。
export function createRelayFetch(cfg) {
  const relayBase = String((cfg && cfg.endpoint) || '').replace(/\/+$/, '');
  return function relayFetch(input, init) {
    const doFetch = (i, o) => (globalThis.fetch ? globalThis.fetch(i, o) : fetch(i, o));
    const url = input instanceof Request ? input.url : String(input);
    const isRelay = !!relayBase && (url === relayBase || url.startsWith(relayBase + '/'));
    const isAuthPath = url.includes('/auth/');
    if (!isRelay || isAuthPath) return doFetch(input, init);

    const headers = new Headers(
      init && init.headers ? init.headers : (input instanceof Request ? input.headers : undefined)
    );
    const authorization = headers.get('authorization');
    if (authorization) {
      const token = authorization.replace(/^Bearer\s+/i, '');
      headers.set('x-yaya-cloud-token', token);
      headers.delete('authorization');
    }
    const nextInit = { ...(init || {}), headers };
    if (input instanceof Request) return doFetch(new Request(input, nextInit));
    return doFetch(input, nextInit);
  };
}

export function getCloud() {
  if (client) return client;
  const cfg = window.YAYA_CLOUD_CONFIG || {};
  if (!cfg.endpoint || !cfg.publishableKey) {
    throw new Error('云服务配置缺失，请检查 cloud-config.js');
  }
  if (typeof WorkBuddyCloud === 'undefined') {
    throw new Error('云服务 SDK 未加载，请检查网络或 CDN 脚本');
  }
  client = WorkBuddyCloud.createWorkBuddyCloud({
    endpoint: cfg.endpoint,
    oauthRelayBaseUrl: cfg.oauthRelayBaseUrl || '',
    publishableKey: cfg.publishableKey,
    fetch: createRelayFetch(cfg)
  });
  return client;
}

export async function getSession() {
  const { data, error } = await getCloud().auth.getSession();
  if (error) throw error;
  return data || null;
}

// SDK 的 session.user 由 token 解析得到，只有 id/name/avatarUrl/raw，**没有 email**。
// 而 auth.getUser() 请求 /.cloud/auth/v1/user/me（含 /auth/），经 cloudrelay 时
// Authorization 会被网关剥离 → 必然 401。因此 email 不走 getUser：
// 验码成功后把「已通过验证码证明拥有权」的 pending.email 与云 uid 绑定存入 localStorage，
// 刷新后按 uid 读回；权威判定仍由云端 database.rpc('is_invited') 完成。
const CLOUD_EMAIL_KEY = 'yaya_cloud_email';

function cleanEmail(value) {
  return typeof value === 'string' && value.trim() ? value.trim().toLowerCase() : '';
}

// 验码成功后调用；只保存 email + uid，不保存 token/OTP。
export function rememberCloudEmail(session, email) {
  const uid = session && session.user && session.user.id;
  const value = cleanEmail(email);
  if (!uid || !value) return;
  try {
    localStorage.setItem(CLOUD_EMAIL_KEY, JSON.stringify({ uid: String(uid), email: value }));
  } catch (e) {
    // 隐私模式 / 存储不可用时静默降级：本次会话仍可用 pending.email，刷新后需重新登录。
  }
}

// 切换账号/退出时清除，避免不同云 uid 共用一份 email 串号。
export function forgetCloudEmail() {
  try {
    localStorage.removeItem(CLOUD_EMAIL_KEY);
  } catch (e) {
    /* 存储不可用，忽略 */
  }
}

function cachedSessionEmail(session) {
  let raw = null;
  try {
    raw = localStorage.getItem(CLOUD_EMAIL_KEY);
  } catch (e) {
    return '';
  }
  try {
    const saved = JSON.parse(raw || 'null');
    if (!saved) return '';
    // 传了 session 时校验 uid，防止切换账号串号；无参调用直接返回缓存邮箱。
    const uid = session && session.user && session.user.id;
    if (uid && String(saved.uid) !== String(uid)) return '';
    return cleanEmail(saved.email);
  } catch (e) {
    return '';
  }
}

// 同步：只读 localStorage（验码成功后写入），支持无参调用；绝不走 getUser。
export function sessionEmail(session) {
  return cachedSessionEmail(session);
}

export async function isInvited(email) {
  if (!email) return false;
  const { data, error } = await getCloud().database.rpc('is_invited', { p_email: email });
  if (error) throw error;
  return data === true || data === 't' || data === 'true';
}

// 登录后闸门：未登录 / 无本地已验证邮箱 / 不在邀请名单，都挡在业务之外。
export async function requireInvitedUser() {
  const session = await getSession();
  if (!session) return { ok: false, reason: 'login' };
  const email = cachedSessionEmail(session);
  if (!email) return { ok: false, reason: 'no-email' };
  let invited = false;
  try {
    invited = await isInvited(email);
  } catch (e) {
    return { ok: false, reason: 'cloud-error', error: e };
  }
  if (!invited) return { ok: false, reason: 'not-invited' };
  return { ok: true, session, email };
}

// 验码态持久化（TASK-0120）：verificationId / isExistingUser 只存在发码响应里，
// 限流失败、刷新或误关页面都会让内存 pending 丢失，输入框随即锁死。
// 这里用 sessionStorage 做「本标签页会话」镜像；不写 localStorage，不存 OTP 明文，
// 不参与跨标签共享。有效期 15 分钟，超时/邮箱不匹配一律丢弃。
const PENDING_OTP_KEY = 'yaya_pending_otp';
const PENDING_OTP_TTL_MS = 15 * 60 * 1000;

function pendingStorage() {
  try {
    return globalThis.sessionStorage || null;
  } catch (e) {
    return null;
  }
}

export function savePendingOtp(pending) {
  const email = cleanEmail(pending && pending.email);
  const verificationId = pending && pending.verificationId;
  if (!email || !verificationId) return;
  const store = pendingStorage();
  if (!store) return;
  try {
    store.setItem(PENDING_OTP_KEY, JSON.stringify({
      email,
      verificationId: String(verificationId),
      isExistingUser: pending.isExistingUser === true,
      issuedAt: Date.now()
    }));
  } catch (e) {
    // 隐私模式/配额满：静默降级为内存态，不阻断发码主流程。
  }
}

export function clearPendingOtp() {
  const store = pendingStorage();
  if (!store) return;
  try {
    store.removeItem(PENDING_OTP_KEY);
  } catch (e) {
    /* 存储不可用，忽略 */
  }
}

export function loadPendingOtp(email) {
  const wanted = cleanEmail(email);
  if (!wanted) return null;
  const store = pendingStorage();
  if (!store) return null;
  let raw = null;
  try {
    raw = store.getItem(PENDING_OTP_KEY);
  } catch (e) {
    return null;
  }
  if (!raw) return null;
  let saved = null;
  try {
    saved = JSON.parse(raw);
  } catch (e) {
    saved = null;
  }
  const issuedAt = saved && Number(saved.issuedAt);
  const valid = saved
    && cleanEmail(saved.email) === wanted
    && typeof saved.verificationId === 'string' && saved.verificationId.length > 0
    && Number.isFinite(issuedAt) && issuedAt > 0
    && Date.now() - issuedAt < PENDING_OTP_TTL_MS;
  if (!valid) {
    // 过期/串号/损坏的凭证不能留给下一次登录使用。
    clearPendingOtp();
    return null;
  }
  return {
    email: wanted,
    verificationId: saved.verificationId,
    isExistingUser: saved.isExistingUser === true,
    issuedAt
  };
}

// SDK 的 verifyOtp 需要 isExistingUser 选择 signIn/signUp 路径。
// 内部 WeakMap 传递该位，返回值只含 {email, verificationId}，不向调用方暴露账号存在性；
// 从 sessionStorage 恢复的对象自带该位，verifyEmailCode 优先读对象值。
const pendingMeta = new WeakMap();

export async function sendEmailCode(email) {
  const { data, error } = await getCloud().auth.sendOtp({ email });
  if (error) throw error;
  const pending = { email, verificationId: data.verificationId };
  const isExistingUser = data.isExistingUser === true;
  pendingMeta.set(pending, { isExistingUser });
  // 失败路径（含 429 限流）绝不走到这里，已有凭证保持原样供用户继续验码。
  savePendingOtp({ email: pending.email, verificationId: pending.verificationId, isExistingUser });
  return pending;
}

export async function verifyEmailCode(pending, token) {
  const meta = pending && typeof pending === 'object' ? pendingMeta.get(pending) : null;
  const params = {
    email: pending.email,
    verificationId: pending.verificationId,
    token
  };
  // 恢复态优先：持久化对象上的 isExistingUser 必须在刷新后仍能驱动 signIn/signUp。
  if (typeof pending.isExistingUser === 'boolean') {
    params.isExistingUser = pending.isExistingUser;
  } else if (meta) {
    params.isExistingUser = meta.isExistingUser;
  }
  const { data, error } = await getCloud().auth.verifyOtp(params);
  if (error) throw error;
  return data;
}

export async function signOut() {
  forgetCloudEmail();
  const { error } = await getCloud().auth.signOut();
  if (error) throw error;
}

// localStorage 的键沿用旧数字 uid；从云 uid 稳定映射一个正整数。
export function cloudUidNumber(uid) {
  const s = String(uid || 'cloud');
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (Math.abs(h) % 900000) + 100000;
}

// 云 LLM：前端流式取回纯文本，业务后处理仍交后端。
// 每一次调用都带 system 消息（平台强制要求，缺失会被拒绝）。
export async function llmText({ system, prompt, conversationId, temperature, model }) {
  const sdk = getCloud();
  // SDK 的 llm.models.list() 返回裸数组（官方文档 + 真机取证），非 {data,error}；
  // 解构成 {data} 会拿到 undefined → 空数组 → 误报"暂时没有可用的模型"。SDK 失败会 throw。
  const models = await sdk.llm.models.list();
  const pool = (Array.isArray(models) ? models : []).filter((m) => m && m.disabled !== true);
  // TASK-0133：可选模型偏好（字符串或优先列表）。仅语义判定这类有严格延迟预算的调用传入；
  // 偏好全部不在可用列表时回退原首模型，聊天/翻译不传 model 时行为完全不变。
  const wanted = Array.isArray(model) ? model : (model ? [model] : []);
  let picked = null;
  for (const id of wanted) {
    picked = pool.find((m) => m.id === id);
    if (picked) break;
  }
  model = picked || pool[0];
  if (!model) throw new Error('暂时没有可用的模型');
  const messages = [
    { role: 'system', content: system || 'You are a helpful assistant. Be concise and helpful.' },
    { role: 'user', content: prompt }
  ];
  const params = { model: model.id, messages, stream: true };
  if (conversationId) params.conversationId = conversationId;
  if (typeof temperature === 'number') params.temperature = temperature;
  let text = '';
  for await (const chunk of sdk.llm.chat.completions.create(params)) {
    const delta = chunk && chunk.choices && chunk.choices[0] && chunk.choices[0].delta;
    if (delta && delta.content) text += delta.content;
  }
  return text;
}
