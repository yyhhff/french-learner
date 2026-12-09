// 云服务版登录页：邮箱验证码登录 + 邀请名单校验。
import { getSession, rememberCloudEmail, sessionEmail, sendEmailCode, verifyEmailCode, isInvited, signOut } from './cloud.js?v=8';

const params = new URLSearchParams(location.search);
const next = params.get('next') || '/';

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function showMessage(msg) {
  let box = document.getElementById('authMsg');
  if (!box) {
    box = document.createElement('div');
    box.id = 'authMsg';
    box.className = 'auth-msg';
    box.setAttribute('role', 'status');
    box.setAttribute('aria-live', 'polite');
    const card = document.querySelector('.auth-card');
    if (card) card.prepend(box);
  }
  box.textContent = msg || '';
}

async function boot() {
  const card = document.querySelector('.auth-card');
  if (!card) return;
  let existing = null;
  let sessionError = null;
  try {
    existing = await getSession();
  } catch (e) {
    // 旧会话的 refresh_token 失效时，SDK 的 sessions.ensure() 会抛 invalid_grant。
    // 不能像以前那样吞掉错误就渲染表单：残留 session 会让下一次 getSession 再次抛错。
    sessionError = e;
  }
  // 只有「session 存在 + 本地邮箱缓存 uid 匹配 + 取 session 没报错」才是完整登录态。
  // 残缺态、缓存缺失/uid 不匹配、取 session 抛错，统一先清掉 SDK 残留 session
  // 与本地 email 缓存，再渲染登录表单，让用户重新走一遍验证码流程。
  if (existing && sessionEmail(existing) && !sessionError) {
    location.replace(next);
    return;
  }
  await signOut().catch(() => {});

  card.replaceChildren();
  card.appendChild(el('div', '🌱', 'auth-emoji'));
  card.appendChild(el('h2', '欢迎回来'));
  card.appendChild(el('p', '输入邀请邮箱，收一封验证码就能继续学。', 'auth-lead'));

  const emailLabel = el('label', '邀请邮箱', 'auth-label');
  emailLabel.htmlFor = 'cloudEmail';
  const email = el('input', null, 'auth-input');
  email.id = 'cloudEmail';
  email.type = 'email';
  email.autocomplete = 'email';
  email.placeholder = '你的邀请邮箱';

  const codeLabel = el('label', '验证码', 'auth-label');
  codeLabel.htmlFor = 'cloudCode';
  const code = el('input', null, 'auth-input');
  code.id = 'cloudCode';
  code.type = 'text';
  code.inputMode = 'numeric';
  code.autocomplete = 'one-time-code';
  code.placeholder = '邮件里的验证码';
  code.disabled = true;

  const sendBtn = el('button', '获取验证码', 'auth-submit');
  sendBtn.type = 'button';
  const verifyBtn = el('button', '登录，继续学', 'auth-submit');
  verifyBtn.type = 'button';
  verifyBtn.disabled = true;

  card.append(emailLabel, email, sendBtn, codeLabel, code, verifyBtn);

  let pending = null;
  sendBtn.addEventListener('click', async () => {
    const value = email.value.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
      showMessage('先填一个有效的邮箱吧～');
      return;
    }
    sendBtn.disabled = true;
    showMessage('正在发送验证码…');
    try {
      pending = await sendEmailCode(value);
      code.disabled = false;
      verifyBtn.disabled = false;
      showMessage('验证码已发出，去邮箱看一下～');
    } catch (e) {
      showMessage('验证码发送失败，稍后再试一下～');
    } finally {
      sendBtn.disabled = false;
    }
  });

  verifyBtn.addEventListener('click', async () => {
    if (!pending || pending.email !== email.value.trim()) {
      showMessage('请先获取当前邮箱的验证码。');
      return;
    }
    const token = code.value.trim();
    if (!token) {
      showMessage('填上邮件里的验证码吧～');
      return;
    }
    verifyBtn.disabled = true;
    showMessage('正在确认…');
    try {
      // 1) 验码：失败只可能是验证码错或过期，保留原文案。
      let session = null;
      try {
        // SDK 的 verifyOtp() 成功后已把完整 session 作为 data 返回（内部 postForSession）。
        // 直接复用它，绝不在成功路径再调 getSession()：那会触发 sessions.ensure()
        // 对旧会话做自动续期，失效的 refresh_token 会抛 invalid_grant 并被 SDK 抛弃。
        session = await verifyEmailCode(pending, token);
      } catch (e) {
        showMessage('验证码不对或已过期，重新试一次吧～');
        return;
      }
      // 极端情况：SDK 没带回 session 才兜底读一次；读不到也吞掉异常，避免未捕获 rejection。
      if (!session) {
        session = await getSession().catch(() => null);
      }
      // 用户输入的邮箱已通过验证码验证（拥有权已证明），直接用它做邀请判定；
      // 不走 getUser()——它请求 /auth/v1/user/me，经 relay 会被剥 Bearer 而 401。
      const email = pending.email;
      // 2) 验码成功即证明邮箱归属：先绑定云 uid 持久化，再做名单判定。
      // 这样即使名单 RPC 失败，刷新后 requireInvitedUser 也能读到 email，
      // 走云端 is_invited 权威判定，不会落到 no-email 死循环。
      rememberCloudEmail(session, email);
      // 3) 名单查询：RPC/网络失败与验证码无关，单独文案，不再误报验证码错。
      let invited = false;
      try {
        invited = email && await isInvited(email);
      } catch (e) {
        showMessage('暂时无法确认邀请资格，请稍后再试～');
        return;
      }
      if (!invited) {
        await signOut();
        showMessage('这个邮箱不在邀请名单里，暂时不能进入呀呀。');
        return;
      }
      location.replace(next);
    } catch (e) {
      // 其余异常（signOut / getSession 等）兜底，避免未捕获的 Promise rejection。
      showMessage('登录暂时不可用，请稍后再试～');
    } finally {
      verifyBtn.disabled = false;
    }
  });
}

boot().catch(() => showMessage('登录暂时不可用，请稍后再试～'));
