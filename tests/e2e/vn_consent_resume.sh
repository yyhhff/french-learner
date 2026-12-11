#!/usr/bin/env bash
# =============================================================================
# TASK-0134/0135 · 4.5 同意双闸真机 UI —— 分步续跑脚本（已验证模式）
# -----------------------------------------------------------------------------
# 前置：yaya-e2e 持久化 session 已登录（otp_resilient.sh check = OK），主页就绪。
# 模式：每幕两个短 eval（vnSubmitUtterance 记录 → vnStep 推进），避免长 eval 超时。
#       state.online 若被启动健康检查误判为 false，则在页内恢复为 true（health 实际 ok）。
#       全程走真实页面函数与 DOM，41006/同意句 code=0 由服务端权威判定，不造假。
# 用法：SHARECODE=... bash vn_consent_resume.sh [最大幕数，默认 20]
# =============================================================================
set -euo pipefail
SHARECODE="${SHARECODE:?SHARECODE 必填}"
MAX_STEPS="${1:-20}"
SESSION_NAME="${YAYA_E2E_SESSION:-yaya-e2e}"
AB() { agent-browser --session "$SESSION_NAME" --restore "$@"; }
CLOUD_JS_VER="${CLOUD_JS_VER:-v=14}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
EVID_DIR="${ROOT}/data/output/vn_consent_resume_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$EVID_DIR"
abort(){ echo "!! 中止：$*" >&2; exit 1; }
parse_result(){ node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);const r=j.data&&j.data.result;if(r==null){process.stdout.write('NO_RESULT|'+s.slice(0,400));return;}process.stdout.write(typeof r==='string'?r:JSON.stringify(r))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,400))}})"; }
ev(){ local label="$1" js="$2"; local raw; raw="$(AB --json eval "$js" 2>&1)" || { echo "$label|EVAL_IO_ERR|${raw:0:200}"; return 9; }; printf '%s' "$raw" | parse_result; }
field(){ node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{process.stdout.write(String(JSON.parse(s)[process.argv[1]]||''))}catch(e){process.stdout.write('')}})" "$1"; }

echo "== [4.5 UI 续跑] 确认登录 + 主页剧情 UI =="
CHK=$(ev "chk" "(() => { const v=window.state&&window.state.vn; return JSON.stringify({url:location.href, online:window.state&&window.state.online, run:!!(v&&v.run_id), ev:(v&&v.scene&&v.scene.event_id)||''}); })()")
echo "  状态：$CHK"
printf '%s' "$CHK" | grep -q '"run":true' || abort "剧情未开局：$CHK"

REC_JS=$(cat <<JSEOF
(async () => {
  const out={pending:0, ev:'', text:'', err:null};
  try{
    const sleep=ms=>new Promise(r=>setTimeout(r,ms));
    window.state.online=true;
    const v=window.state.vn; out.ev=(v.scene&&v.scene.event_id)||'';
    const T={ou_est_metro:"Excusez-moi, ou est la station de metro ?",premier_cafe:"Je voudrais un cafe, s'il vous plait.",titre_de_sejour:"Je voudrais un titre de sejour, voici mon passeport.",premier_kilometre:"On y va. Je vais courir un kilometre.",bibliotheque:"J'aime bien le calme, merci.",doctor_headache:"Mal a la tete depuis hier.",ines_tu_shift:"On se tutoie ?",mot_sur_papier:"Silence, c'est doux et calme.",elle_ne_regarde_pas:"Je ne plaisante pas, je parle serieusement.",nuit_deadline:"Bien sur, je peux t'aider, je crois en toi.",marche_aux_puces:"Trop cher, je te donne dix euros.",boulangerie_pain:"Je voudrais une baguette, s'il vous plait."};
    const text=T[out.ev]||"D'accord, on y va.";
    const ta=document.getElementById('vnUtterance'); ta.value=text; ta.dispatchEvent(new Event('input',{bubbles:true}));
    await window.vnSubmitUtterance();
    const t=Date.now(); while(v.busy&&Date.now()-t<15000) await sleep(150);
    out.pending=(v.pendingTurnIds||[]).length; out.text=v.lastUserText||'';
  }catch(e){out.err=String(e&&e.message||e);}
  return JSON.stringify(out);
})()
JSEOF
)
STEP_JS=$(cat <<JSEOF
(async () => {
  const out={code:null, gate:null, reason:null, ev:'', consent:false, err:null};
  try{
    const sleep=ms=>new Promise(r=>setTimeout(r,ms));
    window.state.online=true;
    const v=window.state.vn; out.ev=(v.scene&&v.scene.event_id)||'';
    const prev=v.lastResult;
    await window.vnStep();
    const t=Date.now(); while((v.busy||v.lastResult===prev)&&Date.now()-t<15000) await sleep(150);
    const r=v.lastResult; out.code=r&&r.code;
    out.gate=r&&r.data&&r.data.gate||null;
    out.reason=r&&r.data&&(r.data.reason||r.data.message)||null;
    out.ev=(v.scene&&v.scene.event_id)||''; out.consent=!!v.consentRequired;
  }catch(e){out.err=String(e&&e.message||e);}
  return JSON.stringify(out);
})()
JSEOF
)

GATE=''
for i in $(seq 1 "$MAX_STEPS"); do
  REC=$(ev "rec-$i" "$REC_JS"); echo "  幕$i 记录: $REC" | tee -a "$EVID_DIR/loop.jsonl"
  printf '%s' "$REC" | grep -q '"err":null' || { echo "  ⚠ 记录异常，重试一次"; REC=$(ev "rec-${i}b" "$REC_JS"); echo "  幕$i 记录重试: $REC" | tee -a "$EVID_DIR/loop.jsonl"; }
  STEP=$(ev "step-$i" "$STEP_JS"); echo "  幕$i 推进: $STEP" | tee -a "$EVID_DIR/loop.jsonl"
  if printf '%s' "$STEP" | grep -q '"code":41006'; then GATE="$STEP"; break; fi
  printf '%s' "$STEP" | grep -q '"code":0' || { echo "  幕$i 非 0 且非 41006，停止：$STEP"; break; }
done
AB screenshot "$EVID_DIR/gate_reached.png" >/dev/null 2>&1 || true

if [[ -z "$GATE" ]]; then
  echo "判定：NOT_REACHED|${MAX_STEPS} 幕内未自然触发 consent 闸门（好感度未到 L2→L3）。按 runbook 保留 [~]，不造假。" | tee "$EVID_DIR/verdict.txt"
  exit 3
fi
echo "闸门：$GATE" | tee "$EVID_DIR/gate.json"
reason="$(printf '%s' "$GATE" | field reason)"
printf '闸门 reason=%s（应 ∈ phase_gate_unmet/privacy_scope/agree_text_id_required 等 41006 五枚举，且无 41007）\n' "$reason" | tee -a "$EVID_DIR/verdict.txt"

# 阶段3：真实 UI 同意区——点击池内同意句按钮 + 记录 + 推进，验 code=0
POOL_JS=$(cat <<JSEOF
(async () => {
  const out={status:'?', code:null, agree:null, gate:null, poolBtns:[], err:null};
  try{
    const sleep=ms=>new Promise(r=>setTimeout(r,ms));
    window.state.online=true;
    const v=window.state.vn;
    out.gate=String((v.lastResult&&v.lastResult.data&&v.lastResult.data.gate)||'');
    const pool=[...document.querySelectorAll('.vn-agree button')].map(b=>b.textContent.trim());
    out.poolBtns=pool;
    if(!pool.length){out.err='同意区未渲染按钮';return JSON.stringify(out);}
    // 选同意句池第一个按钮（真实 DOM 点击）
    const btn=document.querySelector('.vn-agree button');
    out.agree=btn.textContent.trim();
    btn.click();
    await sleep(200);
    // 记录这句同意法语
    await window.vnSubmitUtterance();
    let t=Date.now(); while(v.busy&&Date.now()-t<15000) await sleep(150);
    // 推进过闸
    const prev=v.lastResult;
    await window.vnStep();
    t=Date.now(); while((v.busy||v.lastResult===prev)&&Date.now()-t<15000) await sleep(150);
    out.code=v.lastResult&&v.lastResult.code;
    out.status=out.code===0?'PASS':'FAIL';
  }catch(e){out.err=String(e&&e.message||e);}
  return JSON.stringify(out);
})()
JSEOF
)
POOL=$(ev "pool" "$POOL_JS"); echo "池内同意句：$POOL" | tee "$EVID_DIR/pool.json"
AB screenshot "$EVID_DIR/pool_agree.png" >/dev/null 2>&1 || true

enumOK=0; printf '%s' "$reason" | grep -qE 'phase_gate|privacy_scope|agree_text|level_insufficient' && enumOK=1
poolOK=0; printf '%s' "$POOL" | grep -q '"status":"PASS"' && poolOK=1
VERDICT="FAIL|gate_reason=$reason|enumOK=$enumOK|pool=$POOL|poolOK=$poolOK"
if [[ "$enumOK" = "1" && "$poolOK" = "1" ]]; then VERDICT="PASS|41006 reason=$reason|同意句 code=0|gate=$GATE|pool=$POOL"; fi
echo "判定：$VERDICT" | tee -a "$EVID_DIR/verdict.txt"
printf '%s' "$VERDICT" | grep -q '^PASS' && exit 0
exit 3
