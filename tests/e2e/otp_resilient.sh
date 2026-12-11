#!/usr/bin/env bash
# =============================================================================
# TASK-0126 · 抗重启 OTP 真机脚本（agent-browser CLI 编排）
# -----------------------------------------------------------------------------
# 解决的历史踩坑（本脚本存在的唯一理由）：
#   坑① agent-browser daemon 空闲重启 → sessionStorage 的 verificationId 丢失
#        → 用户验证码作废。根治：verificationId 落盘到 data/cache/otp_pending.json
#        （不入 git），验码阶段从文件读，完全不依赖 sessionStorage。
#   坑② 跨工具调用之间浏览器重启 → snapshot 的交互 ref（e5/e6）失效、页面 about:blank。
#        根治：不碰 UI 交互，全程页内 `import('/js/cloud.js')` 调 SDK 底层 API。
#   坑③ Node 裸 fetch 打分享域 → 403 HTML（分享网关拦）。
#        根治：所有网络请求都在浏览器页内 eval 里用 SDK / 页内 fetch 发起。
#   坑④ 短时间反复发码触发 hourly 频控（10min≤3 / 1h≤5）。
#        根治：send 只调用一次；命中 429 直接带 retry_after 退出，绝不重试。
#
# 设计纪律：
#   - 验证码由用户给出，作为 verify 阶段的位置参数传入；用完即弃，不回显、不落盘。
#   - verificationId 是敏感凭证，落盘文件权限 600，验码成功后立即删除。
#   - 两个子命令（send / verify）各自是「单条 Bash 调用内完成」的原子单元，
#     中间用户给码的间隔里 daemon 重启也无所谓——凭证在磁盘上。
#   - 敏感值（邮箱/分享码/验证码/token）一律不写进本文件、不打印明文。
#
# TASK-0135 根治：改用持久化 session（--session yaya-e2e --restore），登录态自动落盘
#   ~/.agent-browser/sessions/，daemon 重启后自动恢复 → 登录一次，后续剧情验证零验证码。
#   坑①~④仍在（凭证落盘/页内 SDK/不裸 fetch/不重试），本脚本继续遵守。
#   check 命令：会话体检——登录态有效直接跑（登录无关功能用），无效才提示发码。
#
# 用法：
#   export BASE_URL="https://yaya-french.app.workbuddy.host"
#   export SHARECODE="<SHARECODE>"  INVITED_EMAIL="<受邀邮箱>"
#   bash otp_resilient.sh check                # 会话体检：已登录则输出 OK + 邮箱
#   bash otp_resilient.sh send                 # 阶段1：发码 + verificationId 落盘
#   # （用户去邮箱收码，把 6 位码给主理人）
#   bash otp_resilient.sh verify <OTP_CODE>    # 阶段2：验码 + 写入回读 id + 清理凭证 + 持久化
#   bash otp_resilient.sh close                # 收尾：关闭浏览器并触发自动保存（保留登录态）
# =============================================================================
set -euo pipefail

BASE_URL="${BASE_URL:-https://yaya-french.app.workbuddy.host}"
SHARECODE="${SHARECODE:?SHARECODE 必填}"
INVITED_EMAIL="${INVITED_EMAIL:?INVITED_EMAIL 必填}"
URL="${BASE_URL}/?sharecode=${SHARECODE}"

# 落盘凭证：TASK-0130 根治——仓库内 data/cache 会被环境周期性清空（TASK-0129/0130 多次丢凭证，
# 连根 data/cache 也在发码→给码的调用间隔里被清）。改用用户主目录 ~/.yaya_otp_pending.json 作主落点，
# 环境清理不会碰项目外文件。仓库内路径保留作双写/兼容回退。允许 YAYA_OTP_PENDING_FILE 覆盖。
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
HOME_DIR="${HOME:-$USERPROFILE}"
HOME_PENDING="${HOME_DIR}/.yaya_otp_pending.json"
PENDING_FILE="${YAYA_OTP_PENDING_FILE:-$HOME_PENDING}"
# 兼容回退链：主目录 → 根 data/cache → tools/data/cache（历史遗留）
REPO_PENDING="${REPO_ROOT}/../data/cache/otp_pending.json"
LEGACY_PENDING="${REPO_ROOT}/data/cache/otp_pending.json"
CLOUD_JS_VER="v=14"   # 与前端 import 的 cloud.js 版本号一致（TASK-0136 升 v14）

# TASK-0135：持久化 session —— 登录态自动落盘 ~/.agent-browser/sessions/，
# daemon 重启后 --restore 自动恢复。所有 agent-browser 调用统一走 AB。
# 可用 YAYA_E2E_SESSION 覆盖会话名（默认 yaya-e2e）。
SESSION_NAME="${YAYA_E2E_SESSION:-yaya-e2e}"
AB() { agent-browser --session "$SESSION_NAME" --restore "$@"; }

abort() { echo "!! 中止：$*" >&2; exit 1; }

cmd_send() {
  echo "== [send] 打开页面并发码（单命令内完成，凭证落盘）=="
  AB open "$URL" >/dev/null 2>&1 || abort "open 失败（检查 daemon/网络）"
  AB wait --load networkidle >/dev/null 2>&1 || true
  # daemon 因代理端口变化重启会把 tab 打回 about:blank；校验落点必要时重开。
  local page_url
  page_url="$(AB --json eval 'location.href' 2>/dev/null | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(String(j.data&&j.data.result||''))}catch(e){process.stdout.write('')}})")"
  if [[ "$page_url" != *yaya-french.app.workbuddy.host* ]]; then
    AB open "$URL" >/dev/null 2>&1 || abort "重开失败（当前=$page_url）"
    AB wait --load networkidle >/dev/null 2>&1 || true
  fi

  # 页内直接调 SDK 发码，返回 verificationId；绝不打印明文。
  local email_lit
  email_lit="$(printf '%s' "$INVITED_EMAIL" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"
  local js raw
  js=$(cat <<JS
(async () => {
  try {
    for (let i=0;i<40 && typeof WorkBuddyCloud==='undefined';i++){await new Promise(r=>setTimeout(r,250));}
    const mod = await import('/js/cloud.js?${CLOUD_JS_VER}');
    const pending = await mod.sendEmailCode(${email_lit});
    // sendEmailCode 内部把真实 isExistingUser 写入 sessionStorage.yaya_pending_otp，
    // 必须读回并落盘：新用户走 signUp、老用户走 signIn，传反会报 User not exist / user already exists。
    let existing = true;
    try {
      const raw = sessionStorage.getItem('yaya_pending_otp');
      const saved = raw ? JSON.parse(raw) : null;
      if (saved && typeof saved.isExistingUser === 'boolean') existing = saved.isExistingUser;
    } catch (e) {}
    return 'OK|' + pending.verificationId + '|' + (existing ? 'true' : 'false');
    } catch (e) {
      var msg = (e && e.message) ? e.message : String(e);
      var meta = {};
      if (e && typeof e === 'object') {
        for (var k in e) {
          if (Object.prototype.hasOwnProperty.call(e, k)) {
            var v = e[k];
            if (v != null && (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean')) meta[k] = v;
          }
        }
      }
      return 'ERR|' + msg + '|' + JSON.stringify(meta);
    }
})()
JS
)
  raw=$(AB --json eval "$js" 2>&1) || abort "eval 失败：$raw"
  local result
  result="$(printf '%s' "$raw" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data.result)}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,200))}})")"

  case "$result" in
    OK\|*)
      local rest="${result#OK|}"
      local vid="${rest%%|*}"
      local existing="${rest##*|}"
      [[ -n "$vid" ]] || abort "verificationId 为空"
      [[ "$existing" == "true" || "$existing" == "false" ]] || existing=true
      local cred_json
      cred_json="$(printf '{"vid":%s,"isExistingUser":%s,"issuedAt":%s}' "$(printf '%s' "$vid" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")" "$existing" "$(date +%s)")"
      # 双写：主目录（稳定，抗清理）+ 仓库 cache（兼容）；任一路径存在即可 verify。
      local written=0 pf
      for pf in "$HOME_PENDING" "$REPO_PENDING"; do
        mkdir -p "$(dirname "$pf")" 2>/dev/null || continue
        printf '%s' "$cred_json" > "$pf" && chmod 600 "$pf" 2>/dev/null && written=1
      done
      [[ "$written" -eq 1 ]] || abort "凭证落盘失败（主目录+仓库路径都不可写）"
      echo "  发码成功，verificationId 已双写落盘（主目录~ + 仓库 cache，权限 600，不打印明文）。"
      echo "  下一步：让用户提供 6 位验证码，然后运行 verify <OTP_CODE>。"
      ;;
    ERR\|*)
      local msg="${result#ERR|}" meta="${result#*|}" retry_after=""
      # result 形如 ERR|<msg>|<meta-json>；msg 可能含 |，取最后一个 | 之后为 meta。
      msg="${result#ERR|}"
      meta="${result##*|}"
      if [[ "$meta" == *"retry_after"* ]]; then
        retry_after="$(printf '%s' "$meta" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);const r=j.retry_after;process.stdout.write(r!=null?String(r):'')}catch(e){}})")"
      fi
      echo "!! 发码失败：$msg" >&2
      if printf '%s' "$msg" | grep -q "频繁\|rate\|429"; then
        if [[ -n "$retry_after" ]]; then
          echo "!! 命中发码频控：需再等约 ${retry_after} 秒（retry_after，服务端返回）。本脚本绝不自动重试。" >&2
        else
          echo "!! 命中发码频控（10min≤3 / 1h≤5），服务端未回传 retry_after。等冷却后再 send；本脚本绝不自动重试。" >&2
        fi
      fi
      exit 2
      ;;
    *) abort "发码返回未知结果：$result" ;;
  esac
}

cmd_verify() {
  local otp="${1:-}"
  [[ -n "$otp" ]] || abort "用法：verify <OTP_CODE>（验证码不落盘、不回显）"
  # 回退链：主目录 → 根 data/cache → tools/data/cache（任一存在即用，抗单路径被清）
  local _pf
  for _pf in "$PENDING_FILE" "$REPO_PENDING" "$LEGACY_PENDING"; do
    if [[ -f "$_pf" ]]; then PENDING_FILE="$_pf"; break; fi
  done
  [[ -f "$PENDING_FILE" ]] || abort "找不到落盘凭证（已查主目录+仓库两路径），请先 send"
  local vid
  # Windows Git Bash 下 PENDING_FILE 是 MSYS 路径(/d/...)，原生 node 的 require() 不认；
  # 改用 shell cat 经 stdin 传给 node，绕开路径格式差异（TASK-0127 真机暴露）。
  vid="$(cat "$PENDING_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{process.stdout.write((JSON.parse(s).vid)||'')}catch(e){}})")" || abort "读取凭证失败"
  [[ -n "$vid" ]] || abort "凭证 vid 为空"

  echo "== [verify] 验码 + 写入回读 id（单命令内完成，凭证用完即删）=="
  AB open "$URL" >/dev/null 2>&1 || abort "open 失败（daemon 可能已重启，重新 open 即可）"
  AB wait --load domcontentloaded >/dev/null 2>&1 || true

  # 页内：verifyOtp 验码 → SDK 内部 setSession → 写 dialogue_turns + select 回读 id。
  # 这就是 prefer 修复的端到端验收：能拿到 id = prefer 头透传成功。
  local email_lit otp_lit existing_lit
  email_lit="$(printf '%s' "$INVITED_EMAIL" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"
  otp_lit="$(printf '%s' "$otp" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))")"
  # isExistingUser 选 signIn/signUp 路径：凭证里有则带上，缺失时默认 true（受邀邮箱多为老用户）。
  local existing_flag
  existing_flag="$(cat "$PENDING_FILE" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.isExistingUser===false?'false':'true')}catch(e){process.stdout.write('true')}})")"
  existing_lit="$existing_flag"
  local js raw
  js=$(cat <<JS
(async () => {
  const out = {verify:'?', verify_error:null, email_bound:false, insert:'?', id:null, err:null};
  try {
    const mod = await import('/js/cloud.js?${CLOUD_JS_VER}');
    const c = mod.getCloud();
    const v = await c.auth.verifyOtp({
      email: ${email_lit},
      verificationId: $(printf '%s' "$vid" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write(JSON.stringify(s)))"),
      token: ${otp_lit},
      isExistingUser: ${existing_lit}
    });
    if (v && v.data) {
      out.verify = 'OK';
      // TASK-0135：验码后必须写 email 绑定，否则 requireInvitedUser() 判 no-email
      // 跳回 login.html，持久 session 的 check 也会误报未登录（此前 UI 脚本两次烧码同因）。
      try { mod.rememberCloudEmail(v.data, ${email_lit}); out.email_bound = !!mod.sessionEmail(v.data); } catch (e) {}
    }
    else { out.verify = 'EMPTY'; out.verify_error = v && v.error ? JSON.stringify(v.error) : (v ? 'no-data/no-error' : 'null-result'); }
    // 验码成功即 setSession；下面用 SDK database 写入，走 relay 的 prefer 头。
    const stamp = new Date().toISOString();
    const ins = await c.database.from('dialogue_turns')
      .insert({scene_id:'otp-resilient-probe', role:'user', fr:'prefer-probe', cn:'（自测探针）', created_at:stamp})
      .select('id').limit(1);
    if (ins.error) { out.insert = 'ERR'; out.err = ins.error.message; }
    else { out.insert = 'OK'; out.id = (ins.data && ins.data[0]) ? ins.data[0].id : null; }
  } catch (e) {
    out.verify = (out.verify === '?') ? 'ERR' : out.verify;
    out.err = (e && e.message) ? e.message : String(e);
  }
  return JSON.stringify(out);
})()
JS
)
  raw=$(AB --json eval "$js" 2>&1) || abort "eval 失败：$raw"
  local result
  result="$(printf '%s' "$raw" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data.result)}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,200))}})")"
  echo "  验码/写入结果：$result"

  if printf '%s' "$result" | grep -q '"verify":"OK"' && printf '%s' "$result" | grep -q '"insert":"OK"' && printf '%s' "$result" | grep -q '"id":[0-9]'; then
    # 成功才删凭证（一次性）；失败保留凭证，供同一个码排查后重试，不浪费验证码。
    rm -f "$HOME_PENDING" "$REPO_PENDING" "$LEGACY_PENDING" && echo "  落盘凭证已删除（三路径）。"
    echo "  ✅ 端到端通过：验码成功 + 写入 dialogue_turns 拿到了新行 id（prefer 头透传生效）。"
  else
    # 失败保留凭证：若是码错/过期以外的原因（如会话抖动），可原样重试，不必重新发码。
    echo "  ⚠ 未达预期：凭证已保留（$PENDING_FILE），排查后可重试 verify <同一码>。" >&2
    exit 3
  fi
}

cmd_close() {
  # --restore 会话在 close 时自动保存 state 到 ~/.agent-browser/sessions/，
  # 下次 open 自动恢复登录态。只清临时 OTP 凭证，不清持久化登录态。
  AB close >/dev/null 2>&1 && echo "浏览器已关闭（登录态已持久化，下次自动恢复）。" || true
  rm -f "$HOME_PENDING" "$REPO_PENDING" "$LEGACY_PENDING" "$PENDING_FILE"
}

# TASK-0135 会话体检：登录态有效 → OK（登录无关功能可直接跑，不用验证码）；
# 无效 → NOT_LOGGED_IN（此时才需要 send + 用户给码）。不修改任何状态。
cmd_check() {
  AB open "$URL" >/dev/null 2>&1 || { echo "CHECK|ERR|open 失败"; exit 2; }
  AB wait --load domcontentloaded >/dev/null 2>&1 || true
  local js raw result
  js=$(cat <<JS
(async () => {
  const out = {ok:false, reason:'', email:''};
  try {
    for (let i=0;i<40 && typeof WorkBuddyCloud==='undefined';i++){await new Promise(r=>setTimeout(r,250));}
    const mod = await import('/js/cloud.js?${CLOUD_JS_VER}');
    const gate = await mod.requireInvitedUser();
    out.ok = !!gate.ok;
    out.reason = gate.reason || '';
    out.email = gate.email || '';
  } catch (e) { out.reason = (e && e.message) ? e.message : String(e); }
  return JSON.stringify(out);
})()
JS
)
  raw=$(AB --json eval "$js" 2>&1) || { echo "CHECK|ERR|eval 失败"; exit 2; }
  result="$(printf '%s' "$raw" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const j=JSON.parse(s);process.stdout.write(j.data.result)}catch(e){process.stdout.write('PARSE_ERR|'+s.slice(0,200))}})")"
  if printf '%s' "$result" | grep -q '"ok":true'; then
    local email
    email="$(printf '%s' "$result" | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{process.stdout.write(JSON.parse(s).email||'')}catch(e){}})")"
    echo "CHECK|OK|已登录且受邀：$email（登录无关功能可直接验证，无需验证码）"
    exit 0
  fi
  echo "CHECK|NOT_LOGGED_IN|$result（需要 send + 用户提供验证码）"
  exit 1
}

case "${1:-}" in
  check)  cmd_check ;;
  send)   cmd_send ;;
  verify) shift; cmd_verify "${1:-}" ;;
  close)  cmd_close ;;
  *) echo "用法：$0 {check|send|verify <OTP_CODE>|close}"; exit 64 ;;
esac
