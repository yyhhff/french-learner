// Wave 0 API 层：统一请求封装。账号系统后集中收口 credentials / CSRF / 401 拦截。
import { notify } from './store.js';
import { getCsrf, redirectToLogin, showAuthPrompt } from './auth.js';

async function apiRequest(path, options){
  options = options||{};
  const method = options.method||'GET';
  const headers = { 'Content-Type':'application/json', 'Accept':'application/json' };
  // 所有写操作带 CSRF；登录/注册/找回/重置用 skipCsrf 豁免（此时还没有会话）
  if(method!=='GET' && !options.skipCsrf){
    const csrf = getCsrf();
    if(csrf) headers['X-CSRF-Token'] = csrf;
  }
  const res = await fetch(path, {
    method,
    headers,
    // 关键：不带凭据时后端回落 uid=1（YU），所有操作会被当成 YU
    credentials:'include',
    body: options.body===undefined ? undefined : JSON.stringify(options.body)
  });
  let json;
  try { json = await res.json(); }
  catch(e){ throw new Error('服务返回了无法解析的内容'); }
  if(!json || typeof json.code!=='number'){
    throw new Error('服务响应格式异常');
  }
  if(json.code!==0){
    // 会话问题：整页跳登录，内存 state 天然归零；login.html 内 redirectToLogin 自动忽略，不死循环
    if(json.code===40101 || json.code===40103){
      redirectToLogin(location.pathname);
      return null;
    }
    // 无权限/未验证：只温和提示 + 引导浮层，绝不跳登录（否则验证页↔首页死循环）
    if(json.code===40301){
      notify(json.message || '验证邮箱后就能用这个功能啦～');
      showAuthPrompt();
      return null;
    }
    if(json.code===42901){
      notify('慢一点点，歇口气再试～');
      return null;
    }
    notify(json.message || '操作没成功，稍后再试一下～');
    return null;
  }
  return json.data;
}

/* ---------- 渲染 ---------- */

export { apiRequest };
