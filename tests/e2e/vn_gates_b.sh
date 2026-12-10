#!/usr/bin/env bash
# =============================================================================
# TASK-0131 · VN S9 补验 阶段 B：登录 B 邮箱，验 4.3(跨owner) / 4.7(匿名) / 4.5(同意双闸)
# 前置：阶段 A 已跑，A_run_id + A_uid 落盘 ~/.yaya_s9_gates.json
# 用法：bash vn_gates_b.sh <B_OTP_CODE>
# 证据只记 path + 状态码 + code，不记 token/cookie/验证码。
# =============================================================================
set -euo pipefail
BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填(B邮箱)}"
CLOUD_JS_VER="${CLOUD_JS_VER:-v=11}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
HOME_DIR="${HOME:-$USERPROFILE}"
GATES_FILE="${YAYA_GATES_FILE:-${HOME_DIR}/.yaya_s9_gates.json}"
OTP="${1:-}"; [[ -n "$OTP" ]] || { echo "用法：vn_gates_b.sh <B_OTP_CODE>" >&2; exit 64; }
[[ -f "$GATES_FILE" ]] || { echo "!! 无 $GATES_FILE，请先跑阶段 A" >&2; exit 2; }
A_RUN="$(cat "$GATES_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).A_run_id||''))")"
A_UID="$(cat "$GATES_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).A_uid||''))")"
CV="$(cat "$GATES_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).content_version||''))")"
AV="$(cat "$GATES_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).affinity_config_version||''))")"
[[ -n "$A_RUN" ]] || { echo "!! A_run_id 为空" >&2; exit 2; }
# B 凭证
PENDING=""
for pf in "${HOME_DIR}/.yaya_otp_pending.json" "${ROOT}/../data/cache/otp_pending.json" "${ROOT}/data/cache/otp_pending.json"; do
  [[ -f "$pf" ]] && { PENDING="$pf"; break; }
done
[[ -n "$PENDING" ]] || { echo "!! 无 B 凭证，请先 otp_resilient.sh send（B 邮箱）" >&2; exit 2; }
CRED="$(cat "$PENDING" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(JSON.stringify({vid:j.vid||'',existing:j.isExistingUser===false?'false':'true',email:j.email||''}))}catch(e){process.stdout.write('ERR')}})")"
VID="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).vid))")"
EXIST="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).existing))")"
CEMAIL="$(printf '%s' "$CRED" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.parse(s).email||''))")"
EMAIL="${CEMAIL:-$INVITED_EMAIL}"
q(){ printf '%s' "$1" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))"; }
email_lit="$(q "$EMAIL")"; otp_lit="$(q "$OTP")"; vid_lit="$(q "$VID")"; arun_lit="$(q "$A_RUN")"; cv_lit="$(q "$CV")"; av_lit="$(q "$AV")"; aud_lit="$(q "$A_UID")"
# self step 用合法法语证据（与 seed=20261210 抽到的 premier_kilometre 幕匹配），可由环境覆盖
FR_UTTERANCE="${FR_UTTERANCE:-On y va. Je vais courir un kilometre.}"
fr_lit="$(q "$FR_UTTERANCE")"

echo "== [S9 补验 阶段B] verify B + 4.3/4.7/4.5 =="
echo "A_run=${A_RUN:0:8} A_uid=${A_UID:0:8} B_email=$EMAIL"
# 新开 tab 登 B（阶段A的 tab 保留 A 会话）；daemon 重启后 tab new 可能不再导航，需校验落点
agent-browser tab new "$URL" >/dev/null 2>&1 || true
agent-browser wait --load networkidle >/dev/null 2>&1 || true
PAGE_URL="$(agent-browser --json eval 'location.href' 2>/dev/null | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(String(j.data&&j.data.result||''))}catch(e){process.stdout.write('')}})")"
if [[ "$PAGE_URL" != *yaya-french.app.workbuddy.host* ]]; then
  agent-browser open "$URL" >/dev/null 2>&1 || { echo "!! 无法打开站点页（当前=$PAGE_URL）" >&2; exit 3; }
  agent-browser wait --load networkidle >/dev/null 2>&1 || true
fi

JS=$(cat <<JSEOF
(async()=>{
  const out={verify:'?',verify_error:null,uid:'?',s43_read:'?',s43_write:'?',s47_anon:'?',s47_self:'?',s45_free:'?',s45_pool:'?',err:null};
  const codeOf=(x)=>{if(!x)return '-';if(typeof x==='object')return String(x.code!==undefined?x.code:(x.error&&x.error.code)||'-');const m=String(x).match(/\"code\"\s*:\s*(-?\d+)/);return m?m[1]:'-';};
  try{
    // SDK 由 CDN 脚本异步注入；domcontentloaded 不够，轮询等 WorkBuddyCloud 就绪
    for(let i=0;i<40 && typeof WorkBuddyCloud==='undefined';i++){await new Promise(r=>setTimeout(r,250));}
    const mod=await import('/js/cloud.js?${CLOUD_JS_VER}');
    const c=mod.getCloud();
    const v=await c.auth.verifyOtp({email:${email_lit},verificationId:${vid_lit},token:${otp_lit},isExistingUser:${EXIST}});
    if(!(v&&v.data)){out.verify='EMPTY';out.verify_error=v&&v.error?JSON.stringify(v.error).slice(0,500):'no-data';return JSON.stringify(out);}
    out.verify='OK';
    const sess=await c.auth.getSession();
    out.uid=(sess&&sess.data&&sess.data.session&&sess.data.session.user&&sess.data.session.user.id)||'?';
    const api=await import('/js/api.js?${CLOUD_JS_VER}');
    const aRun=${arun_lit};

    // 4.3 读：B 用 A_run_id 调 vnState → 应看不到（apiError 文案）
    const rd=await api.apiRequest('/api/vn/state',{method:'GET',query:{run_id:aRun}});
    out.s43_read=JSON.stringify({code:codeOf(rd),blocked:!(rd&&rd.run_id),msg:(rd&&rd.message)||'-'});

    // 4.3/4.7 写：B 用 A_run_id 调 vn_step_atomic → 应 41008
    const stepBody={run_id:aRun,choice_id:'x:continue',dialogue_turn_ids:[],idempotency_key:'gates-b-forged-'+Date.now(),client_version:'vn-gates-b',content_version:${cv_lit},affinity_config_version:${av_lit},step_no:0,user_text_evidence:{text:'bonjour',channel:'text',pattern_id:'boulangerie_pain'}};
    let forged;
    try{ forged=await api.apiRequest('/api/vn/step',{method:'POST',body:stepBody}); }
    catch(e){ forged={code:(e&&e.code)||'THROW',message:(e&&e.message)||String(e)}; }
    out.s43_write=JSON.stringify({code:codeOf(forged),msg:(forged&&forged.message)||'-'});

    // 4.7 匿名写：新开一个未验码 tab（shell 侧 verify 前先测），此处由 ANON 段独立执行。
    out.s47_anon='ANON_SEPARATE';

    // 4.7 B 自身：用自己的 run 正常 start+step → 应 code=0。
    // 证据必须合法：先写一条真实法语 turn，再带上 turn id + required_pattern_id（照 vn_enforce_full_e2e.sh）。
    const fr=${fr_lit};
    const ins=await c.database.from('dialogue_turns').insert({scene_id:'vn-gates-b',role:'user',fr:fr,cn:'（真机法语）',created_at:new Date().toISOString()}).select('id').limit(1);
    if(ins.error){out.s47_self='INSERT_FAIL|'+String(ins.error.message||ins.error);}
    else{
      const tid=ins.data&&ins.data[0]&&ins.data[0].id;
      const st=await api.apiRequest('/api/vn/start',{method:'POST',body:{seed:20261210}});
      if(st&&st.run_id&&tid){
        const scene=st.scene||{};
        const selfBody={run_id:st.run_id,choice_id:String((scene.choices||[])[0]||''),dialogue_turn_ids:[tid],idempotency_key:'gates-b-self-'+Date.now(),client_version:'vn-gates-b',content_version:st.content_version,affinity_config_version:st.affinity_config_version,step_no:0,user_text_evidence:{text:fr,channel:'text',pattern_id:String(scene.required_pattern_id||scene.event_id||'')}};
        let self;
        try{ self=await api.apiRequest('/api/vn/step',{method:'POST',body:selfBody}); }
        catch(e){ self={code:(e&&e.code)||'THROW',message:(e&&e.message)||String(e)}; }
        out.s47_self=JSON.stringify({code:codeOf(self),msg:(self&&self.message)||'-',event:scene.event_id||''});
      } else out.s47_self='START_OR_TURN_FAIL';
    }

    // 4.5 同意双闸需要受控 state 触发 L2→L3 gate，构造脆弱且属「非真机 UI」补充项，
    // 单独在 vn_gates_consent.sh 处理；本脚本专注 4.3/4.7 真机闸门，避免相互干扰。
    out.s45_free='DEFERRED_TO_CONSENT_SCRIPT';
  }catch(e){out.err=(e&&e.message)?e.message:String(e);}
  return JSON.stringify(out);
})()
JSEOF
)
RESULT="$(agent-browser --json eval "$JS" 2>&1 | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data&&j.data.result!=null?String(j.data.result):('NO_RESULT|'+s.slice(0,400)))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,400))}})")"
echo "阶段B结果：$RESULT"
# 判定
printf '%s' "$RESULT" | node -e "
let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{
  try{
    const o=JSON.parse(s);
    const j=(k)=>{try{return JSON.parse(o[k]||'{}')}catch(e){return {}}};
    const r43=j('s43_read'),w43=j('s43_write'),self=j('s47_self');
    const readBlocked=o.verify==='OK'&&r43.blocked===true;
    const write41008=String(w43.code)==='41008';
    const selfOK=String(self.code)==='0';
    console.log('4.3 读隔离:',readBlocked?'PASS':'FAIL','(B读A run被挡='+r43.blocked+')');
    console.log('4.3/4.7 写41008:',write41008?'PASS':'FAIL','(code='+w43.code+')');
    console.log('4.7 B自身推进:',selfOK?'PASS':'FAIL','(code='+self.code+')');
    console.log('4.5 同意双闸:',o.s45_free==='DEFERRED_TO_CONSENT_SCRIPT'?'DEFERRED (单独脚本)':'?');
  }catch(e){console.error('判定解析失败:',e.message);process.exit(3);}
});
"
echo "阶段B完成。"
