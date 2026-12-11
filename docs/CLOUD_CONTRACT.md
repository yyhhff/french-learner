# 前端 ↔ 云端调用契约（呀呀法语）

> 用途：上云 / 改云函数前**逐项核对**，避免 TASK-0140 那种「前端调用了 4 个函数、云端一个都没建」的列表式返工。
> 来源：`deploy_workbuddy/frontend/js/api.js`、`frontend/js/cloud.js` 的实际调用点（2026-12-11 核对）。
> 详情（函数体、DDL、版本）仍在 `docs/VN_SQL_RULES_MIGRATION.md`、`docs/VN_CLOUD_SQL_EXEC.md` 与 `docs/generated/`，本表只做索引。

## 账号纪律（先于任何上云动作）

- 生产唯一应用：`wbapp_EJ9n73H0NPfXIMXefG2J9F`（当前发布账号，owner=用户当前账号）。
- 任何云库 / 函数 / 数据操作前先确认目标 `applicationId` 等于上述值；非当前账号会返回 `does not belong to caller`。
- 老应用 `wbapp_Axofthq5Vhewj6RD0IncyL` 属另一账号，已退役；其上数据不迁、不建、不依赖。
- "应用发布态未同步"提示先查账号归属，优先按已验证参数重发，不换应用绕过。

## 调用契约表

| RPC | 前端调用点 | 参数 | 返回 / 前端消费 | 依赖云端对象 | 核对状态 |
|-----|------------|------|----------------|--------------|----------|
| `log_grammar_error` | `api.js:279` | `p_tag, p_scene_id, p_user_text, p_recast_text, p_source` | number / `{count,error_count}` → `errorCount` | `grammar_error_log` | TASK-0140 函数级 + 真机烟测 |
| `vn_start` | `api.js:826` | `p_seed, p_content_version, p_affinity_config_version, p_state_json` | `run_id` uuid 字符串 → shim 补成状态对象 | `vn_runs`, `vn_trace` | 真机闭环通过 |
| `vn_step_atomic` | `api.js:875` | `p_run_id, p_owner_id, p_idempotency_key, p_step_no, p_content_version, p_affinity_config_version, p_event_id, p_state_json, p_response_json, p_dialogue_turn_ids, p_choice_id`，可选第 12 参 `p_semantic_verdict` | step JSON（也可能是 JSON 字符串）→ `normalizeStepNo` 后驱动状态机 | `vn_runs`, `vn_trace` + VN 规则函数；`p_step_no` 是**下一步**号 | 真机连续推进 step 6；字符串 step_no 已由 TASK-0136 归一化 |
| `vn_reset` | `api.js:883` | `p_run_id` | `{run_id, deleted}` | `vn_runs`, `vn_trace` | 真机通过 |
| `vn_simulate_admin` | `api.js:886, 890` | `p_seed, p_ticks`（0–365） | 模拟结果 | VN 规则函数 | 管理端调用；签名变更需同步两处 |
| `upsert_pron_progress` | `api.js:909` | `p_rule_id, p_stage, p_self_assessed`(0/1) | 进度行 → `normalizeRow` | `pronunciation_progress` | TASK-0140 函数级 + 真机烟测 |
| `collect_input_words` | `api.js:915` | `p_text_id, p_words[]`（已过滤空串） | `{collected:[]}` → `normalizeRows` | `input_words`, `input_texts`, `word_cards`, `review_logs` | TASK-0140 烟测；106 篇语料已全量灌入（TASK-0143） |
| `complete_reading` | `api.js:924` | `p_text_id` | `{first_time, read_count}` | `input_texts`, `reading_logs` | TASK-0140 烟测 |
| `is_invited` | `cloud.js:114`（`database.rpc` 直调） | `p_email` | `true` / `'t'` / `'true'` | `invited_emails` | 线上登录闸门在用；白名单 3 邮箱 |

## 核对方法（上云前跑）

1. 前端：在 `frontend/js/` 全量 grep `rpcCall('` 与 `database.rpc('`，新调用点必须同步本表；发布前门禁脚本会自动比对。
2. 云端：用只读 SQL 一次列出函数签名，与表中参数逐项核对：

```sql
SELECT proname, pg_get_function_arguments(oid) AS args
FROM pg_proc
WHERE pronamespace = 'public'::regnamespace
  AND proname = ANY($1::text[])
ORDER BY proname
```

参数传 `["log_grammar_error","vn_start",...]`。缺函数 / 参数不一致 → 先补云端，再改前端，不要反过来。

## 变更记录

- 2026-12-11 建表（TASK-0144），核对来源为当前 `frontend/js` 实际代码。
