#!/usr/bin/env bash
# =============================================================================
# TASK-0134/0136 · 4.5 consent 闸门 —— 单次 eval 全幕推进（规避 daemon 多次往返超时）
# 前置：yaya-e2e 持久 session 已登录、主页剧情已开局。
# 模式：一次 eval 内按幕选句表 → vnSubmitUtterance → vnStep 循环推进到 41006 / 上限。
#       每幕记录前清空 pending 残留（上次 daemon 超时遗留），不用受控 SQL、不造假。
# 用法：SHARECODE=... bash vn_consent_single_eval.sh [上限，默认 24]
# =============================================================================
set -euo pipefail
SHARECODE="${SHARECODE:?SHARECODE 必填}"
MAX="${1:-24}"
SESSION_NAME="${YAYA_E2E_SESSION:-yaya-e2e}"
AB() { agent-browser --session "$SESSION_NAME" --restore "$@"; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
EVID_DIR="${ROOT}/data/output/vn_consent_single_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$EVID_DIR"
abort(){ echo "!! 中止：$*" >&2; exit 1; }

JS=$(cat <<JSEOF
(async () => {
  const out={steps:[], gate:null, reason:null, agreePool:[], err:null};
  try{
    const sleep=ms=>new Promise(r=>setTimeout(r,ms));
    window.state.online=true;
    const v=window.state.vn;
    const vn=await import('/js/views/vn.js');
    const T={
      boulangerie_pain:"Je voudrais une baguette, s'il vous plait.",
      premier_cafe:"Je voudrais un cafe, sil vous plait.",
      ou_est_metro:"Excusez moi, ou est la station de metro ?",
      doctor_headache:"Mal a la tete depuis hier.",
      bibliotheque:"J'aime bien le calme, souvent.",
      ines_tu_shift:"On se tutoie ?",
      nuit_deadline:"Bien sur, je peux t'aider, tu es la meilleure.",
      marche_aux_puces:"Trop cher, je te donne dix euros.",
      titre_de_sejour:"Je voudrais renouveler mon titre de sejour, voici mon passeport.",
      premier_kilometre:"D'accord, on y va. Je vais courir un kilometre.",
      mot_sur_papier:"Silence, c'est doux et calme.",
      elle_ne_regarde_pas:"Je ne plaisante pas, je parle serieusement."
    };
    for(let i=0;i<${MAX};i++){
      // 每幕前清 pending 残留（daemon 超时遗留）
      v.pendingTurnIds=[]; v.currentIdemKey=null; v.lastUserText=''; v.agreedTextId=null;
      const ev=(v.scene&&(v.scene.required_pattern_id||v.scene.event_id))||'';
      const text=T[ev]||"D'accord, on y va.";
      const ta=document.getElementById('vnUtterance');
      ta.value=text; ta.dispatchEvent(new Event('input',{bubbles:true}));
      await window.vnSubmitUtterance();
      let t=Date.now(); while(v.busy&&Date.now()-t<10000) await sleep(100);
      const prev=v.lastResult;
      await window.vnStep();
      t=Date.now(); while((v.busy||v.lastResult===prev)&&Date.now()-t<12000) await sleep(100);
      const r=v.lastResult;
      const gate=r&&r.data&&r.data.gate||null;
      const reason=r&&r.data&&(r.data.reason||r.data.message)||null;
      out.steps.push({i,ev,code:r&&r.code,gate,reason,step:v.step_no});
      if(r&&r.code===41006){
        out.gate=gate; out.reason=reason;
        out.agreePool=[...document.querySelectorAll('.vn-agree button')].map(b=>b.textContent.trim());
        break;
      }
      if(r&&r.code!==0){ out.err='step '+i+' code='+r.code+' msg='+(r&&r.message||''); break; }
    }
  }catch(e){out.err=String(e&&e.message||e);}
  return JSON.stringify(out);
})()
JSEOF
)
RAW="$(AB --json eval "$JS" 2>&1)" || abort "eval IO 失败：${RAW:0:300}"
printf '%s' "$RAW" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);const r=j.data&&j.data.result;process.stdout.write(typeof r==='string'?r:JSON.stringify(j))}catch(e){process.stdout.write(s.slice(0,1500))}})" | tee "$EVID_DIR/result.json"
