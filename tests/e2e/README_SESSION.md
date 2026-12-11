# E2E 浏览器会话复用约定（TASK-0135）

## 为什么需要持久化会话

历史上所有 E2E 脚本用 agent-browser **默认 session**（`restoreStatus: not_configured`），登录态只在 SDK 内存单例 + 页面 storage。daemon 空闲重启或长 eval 超时重建后全部清空，导致每次验证都要重新烧验证码（10min≤3/hour≤5 频控），4.5 补验多次因此失败。

## 根治机制

统一使用固定会话 `yaya-e2e` + `--restore`：

```bash
SESSION_NAME="${YAYA_E2E_SESSION:-yaya-e2e}"
AB() { agent-browser --session "$SESSION_NAME" --restore "$@"; }
```

- 登录态（cookies + localStorage + sessionStorage）自动落盘到 `~/.agent-browser/sessions/yaya-e2e-*.json`；
- daemon 重启后 `--restore` 自动恢复，`session info` 显示 `restoreStatus: loaded`；
- `agent-browser --session yaya-e2e --restore close` 触发自动保存（`save: saved`）。

最小实验已验证（2026-12-11）：写入 localStorage 标记 → close 自动保存 → 重新 open 后标记完整恢复。

## 两类验证的分工（用户 2026-12-11 拍板）

- **与登录无关的功能**（剧情推进、同意闸门、verdict 等）：先确保持久会话已登录，直接跑，不再要验证码。
- **与登录有关的功能**（发码/验码/频控/邀请闸门本身）：正常走 `otp_resilient.sh send` + 用户给码 + `verify`。

登录一次后，后续所有剧情验证零验证码。

## 常用命令

```bash
export SHARECODE=... INVITED_EMAIL=...

# 会话体检：已登录直接跑，未登录才发码
bash otp_resilient.sh check        # CHECK|OK 或 CHECK|NOT_LOGGED_IN

# 仅登录相关验证时才走这两步
bash otp_resilient.sh send         # 发码 + verificationId 落盘
bash otp_resilient.sh verify <码>  # 验码 + 持久化 + 清凭证
bash otp_resilient.sh close        # 关闭并触发自动保存（保留登录态）

# 剧情/闸门验证（复用持久登录态）
bash vn_enforce_full_e2e.sh        # verdict FULL 闭环
bash vn_consent_resume.sh          # 4.5 同意双闸（短 eval 拆分，抗超时）
```

## 安全

- state 文件含**明文 session token**：只存用户主目录 `~/.agent-browser/sessions/`，不入 git；可设 `AGENT_BROWSER_ENCRYPTION_KEY`（openssl rand -hex 32）加密静态存储。
- 不再需要时 `agent-browser --session yaya-e2e --restore state clear`（或删除 sessions 目录下该文件）。
- OTP 验证码/邮箱/分享码/token 一律不写进脚本、不回显、不落盘日志。

## 历史踩坑（仍需遵守）

- 坑① daemon 空闲重启丢 sessionStorage 的 verificationId → 凭证落盘 `~/.yaya_otp_pending.json`（600 权限）。
- 坑② 跨调用 snapshot ref 失效、页面 about:blank → 不碰 UI ref，页内 `import('/js/cloud.js')` 调 SDK 底层。
- 坑③ Node 裸 fetch 打分享域 403 → 全部页内 eval 发起。
- 坑④ 短时间反复发码触发频控 → send 只调一次，429 即退不重试。
- 坑⑤（TASK-0135 新增）长 eval 塞 14 幕推进 → os error 10060 超时 → 拆成短 eval（vn_consent_resume.sh）+ 持久 session。
