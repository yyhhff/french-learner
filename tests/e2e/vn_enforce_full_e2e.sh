#!/usr/bin/env bash
# =============================================================================
# TASK-0129 · VN enforce 真机闭环（verify + VN 全流程，同一次 eval 内完成）
# -----------------------------------------------------------------------------
# 根治 TASK-0129 踩坑：verify 会话只存在 SDK client 单例内存里，
# 独立的 vn_enforce_e2e.sh 二次 agent-browser open 重建页面上下文 → 会话丢失
# （getSession=NONE）。且登录后停在 login.html，window.submitUserText 不存在。
# 本脚本把「验码登录 + 法语轮写入 + VN start/step/state + trace」全放在同一次
# eval、同一个 import 图（cloud.js 单例）里，一次成，不二次 open、不依赖 window 全局。
#
# 用法：
#   # 先 otp_resilient.sh send 发码（凭证落根 data/cache）
#   bash vn_enforce_full_e2e.sh <OTP_CODE>
#   # 验证码不落盘、不回显；凭证验后即删（失败保留供同码重试）
# =============================================================================
set -euo pipefail

BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填}"
CLOUD_JS_VER="${CLOUD_JS_VER:-v=13}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
# 默认句匹配 start seed=20261210 抽到的 premier_kilometre 幕（g_ack "on y va" + g_sport "courir/kilometre"）。
# 无撇号：避开 bash ${VAR:-default} 默认值内单引号导致的引号失衡（TASK-0129 踩过）。
# 换 seed / 换幕时用 FR_UTTERANCE 环境变量覆盖，句表见 docs/VN_S9_MANUAL_RUNBOOK.md §3。
FR_UTTERANCE="${FR_UTTERANCE:-On y va. Je vais courir un kilometre.}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
HOME_DIR="${HOME:-$USERPROFILE}"
HOME_PENDING="${HOME_DIR}/.yaya_otp_pending.json"
PENDING_FILE="${YAYA_OTP_PENDING_FILE:-$HOME_PENDING}"
REPO_PENDING="${ROOT}/../data/cache/otp_pending.json"
LEGACY_PENDING="${ROOT}/data/cache/otp_pending.json"
# 回退链：主目录 → 根 data/cache → tools/data/cache（抗单路径被环境清空）
for _pf in "$PENDING_FILE" "$REPO_PENDING" "$LEGACY_PENDING"; do
  if [[ -f "$_pf" ]]; then PENDING_FILE="$_pf"; break; fi
done
[[ -f "$PENDING_FILE" ]] || { echo "!! 无凭证，请先 send" >&2; exit 2; }

abort() { echo "!! 中止：$*" >&2; exit 1; }
OTP="${1:-}"
[[ -n "$OTP" ]] || abort "用法：vn_enforce_full_e2e.sh <OTP_CODE>"

# 读凭证：vid + isExistingUser（MSYS 路径用 cat|stdin 喂 node，绕开路径格式差异）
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
fr_lit="$(printf '%s' "$FR_UTTERANCE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"

echo "== [VN enforce 全链路真机] verify + VN 同一次 eval =="
agent-browser open "$URL" >/dev/null 2>&1 || abort "open 失败"
agent-browser wait --load domcontentloaded >/dev/null 2>&1 || true

JS=$(cat <<JSEOF
(async () => {
  const out = {verify:'?', verify_error:null, turn:'?', diag:'?', start:'?', step:'?', state:'?', trace:'?', err:null};
  try {
    // 同一个 cloud.js 单例：verify 设的会话，api.js 的 rpcCall 共用
    const mod = await import('/js/cloud.js?${CLOUD_JS_VER}');
    const c = mod.getCloud();
    const v = await c.auth.verifyOtp({
      email: ${email_lit}, verificationId: ${vid_lit}, token: ${otp_lit}, isExistingUser: ${EXIST}
    });
    if (v && v.data) out.verify = 'OK';
    else { out.verify = 'EMPTY'; out.verify_error = v && v.error ? JSON.stringify(v.error) : (v ? 'no-data/no-error' : 'null-result'); return JSON.stringify(out); }

    // 用 SDK 直接写一条法语 user turn（不依赖 login.html 不存在的 window.submitUserText）
    const stamp = new Date().toISOString();
    const ins = await c.database.from('dialogue_turns')
      .insert({scene_id:'vn-enforce-e2e', role:'user', fr:${fr_lit}, cn:'（真机法语）', created_at:stamp})
      .select('id').limit(1);
    if (ins.error) { out.err = 'insert turn: ' + ins.error.message; return JSON.stringify(out); }
    const tid = ins.data && ins.data[0] && ins.data[0].id;
    if (!tid) { out.err = 'insert turn: no id'; return JSON.stringify(out); }
    out.turn = 'OK|id=' + tid;

    // TASK-0130 诊断：同会话内直调 llmText 拿原始返回/耗时/parse 结果，定位 verdict=null 根因。
    // 不阻断主流程：任何异常只记入 out.diag。
    try {
      const sem = await import('/js/vn_semantic.js?${CLOUD_JS_VER}');
      const dtext = ${fr_lit};
      const t0 = Date.now();
      let draw = null, derr = null;
      try {
        draw = await Promise.race([
          mod.llmText({ system: sem.SYSTEM_PROMPT,
            prompt: sem.buildUserPrompt({ text: dtext, character_id: 'lea', event_id: 'premier_kilometre' }),
            temperature: 0 }),
          new Promise((_, rj) => setTimeout(() => rj(new Error('diag timeout 8s')), 8000))
        ]);
      } catch (e) { derr = (e && e.message) ? e.message : String(e); }
      const dms = Date.now() - t0;
      out.diag = JSON.stringify({ ms: dms, llm_err: derr,
        raw: draw == null ? null : String(draw).slice(0, 600),
        parsed: draw != null ? sem.parseVerdict(draw, dtext) : null });
    } catch (e) { out.diag = 'DIAG_ERR|' + ((e && e.message) ? e.message : String(e)); }

    const api = await import('/js/api.js?${CLOUD_JS_VER}');
    // start
    const st = await api.apiRequest('/api/vn/start', { method:'POST', body:{ seed: 20261210 } });
    const runId = st && st.run_id;
    if (!runId) { out.err = 'start no run_id: ' + JSON.stringify(st).slice(0,200); return JSON.stringify(out); }
    const scene = st.scene || {};
    out.start = 'OK|' + String(runId).slice(0,8) + '|event=' + (scene.event_id||'');
    // step（产品 shim 自动 LLM 判定 + 第12参 → vn_step_atomic）
    const stepBody = {
      run_id: runId, choice_id: String((scene.choices||[])[0]||''), dialogue_turn_ids:[tid],
      user_text_evidence:{ text:${fr_lit}, channel:'text', pattern_id:String(scene.required_pattern_id||scene.event_id||'') },
      idempotency_key:'enforce-full-'+Date.now(), client_version:'vn-enforce-full-e2e',
      content_version: st.content_version||'', affinity_config_version: st.affinity_config_version||'', step_no:0
    };
    const step = await api.apiRequest('/api/vn/step', { method:'POST', body:stepBody });
    out.step = JSON.stringify({ code: step&&step.code, semantic_mode: step&&step.semantic_mode,
      semantic_verdict: step&&step.semantic_verdict, semantic_delta: step&&step.semantic_delta,
      step_no: step&&step.state&&step.state.step_no, msg: step&&step.message });
    // state
    const state = await api.apiRequest('/api/vn/state', { method:'GET', query:{ run_id: runId } });
    out.state = JSON.stringify({ step_no: state&&state.step_no, trace_count: state&&state.trace_count });
    // trace 核验
    const rows = await api.selectRows('vn_trace', { eq:{ run_id: runId }, order:[['step_no',false]], limit:3 });
    if (rows && rows.error) out.trace = 'ERR|' + (rows.error.message||rows.error.code);
    else {
      const r = (rows||[])[0]||{};
      out.trace = JSON.stringify({ step_no: r.step_no,
        semantic_mode: r.response_json&&r.response_json.semantic_mode,
        semantic_verdict: r.response_json&&r.response_json.semantic_verdict,
        semantic_delta: r.response_json&&r.response_json.semantic_delta });
    }
  } catch (e) { out.err = (e&&e.message)?e.message:String(e); }
  return JSON.stringify(out);
})()
JSEOF
)

RESULT="$(agent-browser --json eval "$JS" 2>&1 | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data&&j.data.result!=null?String(j.data.result):('NO_RESULT|'+s.slice(0,300)))}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,300))}})")"
echo "全链路结果：$RESULT"

# 判定用 node 解析（step/trace 是转义 JSON 字符串，grep '"code":0' 匹配不到——TASK-0129 bug）
# TASK-0130 去放水：闭环档决定退出码；verdict 真值档（5 键 FULL/PARTIAL/NULL）显式打印，不再静默吞掉。
VERDICT="$(printf '%s' "$RESULT" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const o=JSON.parse(s);const step=typeof o.step==='string'?JSON.parse(o.step):(o.step||{});const trace=typeof o.trace==='string'?JSON.parse(o.trace):(o.trace||{});const vd=trace.semantic_verdict||step.semantic_verdict||null;const need=['intent','subject_feel','confidence','redline_flag','evidence_fr'];const vdFull=!!(vd&&typeof vd==='object'&&need.every(k=>vd[k]!==undefined));const vdState=vdFull?'FULL':(vd?'PARTIAL':'NULL');const chain=o.verify==='OK'&&step.code===0&&step.semantic_mode==='enforce'&&(trace.step_no||0)>=1;const diag=(typeof o.diag==='string'&&o.diag[0]==='{')?JSON.parse(o.diag):null;process.stdout.write((chain?'PASS':'FAIL')+'|verify='+o.verify+'|code='+step.code+'|mode='+step.semantic_mode+'|trace_step='+(trace.step_no||'-')+'|verdict='+vdState+'|intent='+((vd&&vd.intent)||'-')+'|diag_ms='+(diag?diag.ms:'-')+'|diag_err='+((diag&&diag.llm_err)||'-'))}catch(e){process.stdout.write('PARSE_FAIL|'+e.message)}})")"
echo "判定：$VERDICT"
# verdict 真值档：FULL=打满；NULL/PARTIAL=LLM 侧降级（尽力而为设计，不阻塞闭环）
VSTATE="$(printf '%s' "$VERDICT" | sed -n 's/.*verdict=\([A-Z]*\).*/\1/p')"
if printf '%s' "$VERDICT" | grep -q '^PASS'; then
  echo "  闭环：verify=OK + step code=0 + semantic_mode=enforce + trace 落库 ✓"
  if [ "$VSTATE" = "FULL" ]; then
    echo "  🎯 verdict 真值：5 键 FULL 已落库（TASK-0125 核心目标打满）"
  else
    echo "  ⚠ verdict 真值：$VSTATE（LLM 侧尽力而为降级，非链路缺陷；需 LLM 正常返回时再补验）"
  fi
  rm -f "$PENDING_FILE" && echo "  凭证已删除（一次性）。"
  exit 0
else
  echo "⚠ 未达预期：凭证保留（$PENDING_FILE），排查后可同码重试。" >&2
  exit 3
fi
