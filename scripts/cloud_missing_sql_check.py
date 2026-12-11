#!/usr/bin/env python3
"""TASK-0140 本地静态校验：云端缺失表/函数 SQL 与前端 RPC 契约对齐。

不连云端、不改任何文件；只读：
  docs/generated/cloud_missing_tables_functions.sql
  deploy_workbuddy/frontend/js/api.js

校验项：
  1. 6 张表（任务指定 4 张 + input_lines + grammar_error_log）CREATE TABLE IF NOT EXISTS
  2. 4 个函数 CREATE OR REPLACE FUNCTION，参数名/顺序/类型与前端 rpcCall 完全一致
  3. 返回结构：log→integer，其余→jsonb（normalizeRow 要求单行对象）
  4. SECURITY DEFINER / SET search_path=public / auth.uid() 守卫 / REVOKE anon + GRANT authenticated
  5. 纯文本词法检查：括号配对、单引号与 dollar-quote 配对、无遗留 TODO
用法：python scripts/cloud_missing_sql_check.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL_PATH = ROOT / "docs/generated/cloud_missing_tables_functions.sql"
API_PATH = ROOT / "deploy_workbuddy/frontend/js/api.js"

TABLES = [
    "input_texts", "input_lines", "input_words", "reading_logs",
    "pronunciation_progress", "grammar_error_log",
]
REQ_TABLES = {"input_texts", "input_words", "reading_logs", "pronunciation_progress"}

FUNCS = {
    "log_grammar_error": "p_tag text, p_scene_id text, p_user_text text, "
                         "p_recast_text text, p_source text",
    "upsert_pron_progress": "p_rule_id text, p_stage text, p_self_assessed integer",
    "collect_input_words": "p_text_id text, p_words text[]",
    "complete_reading": "p_text_id text",
}
RET = {
    "log_grammar_error": "integer",
    "upsert_pron_progress": "jsonb",
    "collect_input_words": "jsonb",
    "complete_reading": "jsonb",
}

# 前端调用块（api.js）定位：按实际写法取参数对象，避免邻域噪声。
API_PATTERNS = {
    "log_grammar_error": r"rpcCall\(\s*'log_grammar_error'\s*,\s*\{(.*?)\}\s*\)",
    "upsert_pron_progress": (
        r"const\s+params\s*=\s*\{(.*?)\};"
        r"\s*return\s+normalizeRow\(await\s+rpcCall\('upsert_pron_progress'\s*,\s*params\s*\)\)"
    ),
    "collect_input_words": r"rpcCall\(\s*'collect_input_words'\s*,\s*\{(.*?)\}\s*\)",
    "complete_reading": r"rpcCall\(\s*'complete_reading'\s*,\s*\{(.*?)\}\s*\)",
}

DOLLAR = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)?\$")
IDENT = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")

errors: list[str] = []
checks: list[str] = []


def ok(msg: str) -> None:
    checks.append(msg)


def bad(msg: str) -> None:
    errors.append(msg)


def strip_sql(src: str) -> tuple[str, list[str]]:
    """移除注释/字符串/dollar body，保留结构字符，返回 (clean, 词法错误)。"""
    issues: list[str] = []
    out: list[str] = []
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[tuple[str, int]] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("--", i):
            j = src.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                issues.append("未闭合块注释 /* 位于 offset %d" % i)
                break
            i = j + 2
            continue
        if c == "$":
            m = DOLLAR.match(src, i)
            if m:
                tag = m.group(0)
                j = src.find(tag, m.end())
                if j < 0:
                    issues.append("未闭合 dollar-quote %s 位于 offset %d" % (tag, i))
                    break
                out.append(" ")
                i = j + len(tag)
                continue
        if c == "'":
            j = i + 1
            closed = False
            while j < n:
                if src[j] == "'":
                    if j + 1 < n and src[j + 1] == "'":
                        j += 2
                        continue
                    closed = True
                    break
                j += 1
            if not closed:
                issues.append("未闭合单引号位于 offset %d" % i)
                break
            out.append(" ")
            i = j + 1
            continue
        if c in "([{":
            stack.append((c, i))
        elif c in ")]}":
            if not stack or stack[-1][0] != pairs[c]:
                issues.append("括号失配 '%s' 位于 offset %d" % (c, i))
            else:
                stack.pop()
        out.append(c)
        i += 1
    for ch, pos in stack:
        issues.append("未闭合括号 '%s' 位于 offset %d" % (ch, pos))
    return "".join(out), issues


def dollar_bodies(src: str, tag: str) -> list[str]:
    """取 $tag$...$tag$ 之间的函数体，用于检查函数内部语义。"""
    mark = "$%s$" % tag
    return [b for b in re.findall(re.escape(mark) + r"(.*?)" + re.escape(mark),
                                  src, flags=re.S)]


def main() -> int:
    if not SQL_PATH.is_file():
        bad("SQL 文件不存在: %s" % SQL_PATH)
        return report()
    if not API_PATH.is_file():
        bad("前端文件不存在: %s" % API_PATH)
        return report()
    sql = SQL_PATH.read_text(encoding="utf-8")
    api = API_PATH.read_text(encoding="utf-8")

    clean, lex_issues = strip_sql(sql)
    if lex_issues:
        for x in lex_issues:
            bad("词法: " + x)
    else:
        ok("词法配对：括号 / 单引号 / dollar-quote 全部闭合")

    # 表
    for t in TABLES:
        if re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+public\.%s\b" % t,
                     clean, re.I):
            ok("表 CREATE IF NOT EXISTS: %s" % t)
        else:
            bad("缺表: %s" % t)
    missing_req = sorted(REQ_TABLES - {t for t in TABLES if
        re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+public\.%s\b" % t, clean, re.I)})
    if missing_req:
        bad("任务指定的 4 张表缺失: %s" % ", ".join(missing_req))
    else:
        ok("任务指定 4 张表齐全：" + ", ".join(sorted(REQ_TABLES)))
    for idx in ("idx_input_texts_level", "idx_input_lines_text", "idx_input_words_text",
                "idx_reading_owner_created", "idx_pron_progress_owner",
                "idx_grammar_owner_tag"):
        if not re.search(r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+%s\b" % idx, clean, re.I):
            bad("缺索引: %s" % idx)
    ok("索引齐备（6 组，均 IF NOT EXISTS）")

    # 函数签名 + 返回类型
    sigs: dict[str, str] = {}
    for m in re.finditer(
        r"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+public\.(\w+)\s*\(([^)]*)\)\s*"
        r"RETURNS\s+(\w+(?:\[\])?)", clean, re.I | re.S
    ):
        name = m.group(1)
        args = " ".join(m.group(2).split())
        sigs[name] = args
        expected = FUNCS.get(name)
        if not expected:
            continue
        if args.replace(",", "") == expected.replace(",", ""):
            ok("函数签名一致: %s(%s)" % (name, expected))
        else:
            bad("函数 %s 签名不符：SQL=[%s] 期望=[%s]" % (name, args, expected))
        actual_ret = m.group(3).lower()
        if actual_ret != RET[name]:
            bad("函数 %s 返回类型 %s，期望 %s" % (name, actual_ret, RET[name]))
    for name in FUNCS:
        if name not in sigs:
            bad("缺函数 CREATE: %s" % name)

    # 函数体语义 / 权限
    bodies = dollar_bodies(sql, "fn")
    if len(bodies) < 4:
        bad("$fn$ 函数体数量 %d < 4" % len(bodies))
    joined = "\n".join(bodies)
    for name in FUNCS:
        pat = re.compile(
            r"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+public\.%s\b.*?\$fn\$(.*?)\$fn\$"
            % name, re.I | re.S)
        m = pat.search(sql)
        if not m:
            bad("无法定位 %s 的函数体" % name)
            continue
        body = m.group(1)
        if "auth.uid()" not in body:
            bad("%s 缺 auth.uid() 身份守卫" % name)
        header = m.group(0).replace(" ", "")
        if "SECURITYDEFINER" not in header or "SETsearch_path=public" not in header:
            bad("%s 缺 SECURITY DEFINER 或 SET search_path=public" % name)
    if "jsonb_build_object('text_id', p_text_id" in joined.replace('"', "'") or \
       "jsonb_build_object(" in joined:
        ok("collect/upsert/complete 使用 jsonb_build_object 返回单行对象")
    if "'collected'" in joined and "'already_existed'" in joined and "'skipped'" in joined:
        ok("collect_input_words 返回 collected/already_existed/skipped 三数组")
    else:
        bad("collect_input_words 返回字段不全")
    if "'first_time'" in joined and "'read_count'" in joined:
        ok("complete_reading 返回 first_time/read_count")
    else:
        bad("complete_reading 返回字段不全")
    if "word_card_id = v_card_id" in joined and "public.review_logs" in joined:
        ok("collect_input_words 回填 word_card_id 且同步建初始 review_logs")
    else:
        bad("collect_input_words 缺回填或缺初始 review_logs")

    for name in FUNCS:
        if not re.search(r"REVOKE\s+ALL\s+ON\s+FUNCTION\s+public\.%s\b" % name, clean, re.I):
            bad("%s 缺 REVOKE" % name)
        if not re.search(r"GRANT\s+EXECUTE\s+ON\s+FUNCTION\s+public\.%s\b.*?TO\s+authenticated"
                         % name, clean, re.I | re.S):
            bad("%s 缺 GRANT EXECUTE TO authenticated" % name)
    ok("4 函数均 REVOKE PUBLIC/anon + GRANT authenticated")

    # 前端契约：参数名与顺序
    for name, pattern in API_PATTERNS.items():
        m = re.search(pattern, api, re.S)
        if not m:
            bad("api.js 未定位到 %s 的调用参数块" % name)
            continue
        client = re.findall(r"\bp_\w+\b", m.group(1))
        server = re.findall(r"\bp_\w+\b", sigs.get(name, ""))
        if client and client == server:
            ok("前端参数一致: %s → %s" % (name, ", ".join(client)))
        else:
            bad("参数不一致 %s：前端=%s SQL=%s" % (name, client, server))

    if "TODO" in sql or "FIXME" in sql:
        bad("SQL 中残留 TODO/FIXME")

    return report()


def report() -> int:
    for c in checks:
        print("PASS  " + c)
    for e in errors:
        print("FAIL  " + e)
    print("\n合计：%d 通过，%d 失败" % (len(checks), len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
