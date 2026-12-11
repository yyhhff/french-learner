#!/usr/bin/env bash
# =============================================================================
# TASK-0134 · 4.5 同意双闸真机 UI 补验（真实页面 DOM 点击，不造假）
# -----------------------------------------------------------------------------
# 关键纪律（TASK-0134 踩坑根治）：
#   session 只在同一页面上下文的 cloud.js SDK 单例里有效；verify 后停在 login.html，
#   二次 agent-browser open 会重建上下文 → getSession=null → 剧情页无 tabVn。
#   故：verify 成功后在同一 eval 内 location.replace(next) 回主页（等价 cloud-login.js
#   正常登录流程），等 main.js 初始化出剧情 UI，再走真实 DOM 点击。
#
# 用法：
#   # 先 otp_resilient.sh send 发码（A 邮箱），用户给码后：
#   bash vn_gates_consent_ui.sh <OTP_CODE>
# 判定：
#   ① 自然剧情推进到 consent 闸门：不选/自由文本 → 41006，reason ∈ 三枚举，无 41007
#   ② 点页面「同意句」池内按钮 + 输入同句法语 → 推进 code=0
# 截图/网络证据落 data/output/vn_consent_ui_<时间戳>/；敏感值不落盘、不回显。
# =============================================================================
set -euo pipefail

BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
NEXT="/?sharecode=${SHARECODE}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
# TASK-0135：走持久化 session（与 otp_resilient.sh 共用），登录态跨 daemon 重启自动恢复。
SESSION_NAME="${YAYA_E2E_SESSION:-yaya-e2e}"
AB() { agent-browser --session "$SESSION_NAME" --restore "$@"; }
EVID_DIR="${ROOT}/data/output/vn_consent_ui_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$EVID_DIR"
HOME_DIR="${HOME:-$USERPROFILE}"
PENDING_FILE="${YAYA_OTP_PENDING_FILE:-${HOME_DIR}/.yaya_otp_pending.json}"
REPO_PENDING="${ROOT}/../data/cache/otp_pending.json"
LEGACY_PENDING="${ROOT}/data/cache/otp_pending.json"
for _pf in "$PENDING_FILE" "$REPO_PENDING" "$LEGACY_PENDING"; do
  [[ -f "$_pf" ]] && PENDING_FILE="$_pf" && break
done
[[ -f "$PENDING_FILE" ]] || { echo "!! 无凭证，请先 otp_resilient.sh send" >&2; exit 2; }
OTP="${1:-}"
[[ -n "$OTP" ]] || { echo "!! 用法：vn_gates_consent_ui.sh <OTP_CODE>" >&2; exit 2; }

abort() { echo "!! 中止：$*" >&2; exit 1; }
parse_result() {
  node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data&&j.data.result!=null?String(j.data.result):'NO_RESULT|'+s.slice(0,400))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,400))}})"
}

# 读凭证（vid + isExistingUser + email），MSYS 路径用 cat|stdin 喂 node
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
next_lit="$(printf '%s' "$NEXT" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"

echo "== [4.5 同意双闸真机 UI] verify + 回主页 + 页面按钮取证 =="
AB open "$URL" >/dev/null 2>&1 || abort "open 失败"
AB wait --load domcontentloaded >/dev/null 2>&1 || true

# ---- 阶段1：同一次 eval 内 verify + location.replace 回主页（重建上下文前带回 session）----
LOGIN_JS=$(cat <<JSEOF
(async () => {
  const out = {verify:'?', nav:'?', err:null};
  try {
    const mod = await import('/js/cloud.js?v=13');
    const c = mod.getCloud();
    const v = await c.auth.verifyOtp({
      email: ${email_lit}, verificationId: ${vid_lit}, token: ${otp_lit},
      isExistingUser: ${EXIST}
    });
    if (v && v.data) out.verify = 'OK';
    else { out.verify = 'EMPTY'; out.err = v && v.error ? JSON.stringify(v.error).slice(0,200) : 'no-data'; return JSON.stringify(out); }
    // 关键：主页 requireInvitedUser() 要求 localStorage 的 yaya_cloud_email（uid+email 绑定），
    // 漏了这步会被判 no-email 跳回 login.html。与 cloud-login.js 正常登录流程一致。
    mod.rememberCloudEmail(v.data, ${email_lit});
    // 与 cloud-login.js 正常登录一致：验码成功后跳回主页，主页 boot 从 SDK 单例恢复 session。
    location.replace(${next_lit});
    out.nav = 'GO';
  } catch(e) { out.err = String(e&&e.message||e).slice(0,250); }
  return JSON.stringify(out);
})()
JSEOF
)
LOGIN_RAW="$(AB --json eval "$LOGIN_JS" 2>&1)" || abort "verify/nav eval 失败：${LOGIN_RAW:0:300}"
LOGIN="$(printf '%s' "$LOGIN_RAW" | parse_result)"
echo "验码+回主页：$LOGIN" | tee "$EVID_DIR/00_login.json"
printf '%s' "$LOGIN" | grep -q '"verify":"OK"' || abort "验码失败：$LOGIN"

# 等主页 main.js 初始化（requireInvitedUser + 剧情 UI 渲染）
READY_JS=$(cat <<'JSEOF'
(async () => {
  const sleep = ms => new Promise(r=>setTimeout(r,ms));
  for (let i=0;i<60;i++){
    if (location.pathname !== '/' && location.pathname !== '/index.html') { await sleep(200); continue; }
    if (window.state && typeof window.vnInit==='function' && document.getElementById('tabVn')) {
      return JSON.stringify({ready:true, url:location.href, path:location.pathname});
    }
    await sleep(200);
  }
  // 失败诊断：区分 session 未恢复 / email 绑定缺失，便于一次性定位
  let sessionState='?', lsKeys=[];
  try {
    const mod=await import('/js/cloud.js?v=13');
    const c=mod.getCloud();
    const s=await c.auth.getSession();
    sessionState=(s&&s.data&&s.data.session)?'OK':'NONE';
  } catch(e){ sessionState='ERR:'+String(e&&e.message||e).slice(0,80); }
  try { for(let i=0;i<localStorage.length;i++) lsKeys.push(localStorage.key(i)); } catch(e){}
  return JSON.stringify({ready:false, url:location.href, path:location.pathname,
    hasState:!!window.state, hasInit:typeof window.vnInit==='function', hasTab:!!document.getElementById('tabVn'),
    session:sessionState, lsKeys});
})()
JSEOF
)
READY_RAW="$(AB --json eval "$READY_JS" 2>&1)" || abort "就绪探测 eval 失败：${READY_RAW:0:300}"
READY="$(printf '%s' "$READY_RAW" | parse_result)"
echo "主页就绪：$READY" | tee "$EVID_DIR/01_ready.json"
printf '%s' "$READY" | grep -q '"ready":true' || abort "主页剧情 UI 未就绪：$READY"
AB screenshot "$EVID_DIR/01_home_ready.png" >/dev/null 2>&1 || true

# ---- 阶段2：真实 DOM 点击推进剧情到 consent 闸门（不选 → 41006）----
DRIVE_JS=$(cat <<'JSEOF'
(async () => {
  const out = {status:'?', steps:[], free:null, gate:null, err:null};
  try {
    const sleep = ms => new Promise(r=>setTimeout(r,ms));
    async function waitFor(fn, ms=30000){
      const t=Date.now();
      while(Date.now()-t<ms){ const v=fn(); if(v) return v; await sleep(200); }
      throw new Error('wait timeout');
    }
    function clickIn(sel, text){
      const b=[...document.querySelectorAll(sel+' button, '+sel)].find(x=>x.textContent.trim().includes(text));
      if(!b) throw new Error('button not found: '+text);
      b.click();
    }
    function setUtterance(text){
      const ta=document.getElementById('vnUtterance');
      if(!ta) throw new Error('no textarea');
      ta.value=text; ta.dispatchEvent(new Event('input',{bubbles:true}));
    }
    const tab=document.getElementById('tabVn');
    if(!tab) throw new Error('no tabVn');
    tab.click(); // 真实 UI：切到剧情模式
    await waitFor(()=>window.state && window.state.vn && typeof window.vnInit==='function', 15000);
    if(!window.state.vn.defs) await window.vnInit();
    await waitFor(()=>window.state.vn.defs && document.querySelector('#vnWrap .vn-start'), 15000);
    // 真实 UI：点「开始新的一局」按钮
    const startBtn=[...document.querySelectorAll('#vnWrap button')].find(b=>b.textContent.includes('开始新的一局'));
    if(!startBtn) throw new Error('no start button');
    startBtn.click();
    await waitFor(()=>window.state.vn.run_id && document.getElementById('vnUtterance'), 15000);
    const PHRASES = {
      boulangerie_pain:"Je voudrais une baguette, s'il vous plaît.",
      premier_cafe:"Je voudrais un café, s'il vous plaît.",
      ou_est_metro:"Excusez-moi, où est la station de métro ?",
      doctor_headache:"J'ai mal à la tête depuis hier.",
      bibliotheque:"J'aime bien le calme, merci.",
      ines_tu_shift:"On se tutoie ?",
      nuit_deadline:"Bien sûr, je peux t'aider. Je crois en toi.",
      marche_aux_puces:"Trop cher, je te donne dix euros.",
      titre_de_sejour:"Je voudrais renouveler mon titre de séjour. Voici mon passeport.",
      premier_kilometre:"D'accord, on y va. Je vais courir un kilomètre.",
      mot_sur_papier:"Silence, c'est doux et calme.",
      elle_ne_regarde_pas:"Je ne plaisante pas, je parle sérieusement."
    };
    const FALLBACK="D'accord, on y va. Je vais courir un kilomètre.";
    const capture = r => ({code:r&&r.code, message:r&&r.message, data:r&&r.data||null,
      step_no:r&&r.step_no, semantic_verdict:r&&r.semantic_verdict||null});
    for(let i=0;i<14;i++){
      const v=window.state.vn;
      const ev=(v.scene&&v.scene.event_id)||'';
      const text=PHRASES[ev]||FALLBACK;
      // 直到本幕所需的法语轮数满足（推进按钮从 disabled 变可用）
      for(let k=0;k<5;k++){
        const stepBtn=[...document.querySelectorAll('#vnWrap button')].find(b=>b.textContent.includes('推进剧情'));
        if(stepBtn && !stepBtn.disabled) break;
        const before=v.pendingTurnIds.length;
        setUtterance(text);
        clickIn('#vnWrap','记录这句');
        await waitFor(()=>window.state.vn.pendingTurnIds.length>before && !window.state.vn.busy, 30000);
      }
      const prev=v.lastResult;
      clickIn('#vnWrap','推进剧情');
      await waitFor(()=>window.state.vn.busy===false && window.state.vn.lastResult!==prev, 30000);
      const r=window.state.vn.lastResult;
      const levels=(window.state.vn.stateJson&&window.state.vn.stateJson.level)||{};
      out.steps.push({i:i+1,event:ev,...capture(r),levels});
      if(r && r.code===41006){
        out.free=capture(r);
        out.gate=String((r.data&&r.data.gate)||'');
        const reason=String((r.data&&(r.data.reason||r.data.message))||'');
        out.reason=reason;
        out.status='GATE';
        break;
      }
    }
    if(out.status!=='GATE') out.status='NOT_REACHED';
  } catch(e){ out.status='ERR'; out.err=String(e&&e.message||e); }
  return JSON.stringify(out);
})()
JSEOF
)
DRIVE_RAW="$(AB --json eval "$DRIVE_JS" 2>&1)" || abort "推进 eval 失败：${DRIVE_RAW:0:300}"
DRIVE="$(printf '%s' "$DRIVE_RAW" | parse_result)"
echo "推进结果：$DRIVE" | tee "$EVID_DIR/02_drive.json"
AB screenshot "$EVID_DIR/02_free_no_agree.png" >/dev/null 2>&1 || true
(AB network > "$EVID_DIR/network.txt" 2>/dev/null) || true

if printf '%s' "$DRIVE" | grep -q '"status":"GATE"'; then
  # ---- 阶段3：真实 UI 点池内同意句按钮 + 输入同句法语 → 推进 code=0 ----
  POOL_JS=$(cat <<'JSEOF'
(async () => {
  const out={status:'?',result:null,err:null};
  try {
    const sleep=ms=>new Promise(r=>setTimeout(r,ms));
    async function waitFor(fn,ms=30000){const t=Date.now();while(Date.now()-t<ms){const v=fn();if(v)return v;await sleep(200);}throw new Error('wait timeout');}
    const v=window.state.vn;
    const gate=String((v.lastResult&&v.lastResult.data&&v.lastResult.data.gate)||'');
    const pick = gate==='consent_L3_L4'
      ? {id:'consent_l3l4_oral_01', text:'Oui. Moi aussi.'}
      : {id:'consent_l2l3_oral_03', text:"D'accord."};
    // 真实 UI：优先点 .vn-agree 池内对应句按钮；若无 gate 字段则用文本兜底定位
    let btn=[...document.querySelectorAll('.vn-agree button')].find(b=>b.textContent.trim()===pick.text);
    if(!btn) btn=[...document.querySelectorAll('.vn-agree button')].find(b=>b.textContent.trim().includes(pick.text));
    if(!btn) throw new Error('pool button not found: '+pick.text);
    btn.click();
    const ta=document.getElementById('vnUtterance');
    ta.value=pick.text; ta.dispatchEvent(new Event('input',{bubbles:true}));
    const clickText=t=>{const b=[...document.querySelectorAll('#vnWrap button')].find(x=>x.textContent.trim().includes(t));if(!b)throw new Error('no button '+t);b.click();};
    const before=v.pendingTurnIds.length;
    clickText('记录这句');
    await waitFor(()=>window.state.vn.pendingTurnIds.length>before && !window.state.vn.busy, 30000);
    const prev=v.lastResult;
    clickText('推进剧情');
    await waitFor(()=>window.state.vn.busy===false && window.state.vn.lastResult!==prev, 30000);
    const r=window.state.vn.lastResult;
    out.result={code:r&&r.code,message:r&&r.message,data:r&&r.data||null,step_no:r&&r.step_no,
      semantic_verdict:r&&r.semantic_verdict||null,agree:pick.id,gate};
    out.status=(r&&r.code===0)?'PASS':'FAIL';
  } catch(e){ out.status='ERR'; out.err=String(e&&e.message||e); }
  return JSON.stringify(out);
})()
JSEOF
  )
  POOL_RAW="$(AB --json eval "$POOL_JS" 2>&1)" || abort "同意句 eval 失败：${POOL_RAW:0:300}"
  POOL="$(printf '%s' "$POOL_RAW" | parse_result)"
  echo "池内同意句结果：$POOL" | tee "$EVID_DIR/03_pool.json"
  AB screenshot "$EVID_DIR/03_pool_agree.png" >/dev/null 2>&1 || true
else
  POOL='{"status":"SKIP","err":"未走到 consent 闸门"}'
fi

# 判定：free=41006 + reason 枚举 + 无 41007 + pool code=0
VERDICT="$(node -e "const d=[process.argv[1],process.argv[2]];let drive,pool;try{drive=JSON.parse(d[0]);pool=JSON.parse(d[1])}catch(e){process.stdout.write('PARSE_FAIL');process.exit(0)}const codes=(drive.steps||[]).map(s=>s.code);const free=drive.free||{};const reason=String(drive.reason||free.data&&(free.data.message||free.data.reason)||'');const enumOK=/phase_gate_unmet|privacy_scope_blocked|level_insufficient|phase_gate|agree_text_id_required|agree_text_not_uttered/.test(reason);const no41007=!codes.includes(41007)&&pool.result&&pool.result.code!==41007;const ok=drive.status==='GATE'&&free.code===41006&&enumOK&&no41007&&pool.status==='PASS';process.stdout.write((ok?'PASS':'FAIL')+'|free='+free.code+'|reason='+reason+'|pool='+(pool.result&&pool.result.code)+'|gate='+drive.gate+'|no41007='+no41007+'|steps='+codes.join(','))" "$DRIVE" "$POOL")"
echo "判定：$VERDICT" | tee "$EVID_DIR/04_verdict.txt"
if printf '%s' "$VERDICT" | grep -q '^PASS'; then
  rm -f "$HOME_DIR/.yaya_otp_pending.json" "$REPO_PENDING" "$LEGACY_PENDING" && echo "  凭证已删除。证据目录：$EVID_DIR"
  exit 0
fi
echo "⚠ 未达预期：凭证保留可同码重试；证据目录：$EVID_DIR" >&2
exit 3
