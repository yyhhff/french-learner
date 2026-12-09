// 账号系统前端：会话 / CSRF / uid 隔离 / 登录页六态 / 账户与家庭组面板。
// 独立模块：刻意不 import api.js（避免循环依赖），login.html 可单独加载本文件。
// 所有 inline onclick 需要的出口在文件末尾统一挂到 window。
import { esc, notify, state } from './store.js';

const CSRF_KEY = 'yaya_csrf_token';
const A1_LAUNCH_KEY = 'a1_path_launched';
const AUTH_CAN_SWITCH = true; // 后端 POST /api/families/switch 已就位

let csrfToken = '';
let currentUidValue = 1;   // 离线/兼容模式回落 uid=1（YU），与后端无 cookie 回落一致
let authOffline = false;
let meCache = null;

/* ---------------- CSRF ---------------- */

function readCsrfCookie(){
  try{
    const parts = document.cookie ? document.cookie.split(';') : [];
    for(const p of parts){
      const i = p.indexOf('=');
      if(i < 0) continue;
      if(p.slice(0,i).trim() === 'yaya_csrf') return decodeURIComponent(p.slice(i+1).trim());
    }
  }catch(e){}
  return '';
}

function getCsrf(){
  if(csrfToken) return csrfToken;
  try{ csrfToken = sessionStorage.getItem(CSRF_KEY) || ''; }catch(e){}
  if(!csrfToken) csrfToken = readCsrfCookie();
  return csrfToken;
}

function setCsrf(v){
  csrfToken = String(v||'');
  try{
    if(csrfToken) sessionStorage.setItem(CSRF_KEY, csrfToken);
    else sessionStorage.removeItem(CSRF_KEY);
  }catch(e){}
}

/* ---------------- uid ---------------- */

function currentUid(){ return Number(currentUidValue) || 1; }

function setCurrentUid(uid){
  const n = Number(uid);
  const next = (isFinite(n) && n >= 1) ? Math.floor(n) : 1;
  if(next !== Number(currentUidValue)){
    // 切换账号：A1 台阶路径的「本会话已弹出」标志必须清掉，否则新账号漏引导
    try{ sessionStorage.removeItem(A1_LAUNCH_KEY); }catch(e){}
  }
  currentUidValue = next;
}

// uid=1（含离线兼容态）沿用原键；uid>=2 加 __uN 后缀，避免串档
function uidKey(base, uid){
  const n = Number(uid == null ? currentUid() : uid);
  return (!isFinite(n) || n <= 1) ? base : base + '__u' + Math.floor(n);
}

function isAuthOffline(){ return authOffline; }

/* ---------------- 轻量请求（不自动跳登录，供登录页/账户面板使用） ---------------- */

async function authFetch(path, options){
  options = options || {};
  const method = options.method || 'GET';
  const headers = { 'Accept':'application/json' };
  let body;
  if(options.body !== undefined){
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.body);
  }
  if(method !== 'GET' && !options.skipCsrf){
    const csrf = getCsrf();
    if(csrf) headers['X-CSRF-Token'] = csrf;
  }
  let res, json;
  try{
    res = await fetch(path, { method, headers, body, credentials:'include' });
    json = await res.json();
  }catch(e){
    const err = new Error('网络好像开小差了，稍后再试～');
    err.code = 0; err.offline = true;
    throw err;
  }
  if(!json || typeof json.code !== 'number'){
    const err = new Error('服务返回了无法解析的内容');
    throw err;
  }
  if(json.code !== 0){
    const err = new Error(json.message || '操作没成功，稍后再试一下～');
    err.code = json.code;
    throw err;
  }
  return json.data;
}

/* ---------------- 启动 / 跳转 ---------------- */

function isLoginPage(){
  return /\/login\.html$/.test(location.pathname);
}

function safeNext(next){
  if(typeof next !== 'string' || !next || next.charAt(0) !== '/' || next.slice(0,2) === '//') return '/';
  // 防御 next 自指：若 next 本身就是 login.html，验码成功后会被原样跳回登录页，
  // 再叠加 cloud-login.js boot() 的 session 跳转，形成 login→login 无限循环。
  let pathname = '';
  try{
    pathname = new URL(next, location.origin).pathname;
  }catch(e){
    return '/';
  }
  if(/\/login\.html$/.test(pathname)) return '/';
  return next;
}

async function bootstrapAuth(){
  try{
    const me = await authFetch('/api/auth/me');
    meCache = me || null;
    state.me = meCache;
    setCurrentUid(meCache && meCache.id);
    authOffline = false;
    return meCache;
  }catch(e){
    meCache = null;
    state.me = null;
    if(e && (e.code === 40103 || e.code === 40101)){
      setCsrf('');      // 会话已失效，连带清掉陈旧的 CSRF，避免写请求带旧 token
      setCurrentUid(1);
      return null;
    }
    authOffline = true;
    return null;
  }
}

// next 只接受站内路径；step 用于迁移账号强制改密；login.html 内调用直接忽略，杜绝 401 死循环
function redirectToLogin(next, step, email){
  if(isLoginPage()) return;
  const url = new URL('/login.html', location.origin);
  url.searchParams.set('next', safeNext(next || location.pathname + location.search));
  // 分享网关按每个 URL 自身的 sharecode 放行；只放在 next 里会被判「链接不完整」403。
  const sharecode = new URLSearchParams(location.search).get('sharecode');
  if(sharecode) url.searchParams.set('sharecode', sharecode);
  if(step) url.searchParams.set('step', step);
  if(email) url.searchParams.set('email', email);
  location.replace(url.pathname + url.search);
}

async function clearSession(){
  try{ await authFetch('/api/auth/logout', { method:'POST' }); }catch(e){}
  setCsrf('');
  meCache = null;
  state.me = null;
  setCurrentUid(1);
}

function switchFamilyMember(uid){
  if(!AUTH_CAN_SWITCH){ notify('家庭互切还没开放，先重新登录一下吧～'); return; }
  authFetch('/api/families/switch', { method:'POST', body:{ user_id:Number(uid) } })
    .then(data=>{
      if(data && data.csrf_token) setCsrf(data.csrf_token);
      location.replace('/');
    })
    .catch(e=>notify(e.message || '切换没成功，稍后再试～'));
}

/* ---------------- 温和提示浮层（40301） ---------------- */

function showAuthPrompt(){
  const ov = document.getElementById('authPromptOverlay');
  if(ov) ov.classList.remove('hidden');
}
function closeAuthPrompt(){
  const ov = document.getElementById('authPromptOverlay');
  if(ov) ov.classList.add('hidden');
}
async function authPromptResend(){
  try{
    const d = await authFetch('/api/auth/email/resend', { method:'POST' });
    notify(d && d.delivered === false
      ? '验证信暂时寄不出去，不过学习不受影响，慢慢来 🌱'
      : '验证信已经重新寄出啦，去看看收件箱吧～');
  }catch(e){ notify(e.message); }
}

/* ---------------- 账户与家庭组面板 ---------------- */

function el(id){ return document.getElementById(id); }

function openAccountPanel(){
  const ov = el('accountOverlay');
  if(!ov) return;
  ov.classList.remove('hidden');
  renderAccountPanel();
}
function closeAccountPanel(){
  const ov = el('accountOverlay');
  if(ov) ov.classList.add('hidden');
}

async function renderAccountPanel(){
  const box = el('accountContent');
  if(!box) return;
  box.innerHTML = '<div class="ac-loading">正在整理你的账号信息…</div>';
  let me = meCache;
  try{
    me = await authFetch('/api/auth/me');
    meCache = me; state.me = me; setCurrentUid(me && me.id);
  }catch(e){
    box.innerHTML = '<div class="ac-msg">'+esc(e.message)+'</div>';
    return;
  }
  let family = null, members = [];
  try{ const f = await authFetch('/api/families'); family = (f && f.family) || null; }catch(e){}
  if(family){
    try{ const m = await authFetch('/api/families/members'); members = (m && m.members) || []; }catch(e){}
  }

  const name = me.username || '呀呀学习者';
  const initial = String(name || me.email || '呀').charAt(0).toUpperCase();
  let html = ''
    + '<div class="ac-head">'
    +   '<div class="ac-head-avatar">'+esc(initial)+'</div>'
    +   '<div class="ac-head-copy"><b>'+esc(name)+'</b>'
    +     '<small>'+esc(me.email || '还没绑定邮箱')+'</small></div>'
    + '</div>'
    + '<div class="ac-level">当前 <b>'+esc(me.cefr_level || 'A2')+'</b> → 目标 <b>'+esc(me.target_level || 'B2')+'</b>'
    +   (me.role === 'admin' ? '<span class="ac-role">管理员</span>' : '')+'</div>';

  if(!me.email_verified){
    html += '<div class="ac-banner">📮 还没验证邮箱。验证后就能用家庭组和改密码啦，学习不受影响～'
      +   '<button class="ac-inline-btn" onclick="accountResendVerify()">重发验证信</button></div>';
  }
  if(me.must_change_password){
    html += '<div class="ac-banner">🌱 你现在用的是迁移来的临时密码，换成自己的更安心～'
      +   '<button class="ac-inline-btn" onclick="accountGoChange()">去改密码</button></div>';
  }

  html += '<div class="ac-sec-title">👨‍👩‍👧 家庭组</div>';
  if(family){
    html += '<div class="ac-family-card">'
      +   '<div class="ac-family-name">'+esc(family.name || '我的家庭')+'</div>'
      +   '<div class="ac-invite">邀请码 <b>'+esc(family.invite_code || '')+'</b>'
      +     '<button class="ac-inline-btn" onclick="accountCopyInvite()">复制</button></div>'
      + '</div>';
    html += '<div class="ac-member-list">';
    members.forEach(m=>{
      const self = Number(m.id) === currentUid();
      const who = m.username || m.email || '家庭成员';
      html += '<div class="ac-member'+(self?' on':'')+'">'
        +   '<div class="ac-member-av">'+esc(String(who).charAt(0).toUpperCase())+'</div>'
        +   '<div class="ac-member-meta"><b>'+esc(who)+'</b><small>'+esc(m.email || '')+'</small></div>'
        +   (self ? '<span class="ac-self">当前账号</span>'
                : (AUTH_CAN_SWITCH ? '<button class="ac-switch" onclick="switchFamilyMember('+Number(m.id)+')">切换到 TA</button>' : ''))
        + '</div>';
    });
    html += '</div>';
    html += '<button class="ac-ghost" onclick="accountLeaveFamily()">离开家庭组</button>';
  }else{
    html += '<div class="ac-family-empty">还没有家庭组。建一个，或输入家人的邀请码，就能在同设备上一键互切啦 🌱</div>'
      +   '<div class="ac-field"><input id="acFamilyName" type="text" maxlength="30" placeholder="给家庭组起个名字（可留空）">'
      +     '<button class="ac-primary" onclick="accountCreateFamily()">创建家庭组</button></div>'
      +   '<div class="ac-field"><input id="acInviteCode" type="text" maxlength="40" placeholder="输入家人给你的邀请码">'
      +     '<button class="ac-primary" onclick="accountJoinFamily()">加入家庭组</button></div>';
  }

  html += '<div class="ac-sec-title">账号操作</div>'
    +   '<div class="ac-actions">'
    +     '<button class="ac-ghost" onclick="accountGoChange()">修改密码</button>'
    +     '<button class="ac-ghost" onclick="accountLogout()">退出登录</button>'
    +   '</div>';
  box.innerHTML = html;
}

function accountGoChange(){
  closeAccountPanel();
  const u = new URL('/login.html', location.origin);
  u.searchParams.set('step','change');
  u.searchParams.set('next', location.pathname + location.search);
  if(meCache && meCache.email) u.searchParams.set('email', meCache.email);
  location.replace(u.pathname + u.search);
}

async function accountCreateFamily(){
  const name = (el('acFamilyName') && el('acFamilyName').value || '').trim();
  try{
    await authFetch('/api/families', { method:'POST', body:{ name:name || '我的家庭' } });
    notify('家庭组建好啦，把邀请码给家人吧 🌱');
    renderAccountPanel();
  }catch(e){ notify(e.message); }
}

async function accountJoinFamily(){
  const code = (el('acInviteCode') && el('acInviteCode').value || '').trim();
  if(!code){ notify('先填上邀请码～'); return; }
  try{
    await authFetch('/api/families/join', { method:'POST', body:{ invite_code:code } });
    notify('加入成功，家人就在下面啦 🌱');
    renderAccountPanel();
  }catch(e){ notify(e.message); }
}

async function accountLeaveFamily(){
  if(!window.confirm('要离开这个家庭组吗？学习进度都留在各自账号里，不会丢的 🌱')) return;
  try{
    await authFetch('/api/families/leave', { method:'POST' });
    notify('已经离开家庭组啦～');
    renderAccountPanel();
  }catch(e){ notify(e.message); }
}

async function accountResendVerify(){
  try{
    const d = await authFetch('/api/auth/email/resend', { method:'POST' });
    notify(d && d.delivered === false
      ? '验证信暂时寄不出去，不过学习不受影响，慢慢来 🌱'
      : '验证信已经重新寄出啦，去看看收件箱吧～');
  }catch(e){ notify(e.message); }
}

async function accountCopyInvite(){
  const b = el('accountContent');
  const code = b && b.querySelector('.ac-invite b');
  if(!code) return;
  try{
    await navigator.clipboard.writeText(code.textContent);
    notify('邀请码复制好啦～');
  }catch(e){ notify('复制没成功，手动选中邀请码就好～'); }
}

async function accountLogout(){
  await clearSession();
  closeAccountPanel();
  location.replace('/login.html');
}

/* ---------------- 登录页六态 ---------------- */

function authMsg(text){
  const box = el('authMsg');
  if(box) box.textContent = text || '';
}

function setAuthBusy(busy){
  document.querySelectorAll('.auth-step button[type="submit"], .auth-submit').forEach(b=>{
    b.disabled = !!busy;
  });
}

function authGoStep(step){
  const allowed = ['login','register','forgot','reset','change','verify'];
  const s = allowed.indexOf(step) >= 0 ? step : 'login';
  document.querySelectorAll('.auth-step').forEach(sec=>{
    sec.classList.toggle('hidden', sec.id !== ('step-'+s));
  });
  try{
    const u = new URL(location.href);
    u.searchParams.set('step', s);
    history.replaceState(null, '', u.pathname + u.search);
  }catch(e){}
  window.scrollTo(0,0);
}

function authInitLoginPage(){
  if(typeof location === 'undefined') return; // Node 单测：只桩 document，没有 location
  if(!el('step-login')) return;
  const q = new URLSearchParams(location.search);
  const step = q.get('step') || 'login';
  const email = q.get('email') || '';
  const token = q.get('token') || '';
  if(email){
    ['loginEmail','regEmail','forgotEmail','changeEmail'].forEach(id=>{ const n = el(id); if(n && !n.value) n.value = email; });
  }
  if(token && el('resetToken')) el('resetToken').value = token;
  authGoStep(step);
  if(step === 'change') authMsg('先把密码换成你自己的吧 🌱 顺口好记最重要～');
  if(step === 'verify') authMsg('邮箱验证好啦 🌱 回呀呀继续学吧～');
  if(q.get('verified') === '1') authMsg('邮箱验证好啦 🌱 回呀呀继续学吧～');
  authUpdateOfflineBar();
}

function authUpdateOfflineBar(){
  const bar = el('loginOffline');
  if(bar) bar.classList.toggle('hidden', navigator.onLine !== false);
}

async function authLoginSubmit(){
  const email = ((el('loginEmail') && el('loginEmail').value) || '').trim();
  const password = (el('loginPassword') && el('loginPassword').value) || '';
  if(!email || !password){ authMsg('填上邮箱和密码就好～'); return; }
  setAuthBusy(true);
  authMsg('正在慢慢登录…');
  try{
    const data = await authFetch('/api/auth/login', { method:'POST', body:{ email, password }, skipCsrf:true });
    setCsrf(data && data.csrf_token);
    if(data && data.must_change_password){
      const u = new URL(location.href);
      u.searchParams.set('step','change');
      u.searchParams.set('email', email);
      history.replaceState(null,'',u.pathname+u.search);
      authGoStep('change');
      authMsg('先把密码换成你自己的吧 🌱 呀呀用的是迁移来的临时密码，顺口好记最重要～');
      return;
    }
    location.replace(safeNext(new URLSearchParams(location.search).get('next')));
  }catch(e){ authMsg(e.message || '再试一次就好～'); }
  finally{ setAuthBusy(false); }
}

async function authRegisterSubmit(){
  const email = ((el('regEmail') && el('regEmail').value) || '').trim();
  const password = (el('regPassword') && el('regPassword').value) || '';
  const username = ((el('regUsername') && el('regUsername').value) || '').trim();
  const cefr = (el('regCefr') && el('regCefr').value) || '';
  const target = (el('regTarget') && el('regTarget').value) || '';
  if(!email || !password){ authMsg('填上邮箱和密码就好～'); return; }
  setAuthBusy(true);
  authMsg('正在给你准备账号…');
  try{
    const body = { email, password };
    if(username) body.username = username;
    if(cefr) body.cefr_level = cefr;
    if(target) body.target_level = target;
    await authFetch('/api/auth/register', { method:'POST', body, skipCsrf:true });
    // 注册接口只建账号不下发会话；直接用同一组凭据登录，少输入一次
    const data = await authFetch('/api/auth/login', { method:'POST', body:{ email, password }, skipCsrf:true });
    setCsrf(data && data.csrf_token);
    location.replace(safeNext(new URLSearchParams(location.search).get('next')));
  }catch(e){ authMsg(e.message || '再试一次就好～'); }
  finally{ setAuthBusy(false); }
}

async function authForgotSubmit(){
  const email = ((el('forgotEmail') && el('forgotEmail').value) || '').trim();
  if(!email){ authMsg('先填邮箱，我们再帮你想办法～'); return; }
  setAuthBusy(true);
  authMsg('正在寄信…');
  try{
    await authFetch('/api/auth/password/forgot', { method:'POST', body:{ email }, skipCsrf:true });
    authMsg('如果这个邮箱在我们这儿，重置信已经寄出啦～看看收件箱吧 🌱');
  }catch(e){ authMsg(e.message || '再试一次就好～'); }
  finally{ setAuthBusy(false); }
}

async function authResetSubmit(){
  const token = ((el('resetToken') && el('resetToken').value) || new URLSearchParams(location.search).get('token') || '').trim();
  const password = (el('resetPassword') && el('resetPassword').value) || '';
  if(!token || !password){ authMsg('把重置链接里的令牌和新密码都填上～'); return; }
  setAuthBusy(true);
  authMsg('正在换密码…');
  try{
    await authFetch('/api/auth/password/reset', { method:'POST', body:{ token, new_password:password }, skipCsrf:true });
    authGoStep('login');
    authMsg('密码换好啦，用新密码登录吧 🌱');
  }catch(e){ authMsg(e.message || '再试一次就好～'); }
  finally{ setAuthBusy(false); }
}

async function authChangeSubmit(){
  const email = ((el('changeEmail') && el('changeEmail').value) || '').trim();
  const oldPassword = (el('changeOld') && el('changeOld').value) || '';
  const newPassword = (el('changeNew') && el('changeNew').value) || '';
  if(!email || !oldPassword || !newPassword){ authMsg('邮箱、旧密码、新密码都要填哦～'); return; }
  setAuthBusy(true);
  authMsg('正在换密码…');
  try{
    await authFetch('/api/auth/password/change', { method:'POST', body:{ old_password:oldPassword, new_password:newPassword } });
    // 改密会踢掉全部 session：立刻用新密码重新登录，避免用户被卡在登录页
    const data = await authFetch('/api/auth/login', { method:'POST', body:{ email, password:newPassword }, skipCsrf:true });
    setCsrf(data && data.csrf_token);
    location.replace(safeNext(new URLSearchParams(location.search).get('next')));
  }catch(e){ authMsg(e.message || '再试一次就好～'); }
  finally{ setAuthBusy(false); }
}

// Node 单测会 import 本模块且只桩 document、不桩 window/location：顶层访问需守卫，避免测试崩
if(typeof window !== 'undefined' && typeof window.addEventListener === 'function'){
  window.addEventListener('offline', authUpdateOfflineBar);
  window.addEventListener('online', authUpdateOfflineBar);
}
if(typeof document !== 'undefined'){
  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', authInitLoginPage);
  else authInitLoginPage();
}

/* ---------------- 导出 ---------------- */

export {
  AUTH_CAN_SWITCH, bootstrapAuth, clearSession, closeAccountPanel, closeAuthPrompt,
  currentUid, getCsrf, isAuthOffline, openAccountPanel, redirectToLogin, setCsrf,
  setCurrentUid, showAuthPrompt, switchFamilyMember, uidKey,
  accountCopyInvite, accountCreateFamily, accountGoChange, accountJoinFamily,
  accountLeaveFamily, accountLogout, accountResendVerify,
  authChangeSubmit, authForgotSubmit, authGoStep, authInitLoginPage, authLoginSubmit,
  authMsg, authPromptResend, authRegisterSubmit, authResetSubmit
};

if(typeof window !== 'undefined') Object.assign(window, {
  AUTH_CAN_SWITCH, bootstrapAuth, clearSession, closeAccountPanel, closeAuthPrompt,
  currentUid, getCsrf, isAuthOffline, openAccountPanel, redirectToLogin, setCsrf,
  setCurrentUid, showAuthPrompt, switchFamilyMember, uidKey,
  accountCopyInvite, accountCreateFamily, accountGoChange, accountJoinFamily,
  accountLeaveFamily, accountLogout, accountResendVerify,
  authChangeSubmit, authForgotSubmit, authGoStep, authInitLoginPage, authLoginSubmit,
  authMsg, authPromptResend, authRegisterSubmit, authResetSubmit
});
