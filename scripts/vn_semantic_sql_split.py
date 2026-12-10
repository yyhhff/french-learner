#!/usr/bin/env python3
"""TASK-0126：把 vn_semantic_sql_full.sql 拆成单条语句文件，供 db_exec_sql 逐条执行。

产出 docs/generated/vn_semantic_sql_steps/step_XX.sql，每条恰好一条 SQL 语句。
顺序即执行顺序：§0-§3 新函数 → §4/§5 函数 → §6 DCL。
用法：venv python scripts/vn_semantic_sql_split.py
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs/generated/vn_semantic_sql_full.sql"
OUTDIR = ROOT / "docs/generated/vn_semantic_sql_steps"

text = SRC.read_text(encoding="utf-8")
# 按分隔标记拆；每段去掉头部注释行后就是一条可执行 SQL（DCL 段除外，需再拆）
chunks = re.split(r"-- ==== 下一条语句 ====", text)
statements: list[str] = []


def split_top_level_semicolons(body: str) -> list[str]:
    """只在 $fn$ 块之外按分号拆（plpgsql 函数体内分号是语句，不能拆）。"""
    out: list[str] = []
    buf: list[str] = []
    in_fn = False
    i = 0
    while i < len(body):
        if body.startswith("$fn$", i):
            in_fn = not in_fn
            buf.append("$fn$")
            i += 4
            continue
        ch = body[i]
        if ch == ";" and not in_fn:
            out.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


for ch in chunks:
    # 去掉整行 -- 注释，保留代码（函数体内的 -- 注释也去掉，不影响 SQL 语义）
    code_lines = [ln for ln in ch.splitlines() if not ln.lstrip().startswith("--")]
    body = "\n".join(code_lines).strip()
    if not body:
        continue
    # 一段内可能有多条 DCL（按顶层分号拆，函数体 $fn$ 内不拆）
    for stmt in split_top_level_semicolons(body):
        statements.append(stmt)

OUTDIR.mkdir(parents=True, exist_ok=True)
for old in OUTDIR.glob("step_*.sql"):
    old.unlink()
for i, stmt in enumerate(statements, 1):
    p = OUTDIR / f"step_{i:02d}.sql"
    p.write_text(stmt + ";\n", encoding="utf-8")

print(f"拆出 {len(statements)} 条语句 -> {OUTDIR}")
for i, stmt in enumerate(statements, 1):
    first = stmt.splitlines()[0][:60]
    print(f"  step_{i:02d}.sql: {first}")
