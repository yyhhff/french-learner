#!/usr/bin/env bash
# =============================================================================
# TASK-0131 · VN S9 补验 阶段 A：登录 A 邮箱，vn_start 建 A_run，落盘 run_id + uid
# 阶段 B 用 vn_gates_b.sh 登录 B 邮箱后访问这个 A_run 验 41008。
# 复用 otp_resilient.sh 的凭证（主目录双写）；verify + vn_start 同一次 eval 完成。
# 用法：bash vn_gates_a.sh <A_OTP_CODE>
# =============================================================================
set -euo pipefail
BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填(A邮箱)}"
CLOUD_JS_VER="${CLOUD_JS_VER:-v=14}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
HOME_DIR="${HOME:-$USERPROFILE}"
GATES_FILE="${YAYA_GATES_FILE:-${HOME_DIR}/.yaya_s9_gates.json}"
OTP="${1:-}"; [[ -n "$OTP" ]] || { echo "用法：vn_gates_a.sh <A_OTP_CODE>" >&2; exit 64; }
# 凭证回退链（与 otp_resilient.sh 一致）
PENDING=""
for pf in "${HOME_DIR}/.yaya_otp_pending.json" "${ROOT}/../data/cache/otp_pending.json" "${ROOT}/data/cache/otp_pending.json"; do
  [[ -f "$pf" ]] && { PENDING="$pf"; break; }
done
[[ -n "$PENDING" ]] || { echo "!! 无凭证，请先 otp_resilient.sh send（A 邮箱）" >&2; exit 2; }

CRED="$(cat "$PENDING" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(JSON.stringify({vid:j.vid||'',existing:j.isExistingUser===false?'false':'true',email:j.email||''}))}catch(e){process.stdout.write('ERR')}})")"
[[ "$CRED" != "ERR" ]] || { echo "!! 凭证解析失败" >&2; exit 2; }
VID="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).vid))")"
EXIST="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).existing))")"
CEMAIL="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).email||''))")"
EMAIL="${CEMAIL:-$INVITED_EMAIL}"
[[ -n "$VID" ]] || { echo "!! vid 为空" >&2; exit 2; }

q(){ printf '%s' "$1" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))"; }
email_lit="$(q "$EMAIL")"; otp_lit="$(q "$OTP")"; vid_lit="$(q "$VID")"

echo "== [S9 补验 阶段A] verify A + vn_start 建 run =="
agent-browser open "$URL" >/dev/null 2>&1 || { echo "open 失败" >&2; exit 1; }
agent-browser wait --load domcontentloaded >/dev/null 2>&1 || true

JS=$(cat <<JSEOF
(async()=>{
  const out={verify:'?',verify_error:null,uid:'?',run:'?',err:null};
  try{
    const mod=await import('/js/cloud.js?${CLOUD_JS_VER}');
    const c=mod.getCloud();
    const v=await c.auth.verifyOtp({email:${email_lit},verificationId:${vid_lit},token:${otp_lit},isExistingUser:${EXIST}});
    if(!(v&&v.data)){out.verify='EMPTY';out.verify_error=v&&v.error?JSON.stringify(v.error):'no-data';return JSON.stringify(out);}
    out.verify='OK';
    const sess=await c.auth.getSession();
    out.uid=(sess&&sess.data&&sess.data.session&&sess.data.session.user&&sess.data.session.user.id)||'?';
    const api=await import('/js/api.js?${CLOUD_JS_VER}');
    const st=await api.apiRequest('/api/vn/start',{method:'POST',body:{seed:20261210}});
    if(!st||!st.run_id){out.err='start no run_id:'+JSON.stringify(st).slice(0,150);return JSON.stringify(out);}
    out.run=JSON.stringify({run_id:st.run_id,event:(st.scene&&st.scene.event_id)||'',content_version:st.content_version,affinity_config_version:st.affinity_config_version});
  }catch(e){out.err=(e&&e.message)?e.message:String(e);}
  return JSON.stringify(out);
})()
JSEOF
)
RESULT="$(agent-browser --json eval "$JS" 2>&1 | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data&&j.data.result!=null?String(j.data.result):('NO_RESULT|'+s.slice(0,300)))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,300))}})")"
echo "阶段A结果：$RESULT"
# 解析并落盘 run_id + uid（供阶段B用）
node -e "
const fs=require('fs');const o=JSON.parse(process.argv[1]);
if(o.verify!=='OK'||!o.run){console.error('阶段A失败，不落盘');process.exit(3);}
const run=JSON.parse(o.run);
fs.writeFileSync(process.argv[2],JSON.stringify({A_run_id:run.run_id,A_uid:o.uid,event:run.event,content_version:run.content_version,affinity_config_version:run.affinity_config_version,createdAt:Date.now()}));
console.log('A_run_id 已落盘：'+run.run_id.slice(0,8)+' uid='+o.uid+' event='+run.event);
" "$RESULT" "$GATES_FILE"
echo "阶段A完成。"
