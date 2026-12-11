#!/usr/bin/env bash
# =============================================================================
# TASK-0140 · LLM models.list() 根因取证（登录后抓原始返回 + token 身份 + HTTP）
# -----------------------------------------------------------------------------
# 背景：真机 llmText() 报"暂时没有可用的模型"（verdict=NULL），但 owner 工具
#       enable_llm 显示 enabled=true / models.available 19 个。两者矛盾。
#       本脚本一次 eval 内抓三样证据，判定根因是「平台按终端用户 token 过滤」
#       还是「relay 转发丢鉴权/丢响应」：
#         ① sdk.llm.models.list() 原始返回（空数组？报错？）
#         ② verifyOtp 后 session 的 JWT payload（aud/sub/role/iss）——身份判定
#         ③ 经 relay 的所有 /llm|/model 请求 URL + status + 响应体
# 复用 otp_resilient.sh 的凭证落盘/回退链；验证码不回显、不落盘，验后即删。
#
# 用法：
#   # 先 otp_resilient.sh send 发码
#   bash llm_models_probe.sh <OTP_CODE>
# =============================================================================
set -euo pipefail

BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填}"
CLOUD_JS_VER="${CLOUD_JS_VER:-v=13}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
HOME_DIR="${HOME:-$USERPROFILE}"
HOME_PENDING="${HOME_DIR}/.yaya_otp_pending.json"
PENDING_FILE="${YAYA_OTP_PENDING_FILE:-$HOME_PENDING}"
REPO_PENDING="${ROOT}/../data/cache/otp_pending.json"
LEGACY_PENDING="${ROOT}/data/cache/otp_pending.json"
for _pf in "$PENDING_FILE" "$REPO_PENDING" "$LEGACY_PENDING"; do
  if [[ -f "$_pf" ]]; then PENDING_FILE="$_pf"; break; fi
done
[[ -f "$PENDING_FILE" ]] || { echo "!! 无凭证，请先 otp_resilient.sh send" >&2; exit 2; }

abort() { echo "!! 中止：$*" >&2; exit 1; }
OTP="${1:-}"
[[ -n "$OTP" ]] || abort "用法：llm_models_probe.sh <OTP_CODE>"

CRED="$(cat "$PENDING_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(JSON.stringify({vid:j.vid||'',existing:j.isExistingUser===false?'false':'true',email:j.email||''}))}catch(e){process.stdout.write('ERR')}})")"
[[ "$CRED" != "ERR" ]] || abort "凭证解析失败"
VID="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).vid))")"
EXIST="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).existing))")"
CEMAIL="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).email||''))")"
EMAIL="${CEMAIL:-$INVITED_EMAIL}"
[[ -n "$VID" ]] || abort "凭证 vid 为空"

email_lit="$(printf '%s' "$EMAIL" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"
otp_lit="$(printf '%s' "$OTP" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"
vid_lit="$(printf '%s' "$VID" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"

echo "== [LLM 根因取证] verify + 抓 models.list/token身份/HTTP（单次 eval）=="
agent-browser open "$URL" >/dev/null 2>&1 || abort "open 失败"
agent-browser wait --load domcontentloaded >/dev/null 2>&1 || true

JS=$(cat <<JSEOF
(async () => {
  const out = {verify:'?', verify_error:null, session:'?', models:'?', http:[], err:null};
  try {
    // 在 import SDK 之前 patch fetch，抓所有 /llm|/model 请求（SDK 用全局 fetch）
    const origFetch = window.fetch.bind(window);
    window.fetch = async function(input, init){
      const u = (typeof input==='string') ? input : ((input&&input.url)||'');
      let resp;
      try { resp = await origFetch(input, init); }
      catch(e){ out.http.push({url:String(u).slice(0,240), error:(e&&e.message)?e.message:String(e)}); throw e; }
      if (/llm|model/i.test(u)) {
        let body='';
        try { body = await resp.clone().text(); } catch(e){ body='(clone-fail)'; }
        out.http.push({url:String(u).slice(0,240), status:resp.status, body:String(body).slice(0,900)});
      }
      return resp;
    };
    const mod = await import('/js/cloud.js?${CLOUD_JS_VER}');
    const c = mod.getCloud();
    const v = await c.auth.verifyOtp({
      email: ${email_lit}, verificationId: ${vid_lit}, token: ${otp_lit}, isExistingUser: ${EXIST}
    });
    if (v && v.data) out.verify='OK';
    else { out.verify='EMPTY'; out.verify_error = v && v.error ? JSON.stringify(v.error).slice(0,400) : (v ? 'no-data/no-error' : 'null'); return JSON.stringify(out); }
    // ② token 身份：decode JWT payload（不打印完整 token）
    try {
      const s = await c.auth.getSession();
      const sess = s && ((s.data && s.data.session) || s.session);
      const tok = sess && (sess.access_token || sess.accessToken);
      if (tok && String(tok).split('.').length===3) {
        let claims={};
        try {
          const p = String(tok).split('.')[1].replace(/-/g,'+').replace(/_/g,'/');
          claims = JSON.parse(decodeURIComponent(escape(atob(p))));
        } catch(e){ claims={decode_err:(e&&e.message)?e.message:String(e)}; }
        out.session = JSON.stringify({has_token:true, sub:claims.sub, aud:claims.aud, role:claims.role, iss:claims.iss, aud_type:typeof claims.aud, claim_keys:Object.keys(claims)});
      } else {
        out.session = JSON.stringify({has_token:false, sess_keys: sess?Object.keys(sess):null, s_keys: s?Object.keys(s):null});
      }
    } catch(e){ out.session='ERR|'+((e&&e.message)?e.message:String(e)); }
    // ① models.list 原始返回
    try {
      const r = await c.llm.models.list();
      const arr = Array.isArray(r) ? r : ((r&&r.data)||[]);
      out.models = JSON.stringify({isArray:Array.isArray(r), topKeys:(r&&!Array.isArray(r))?Object.keys(r):null, len:arr.length,
        first:arr.slice(0,4).map(x=>({id:x.id,name:x.name,enabled:x.enabled,disabled:x.disabled}))});
    } catch(e){ out.models='ERR|'+((e&&e.message)?e.message:String(e)); }
  } catch(e){ out.err=(e&&e.message)?e.message:String(e); }
  return JSON.stringify(out);
})()
JSEOF
)

RESULT="$(agent-browser --json eval "$JS" 2>&1 | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data&&j.data.result!=null?String(j.data.result):('NO_RESULT|'+s.slice(0,400)))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,400))}})")"
echo "取证结果：$RESULT"

if printf '%s' "$RESULT" | grep -q '"verify":"OK"'; then
  rm -f "$HOME_PENDING" "$REPO_PENDING" "$LEGACY_PENDING" && echo "凭证已删除（一次性）。"
  exit 0
else
  echo "⚠ verify 未成功，凭证保留供同码重试。" >&2
  exit 3
fi
