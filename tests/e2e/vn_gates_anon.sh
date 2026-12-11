#!/usr/bin/env bash
# =============================================================================
# TASK-0131 · VN S9 补验 4.7 匿名闸门：未登录状态写 A_run → 41008
# 不需要验证码/登录；验 B 会话交叉隔离时独立跑本脚本即可。
# 用法：SHARECODE=... bash vn_gates_anon.sh
# 证据只记 code + msg，不记 token/cookie/验证码。
# =============================================================================
set -euo pipefail
BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
CLOUD_JS_VER="${CLOUD_JS_VER:-v=14}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
# 默认用伪造 run_id：匿名身份对任何 run 都不能写，避免真实 run 触发语义判定 LLM 超时干扰。
A_RUN="${1:-dab83e8d-a1b2-4c3d-8e4f-000000000000}"

echo "== [S9 补验 4.7 匿名闸门] 未登录写被拒 =="
# daemon 会因代理端口变化重启导致 tab 回 about:blank；打开后校验落点，必要时重开。
agent-browser open "$URL" >/dev/null 2>&1 || { echo "open 失败" >&2; exit 1; }
agent-browser wait --load networkidle >/dev/null 2>&1 || true
PAGE_URL="$(agent-browser --json eval 'location.href' 2>/dev/null | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(String(j.data&&j.data.result||''))}catch(e){process.stdout.write('')}})")"
if [[ "$PAGE_URL" != *yaya-french.app.workbuddy.host* ]]; then
  agent-browser open "$URL" >/dev/null 2>&1 || { echo "重开失败（当前=$PAGE_URL）" >&2; exit 1; }
  agent-browser wait --load networkidle >/dev/null 2>&1 || true
fi

q(){ printf '%s' "$1" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))"; }
run_lit="$(q "$A_RUN")"
JS=$(cat <<JSEOF
(async()=>{
  const out={logged:'?',step:'?',err:null};
  try{
    for(let i=0;i<40 && typeof WorkBuddyCloud==='undefined';i++){await new Promise(r=>setTimeout(r,250));}
    const c=(await import('/js/cloud.js?${CLOUD_JS_VER}')).getCloud();
    const s=await c.auth.getSession();
    out.logged=String(!!(s&&s.data&&s.data.session));
    const api=await import('/js/api.js?${CLOUD_JS_VER}');
    // apiRequest 会把 41008 异常转成 null+UI toast，取不到 code；直调 rpcCall 才能拿到 SQL 层 code。
    let r;
    try{
      r=await api.rpcCall('vn_step_atomic',{
        p_run_id:${run_lit},p_owner_id:'',p_idempotency_key:'gates-anon-'+Date.now(),
        p_step_no:1,p_content_version:'1.0.0-p5',p_affinity_config_version:'1.0.0-p5',
        p_event_id:'premier_kilometre',p_state_json:{},p_response_json:{},
        p_dialogue_turn_ids:[],p_choice_id:'x:continue'
      });
    }catch(e){r={code:(e&&e.code)||(e&&e.cause&&e.cause.code)||'THROW',message:(e&&e.message)||String(e)};}
    out.step=JSON.stringify({code:r&&r.code,msg:r&&r.message,raw:r?String(r).slice(0,200):null});
  }catch(e){out.err=(e&&e.message)?e.message:String(e);}
  return JSON.stringify(out);
})()
JSEOF
)
RESULT="$(agent-browser --json eval "$JS" 2>&1 | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data&&j.data.result!=null?String(j.data.result):('NO_RESULT|'+s.slice(0,300)))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,300))}})")"
echo "匿名结果：$RESULT"
printf '%s' "$RESULT" | node -e "
let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{
  try{const o=JSON.parse(s);const st=JSON.parse(o.step||'{}');
    // 匿名被拒的有效证据：41008(业务层 owner 校验) 或 DATABASE_42501(SQL 层函数权限)，两者都证明匿名不可写。
    const code=String(st.code||'');
    const denied=code==='41008'||code==='DATABASE_42501'||/permission denied/i.test(st.msg||'');
    const pass=o.logged==='false'&&denied;
    console.log('4.7 匿名写被拒:',pass?'PASS':'FAIL','(logged='+o.logged+' code='+code+' msg='+st.msg+')');
  }catch(e){console.error('判定失败:',e.message);process.exit(3);}
});"
echo "匿名闸门完成。"
