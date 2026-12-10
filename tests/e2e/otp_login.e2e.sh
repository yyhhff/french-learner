#!/usr/bin/env bash
# =============================================================================
# TASK-0120 · OTP 登录浏览器级 E2E 脚本骨架（agent-browser CLI 编排）
# -----------------------------------------------------------------------------
# 性质：测试脚本骨架，不含产品代码；不改测试代码；不发布；不提交 Git。
# 执行人：**主理人本人**（起浏览器会话）。验证码：**由用户提供**，脚本绝不自动猜测。
# 契约依据：docs/OTP_LOGIN_STATE_CONTRACT.md（§3 恢复矩阵 / §4 限流 / §5 回归红线 / §6 门控）。
#
# 敏感值纪律：
#   - 本文件不含任何真实 token / 验证码 / 分享码 / 邮箱 / cookie 明文。
#   - 全部走环境变量或占位符；验证码运行时用 `read -s` 静默读入内存变量，
#     不回显、不落盘、不打印；分享码用 <SHARECODE> 占位。
#   - 取证只记 URL path + 状态码 + 错误 code，头名可记、值一律 <REDACTED>。
#
# 会话纪律（agent-browser）：
#   - **单会话复用**：全程只有一次 `agent-browser open`，中途不得 close。
#   - `agent-browser close` 只在 `finally`（trap EXIT）执行一次，避免僵尸 daemon。
#   - 交互元素优先用 `snapshot -i` 返回的交互 ID（形如 @e1）；CLI 不支持 ref 时
#     用 CSS selector 兜底（下方已给两栏占位）。
#
# 使用步骤（执行人）：
#   1)  export BASE_URL="https://<HOST>"  SHARECODE="<SHARECODE>"  INVITED_EMAIL="<INVITED_EMAIL>"
#   2)  bash tests/e2e/otp_login.e2e.sh
#   3)  脚本在「点发码」后暂停；请在真邮箱收码后，于提示处粘贴验证码（输入不回显）。
#   4)  脚本自动填码登录、刷新两次、打印 Network 观察点清单；请对照 DevTools 核对。
#   注意：snapshot -i 的交互 ID 每次运行可能不同，执行到「绑定交互 ID」处请按当次输出替换。
# =============================================================================

set -euo pipefail

# -----------------------------------------------------------------------------
# 0. 配置：全部来自环境变量，缺省为脱敏占位符（禁止把真实值写进本文件）
# -----------------------------------------------------------------------------
BASE_URL="${BASE_URL:-https://<HOST>}"                 # 例：发布站点根，不含 sharecode
SHARECODE="${SHARECODE:-<SHARECODE>}"                   # 分享码占位，执行人 export 真值
INVITED_EMAIL="${INVITED_EMAIL:-<INVITED_EMAIL>}"       # 受邀邮箱占位（脱敏）
OBS_FILE="${OBS_FILE:-otp_login_network_observations.txt}"  # Network 观察点导出文件（只含 path/状态/code）

# 验证码只在运行时读入内存，绝不落盘；这里仅声明为空。
OTP_CODE=""

# 交互 ID 占位：执行人按当次 `snapshot -i` 输出替换（或用 CSS selector 兜底）。
EMAIL_REF="${EMAIL_REF:-<REF_or_selector_for_#cloudEmail>}"
SEND_REF="${SEND_REF:-<REF_or_selector_for_发码按钮>}"
CODE_REF="${CODE_REF:-<REF_or_selector_for_#cloudCode>}"
VERIFY_REF="${VERIFY_REF:-<REF_or_selector_for_登录按钮>}"

URL="${BASE_URL}/?sharecode=${SHARECODE}"

# -----------------------------------------------------------------------------
# 1. 前置检查：占位未替换则明确告警（占位含 '<' 字符）
# -----------------------------------------------------------------------------
WARN=0
for v in BASE_URL SHARECODE INVITED_EMAIL; do
  if [[ "${!v}" == *"<"* ]]; then
    echo "!! 警告：${v} 仍为占位符，请用 export 提供真值后重跑。" >&2
    WARN=1
  fi
done
if [[ "$WARN" -eq 1 ]]; then
  echo "!! 占位未替换，脚本继续仅用于演示骨架；真实验收前请替换。" >&2
fi
echo "== [0/7] 配置 =="
echo "  BASE_URL      = ${BASE_URL}"
echo "  SHARECODE     = ${SHARECODE}   (脱敏占位，真值由环境变量提供)"
echo "  INVITED_EMAIL = ${INVITED_EMAIL}   (脱敏占位)"
echo "  交互 ID 需在下面 snapshot -i 后按当次输出替换。"

# -----------------------------------------------------------------------------
# 2. 单会话 + finally：trap 保证任何退出路径（成功/失败/Ctrl-C）都关闭浏览器
# -----------------------------------------------------------------------------
BROWSER_OPENED=0
cleanup() {
  if [[ "$BROWSER_OPENED" -eq 1 ]]; then
    echo "== [finally] agent-browser close =="
    agent-browser close || true
    BROWSER_OPENED=0
  fi
}
trap cleanup EXIT INT TERM

abort() {
  echo "!! 中止：$*" >&2
  exit 1
}

# -----------------------------------------------------------------------------
# 3. open 站点（全程唯一一次 open；后续刷新用同一会话内再次 open/navigate）
# -----------------------------------------------------------------------------
echo "== [1/7] open 站点（唯一一次建会话）=="
agent-browser open "$URL" || abort "open 失败，检查 Node/daemon/网络（见 SKILL troubleshooting）"
BROWSER_OPENED=1
agent-browser wait --load load || true   # SPA 若卡住则降级/跳过，不阻塞

# -----------------------------------------------------------------------------
# 4. snapshot -i 取交互 ID（执行人按输出填入 EMAIL_REF/SEND_REF/CODE_REF/VERIFY_REF）
# -----------------------------------------------------------------------------
echo "== [2/7] snapshot -i：读取交互 ID（形如 @e1 / @e2）=="
agent-browser snapshot -i

echo
echo "---- 请按上面输出替换脚本顶部的四个 REF 变量，然后继续。 ----"
echo "  邮箱输入框 -> #cloudEmail    (EMAIL_REF)"
echo "  发码按钮   -> 获取验证码     (SEND_REF)"
echo "  验证码框   -> #cloudCode     (CODE_REF)"
echo "  登录按钮   -> 登录，继续学   (VERIFY_REF)"
echo "  本脚本骨架已用占位；执行人可用环境变量覆盖，或直接编辑占位。"
echo

# -----------------------------------------------------------------------------
# 5. 填邮箱 -> 点发码 -> 暂停等待用户提供验证码
# -----------------------------------------------------------------------------
echo "== [3/7] 填邮箱 + 点发码 =="
agent-browser type "$EMAIL_REF" "$INVITED_EMAIL" || abort "填邮箱失败（REF 是否正确？）"
agent-browser click "$SEND_REF"  || abort "点发码失败（REF 是否正确？）"
agent-browser wait --load load || true

# 发码后立即复查交互态：验证「发码失败/限流不再让填码态锁死」（本轮核心回归点）
echo "-- 发码后交互态快照（核对：验证码框/登录按钮是否可用；429 时是否出现倒计时文案）--"
agent-browser snapshot -i

echo
echo "== [4/7] 暂停：等待用户提供验证码 =="
echo "   请在真邮箱收码后粘贴验证码。输入不回显、不落盘、不打印。"
read -r -s -p "   验证码> " OTP_CODE
echo
[[ -n "$OTP_CODE" ]] || abort "验证码为空，终止（不会猜测验证码）"

# -----------------------------------------------------------------------------
# 6. 填码登录 -> 观察跳转
# -----------------------------------------------------------------------------
echo "== [5/7] 填码 + 登录 =="
agent-browser type "$CODE_REF" "$OTP_CODE" || abort "填验证码失败"
# 用完即从内存清除，减少残留（不落盘）
unset OTP_CODE
agent-browser click "$VERIFY_REF" || abort "点登录失败"
agent-browser wait --load load || true

echo "-- 登录后快照（核对：是否进入主界面 / authMsg 是否仍为三段文案之一）--"
agent-browser snapshot -i

# -----------------------------------------------------------------------------
# 7. 刷新两次（同一会话内重新 open 当前登录态 URL = 刷新，验证会话恢复 §3-B）
# -----------------------------------------------------------------------------
echo "== [6/7] 刷新两次（验证验码态/登录态跨刷新稳定，R-05）=="
echo "-- 刷新 #1 --"
agent-browser open "$URL" || abort "刷新 #1 失败"
agent-browser wait --load load || true
agent-browser snapshot -i

echo "-- 刷新 #2 --"
agent-browser open "$URL" || abort "刷新 #2 失败"
agent-browser wait --load load || true
agent-browser snapshot -i

# -----------------------------------------------------------------------------
# 8. 导出 Network 观察点说明（只列 path + 期望状态码 + 错误 code，不含任何值）
#    请对照 DevTools Network（勾选 Preserve log）逐条核对；本清单不构成自动抓包。
# -----------------------------------------------------------------------------
echo "== [7/7] 导出 Network 观察点说明 -> ${OBS_FILE} =="
cat >"$OBS_FILE" <<'OBS_EOF'
# OTP 登录 Network 观察点（TASK-0120 · 脱敏：只记 path + 状态码 + 错误 code）
# 核对方式：DevTools Network 勾选 Preserve log；逐条对照下面「期望」与「红线」。

| 观察点 | RPC/端点 path（不含 query） | 期望 | 红线/失败含义 |
|---|---|---|---|
| 发码 | .cloud/auth/v1/verification | 200（或 429+rate_limited 时带 retry_after/window） | auth 路径不得带 Authorization（R-04）；头名可记，值 <REDACTED> |
| 验码 | .cloud/auth/v1/verification/verify | 200 | 同上；失败应为文案①而非 invalid_grant |
| 换票 | .cloud/auth/v1/signin | 200 | 同上 |
| 名单判定 | .cloud/database/rest/rpc/is_invited | 200 (true) | 401 invalid_grant = R-01 复发；42501/权限错 = 自定义 token 未生效 |
| 剧情推进 | .cloud/database/rest/rpc/vn_step_atomic | 200（仅推进剧情阶段出现） | 不应出现后端 /api/vn/step |
| 入站头 | 任一非 auth 请求 | 云端 Authorization 来自 x-yaya-cloud-token | 不得透传网关注入的 Authorization（R-01） |
| 会话续期 | 验码成功路径 | 无二次 getSession() 触发的 sessions.ensure | 触发则 invalid_grant 复发（R-05） |
| 发码限流体 | 429 响应（发码） | body 含 error=rate_limited + retry_after(int,>=1) + window(cooldown\|short\|long) | 缺字段则前端倒计时失效（R-08）；window 不含 verify |
| 验码锁定体 | 429 响应（验码锁定） | body 为 {error,message}，本轮**不带** retry_after/window | 若带字段属越界改动（任务书：验码锁定行为不变） |

# 连续两次刷新后：登录态保持、无 no-email 横跳、无三段文案串位、无 401 invalid_grant。
# 证据纪律：只保留 path + 状态码 + error code；不要贴完整 token / cookie / 验证码 / 分享码。
OBS_EOF
echo "  已写入 ${OBS_FILE}（请人工核对其中的期望项）。"

# -----------------------------------------------------------------------------
# 9. 结束提示；实际 close 由 trap cleanup 在退出时执行（finally）
# -----------------------------------------------------------------------------
echo
echo "== 脚本主体结束；浏览器将在 finally 中关闭 =="
echo "== 门控提示：本脚本产出仅为『真机证据材料』；是否 E2E-PASS 由主理人按契约 §6 判定。 =="
# cleanup 由 trap EXIT 自动调用
