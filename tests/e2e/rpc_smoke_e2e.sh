#!/usr/bin/env bash
# TASK-0140 · 云端缺失函数真机烟测
# 在已登录的持久化会话（yaya-e2e）里，通过云 SDK 真实调用 4 个新补的 RPC，
# 验证手机端不再弹 "could not found the table/function"。
# 前置：bash otp_resilient.sh check 输出 CHECK|OK（无需验证码）。
# 用法：SHARECODE=... INVITED_EMAIL=... bash rpc_smoke_e2e.sh
set -euo pipefail

BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"
CLOUD_JS_VER="v=14"
SESSION_NAME="${YAYA_E2E_SESSION:-yaya-e2e}"
AB() { agent-browser --session "$SESSION_NAME" --restore "$@"; }

AB open "$URL" >/dev/null 2>&1 || { echo "SMOKE|ERR|open 失败"; exit 2; }
AB wait --load domcontentloaded >/dev/null 2>&1 || true

js=$(cat <<JS
(async () => {
  const out = {gate:false, calls:{}};
  try {
    for (let i=0;i<40 && typeof WorkBuddyCloud==='undefined';i++){await new Promise(r=>setTimeout(r,250));}
    const mod = await import('/js/cloud.js?${CLOUD_JS_VER}');
    const gate = await mod.requireInvitedUser();
    out.gate = !!gate.ok;
    if (!out.gate) { out.fatal = 'not invited / not logged in'; return JSON.stringify(out); }
    const c = mod.getCloud();
    const rpc = c.database ? c.database.rpc.bind(c.database) : c.rpc.bind(c);
    const call = async (name, params) => {
      try {
        const { data, error } = await rpc(name, params);
        if (error) return {ok:false, err:(error.message||String(error)).slice(0,300)};
        return {ok:true, data};
      } catch (e) { return {ok:false, err:(e && e.message ? e.message : String(e)).slice(0,300)}; }
    };
    out.calls.collect_input_words = await call('collect_input_words', {p_text_id:'inp_b1_002', p_words:['docteur','fièvre']});
    out.calls.complete_reading = await call('complete_reading', {p_text_id:'inp_b1_002'});
    out.calls.log_grammar_error = await call('log_grammar_error', {p_tag:'smoke_tag', p_scene_id:'smoke', p_user_text:'je suis malade', p_recast_text:'je suis mal', p_source:'e2e_smoke'});
    out.calls.upsert_pron_progress = await call('upsert_pron_progress', {p_rule_id:'smoke_rule_e2e', p_stage:'learned', p_self_assessed:1});
  } catch (e) { out.fatal = (e && e.message) ? e.message : String(e); }
  return JSON.stringify(out);
})()
JS
)

raw=$(AB --json eval "$js" 2>&1) || { echo "SMOKE|ERR|eval 失败：$raw"; exit 2; }
result="$(printf '%s' "$raw" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data.result)}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,300))}})")"

printf '%s' "$result" | node -e "
let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{
  let o; try{o=JSON.parse(s)}catch(e){console.log('SMOKE|FAIL|解析失败 '+s.slice(0,200));process.exit(1)}
  if(!o.gate){console.log('SMOKE|FAIL|登录闸门未过 '+(o.fatal||''));process.exit(1)}
  const names=['collect_input_words','complete_reading','log_grammar_error','upsert_pron_progress'];
  let bad=[];
  for(const n of names){const r=o.calls[n]; if(!r||!r.ok) bad.push(n+':'+(r&&r.err||'no result'));}
  if(bad.length){console.log('SMOKE|FAIL|RPC 报错 '+bad.join(' | '));process.exit(1)}
  console.log('SMOKE|PASS|4 个 RPC 全部成功且无 could not found table/function');
  console.log('  collect='+JSON.stringify(o.calls.collect_input_words.data));
  console.log('  reading='+JSON.stringify(o.calls.complete_reading.data));
  console.log('  grammar='+JSON.stringify(o.calls.log_grammar_error.data));
  console.log('  pron='+JSON.stringify(o.calls.upsert_pron_progress.data));
});
"
