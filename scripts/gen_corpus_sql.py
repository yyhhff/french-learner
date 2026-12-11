#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 deploy_workbuddy/data/input/texts.json 转成可直接上云的幂等 INSERT SQL。

字段规则逐字对齐 deploy_workbuddy/backend/seed_input.py：
- _validate_text：非法条目跳过（原因写进生成报告）；
- word_count = len(re.findall(r"[A-Za-zÀ-ÿ]+", body_fr))；
- audio_text 非非空字符串时回退 body_fr；
- sort_order 非 int（或 bool）时归零；
- dialogue 的 speaker 仅允许 A/B，monologue 一律 NULL；
- words 的 word/meaning 必须非空字符串并 strip()，pos/cefr_level/example/
  pronunciation 走 clean_str（strip 后为空即 NULL），line_seq 非法或不在
  本篇 seq 集合内则 NULL；word_card_id 留 NULL（由 collect_input_words RPC 回填）。

与 seed_input.py 的唯一有意的语义偏差：audio_url 一律写 NULL。
原因：云端无本地音频缓存目录（data/cache/content_pipeline/audio），
seed_input._audio_url() 在云端恒为 None；前端回退在线 TTS / audio_text||body_fr。

输出纯 PostgreSQL，全部 INSERT ... ON CONFLICT DO NOTHING，可重复整段执行。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CORPUS = ROOT / "deploy_workbuddy" / "data" / "input" / "texts.json"
DEFAULT_OUTPUT = ROOT / "docs" / "generated" / "cloud_corpus_seed.sql"
DEFAULT_TIMESTAMP = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")

# 与 seed_input.py 完全一致
VALID_LEVELS = {"A1", "A2", "B1", "B2"}
VALID_FORMATS = {"dialogue", "monologue"}
WORD_RE = re.compile(r"[A-Za-zÀ-ÿ]+")

TEXT_COLS = (
    "id", "title", "format", "cefr_level", "topic", "body_fr", "body_cn",
    "audio_url", "audio_text", "word_count", "sort_order", "created_at", "updated_at",
)
LINE_COLS = ("text_id", "seq", "speaker", "fr", "cn", "audio_url")
WORD_COLS = (
    "text_id", "line_seq", "word", "meaning", "pos", "cefr_level",
    "example", "pronunciation", "word_card_id",
)
BATCH_SIZE = 8  # 单条 INSERT 的行数：云端 db_exec_sql 每条仅接受单条语句且长文本手工传输易损，拆小批量便于逐条可靠执行；不影响幂等性

INSERT_RE = re.compile(
    r"INSERT INTO public\.(\w+)\s*\((?P<cols>[^)]*)\)\s*VALUES\s*"
    r"(?P<vals>.*?)\s*ON CONFLICT \((?P<conflict>[^)]*)\) DO NOTHING;",
    re.DOTALL,
)
EXPECTED_CONFLICT = {
    "input_texts": "id",
    "input_lines": "text_id, seq",
    "input_words": "text_id, word",
}


# ---------------------------------------------------------------- seed_input 规则

def _nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validation_errors(item) -> list[str]:
    """_validate_text 的等价实现，同时返回可报告的原因（顺序与 seed 一致）。"""
    if not isinstance(item, dict):
        return ["条目非 dict"]
    errors: list[str] = []
    for key in ("id", "title", "topic", "body_fr", "body_cn"):
        if not _nonempty_str(item.get(key)):
            errors.append(f"必填字段 {key} 缺失/非字符串/空白")
    if item.get("format") not in VALID_FORMATS:
        errors.append(f"format 非法：{item.get('format')!r}")
    if item.get("cefr_level") not in VALID_LEVELS:
        errors.append(f"cefr_level 非法：{item.get('cefr_level')!r}")
    lines = item.get("lines")
    if not isinstance(lines, list) or len(lines) < 1:
        errors.append("lines 非数组或为空")
    else:
        for idx, line in enumerate(lines):
            if not isinstance(line, dict):
                errors.append(f"lines[{idx}] 非 dict")
                continue
            seq = line.get("seq")
            if not isinstance(seq, int) or isinstance(seq, bool):
                errors.append(f"lines[{idx}].seq 非整数：{seq!r}")
            if not isinstance(line.get("fr"), str) or not isinstance(line.get("cn"), str):
                errors.append(f"lines[{idx}].fr/cn 非字符串")
    return errors


def _validate_text(item) -> bool:
    return not validation_errors(item)


def clean_str(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


# ---------------------------------------------------------------- SQL 渲染

def sql_lit(value) -> str:
    """PG 字符串字面量：单引号翻倍；保留原始换行；NULL/整数直出。"""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        raise TypeError("bool 不应进入 SQL 字面量（调用方需先归一化）")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    raise TypeError(f"不支持的 SQL 字面量类型：{type(value)!r}")


def render_insert(table: str, cols: tuple[str, ...], rows: list[tuple]) -> str:
    col_sql = ", ".join(cols)
    blocks: list[str] = []
    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start:start + BATCH_SIZE]
        tuples = ",\n".join(
            "  (" + ", ".join(sql_lit(v) for v in row) + ")" for row in batch
        )
        blocks.append(
            f"INSERT INTO public.{table} ({col_sql})\nVALUES\n{tuples}\n"
            f"ON CONFLICT ({EXPECTED_CONFLICT[table]}) DO NOTHING;\n"
        )
    return "\n".join(blocks)


# ---------------------------------------------------------------- 转换

def build_rows(data: dict, timestamp: str):
    texts: list[tuple] = []
    lines: list[tuple] = []
    words: list[tuple] = []
    skipped_texts: list[tuple] = []
    skipped_words: list[tuple] = []

    for index, item in enumerate(data["texts"]):
        errors = validation_errors(item)
        if errors:
            skipped_texts.append((
                index,
                item.get("id") if isinstance(item, dict) else None,
                "；".join(errors),
            ))
            continue
        assert _validate_text(item)

        text_id = item["id"]
        body_fr = item["body_fr"]
        word_count = len(WORD_RE.findall(body_fr))

        audio_text = item.get("audio_text")
        if not _nonempty_str(audio_text):
            audio_text = body_fr

        sort_order = item.get("sort_order", 0)
        if not isinstance(sort_order, int) or isinstance(sort_order, bool):
            sort_order = 0

        # 云端无本地音频缓存：text/line 的 audio_url 一律 NULL（见模块 docstring）
        texts.append((
            text_id, item["title"], item["format"], item["cefr_level"], item["topic"],
            body_fr, item["body_cn"], None, audio_text, word_count,
            sort_order, timestamp, timestamp,
        ))

        valid_seqs = {line["seq"] for line in item["lines"]}
        for line in item["lines"]:
            speaker = line.get("speaker")
            if item["format"] == "dialogue" and speaker not in ("A", "B"):
                speaker = None
            elif item["format"] == "monologue":
                speaker = None
            lines.append((text_id, line["seq"], speaker, line["fr"], line["cn"], None))

        raw_words = item.get("words")
        if not isinstance(raw_words, list):
            raw_words = []
        for word_item in raw_words:
            if not isinstance(word_item, dict):
                skipped_words.append((text_id, repr(word_item), "生词条目非 dict"))
                continue
            word, meaning = word_item.get("word"), word_item.get("meaning")
            if not (_nonempty_str(word) and _nonempty_str(meaning)):
                skipped_words.append((text_id, repr(word_item), "word/meaning 缺失或空白"))
                continue
            line_seq = word_item.get("line_seq")
            if not isinstance(line_seq, int) or isinstance(line_seq, bool):
                line_seq = None
            elif line_seq not in valid_seqs:
                line_seq = None
            words.append((
                text_id, line_seq, word.strip(), meaning.strip(),
                clean_str(word_item.get("pos")),
                clean_str(word_item.get("cefr_level")),
                clean_str(word_item.get("example")),
                clean_str(word_item.get("pronunciation")),
                None,  # word_card_id：只由 collect_input_words RPC 回填
            ))

    return texts, lines, words, skipped_texts, skipped_words


def render_sql(texts, lines, words, data, timestamp, skipped_texts, skipped_words) -> str:
    source_name = DEFAULT_CORPUS.name
    header = f"""-- 公开语料灌入脚本 · 由 scripts/gen_corpus_sql.py 自动生成，请勿手工编辑
-- 真相源：deploy_workbuddy/data/input/texts.json（{source_name}，{len(data['texts'])} 篇）
-- 字段规则：deploy_workbuddy/backend/seed_input.py（_validate_text / _upsert_one）
-- 固定时间戳：{timestamp}（created_at / updated_at，重复执行幂等）
-- 生成结果：input_texts {len(texts)} 行 / input_lines {len(lines)} 行 / input_words {len(words)} 行
-- 跳过：语料 {len(skipped_texts)} 篇、生词 {len(skipped_words)} 条
-- audio_url 全部 NULL：云端无本地音频缓存，前端回退在线 TTS / audio_text||body_fr
-- 全部 INSERT ... ON CONFLICT DO NOTHING：可重复整段执行，不覆盖 collect_input_words 已回填的 word_card_id
-- 依赖：需先执行 docs/generated/cloud_missing_tables_functions.sql（§1 建表）

SET standard_conforming_strings = on;

-- ============================================================ §1 input_texts
"""
    return (
        header
        + render_insert("input_texts", TEXT_COLS, texts)
        + "\n-- ============================================================ §2 input_lines\n"
        + render_insert("input_lines", LINE_COLS, lines)
        + "\n-- ============================================================ §3 input_words\n"
        + render_insert("input_words", WORD_COLS, words)
    )


# ---------------------------------------------------------------- 自校验

def split_value_tuples(text: str) -> list[list[str]]:
    """引号感知地解析 VALUES 区，返回每行字段的原始字面量列表。"""
    rows: list[list[str]] = []
    fields: list[str] = []
    depth = 0
    in_str = False
    field_start = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == "'":
                if i + 1 < len(text) and text[i + 1] == "'":
                    i += 2
                    continue
                in_str = False
            i += 1
            continue
        if ch == "'":
            in_str = True
        elif ch == "(":
            if depth == 0:
                fields = []
                field_start = i + 1
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                fields.append(text[field_start:i])
                rows.append(fields)
            elif depth < 0:
                raise ValueError("VALUES 括号不平衡")
        elif ch == "," and depth == 1:
            fields.append(text[field_start:i])
            field_start = i + 1
        i += 1
    if in_str or depth != 0:
        raise ValueError("VALUES 解析未完成：引号或括号不平衡")
    return rows


def decode_literal(raw: str):
    raw = raw.strip()
    if raw == "NULL":
        return None
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1].replace("''", "'")
    return int(raw)  # seq / word_count / sort_order / line_seq


def parse_sql(sql: str) -> dict[str, list[tuple]]:
    result: dict[str, list[tuple]] = {}
    for match in INSERT_RE.finditer(sql):
        table = match.group(1)
        cols = tuple(c.strip() for c in match.group("cols").split(","))
        conflict = match.group("conflict").strip()
        assert conflict == EXPECTED_CONFLICT[table], (table, conflict)
        result.setdefault(table, [])
        for raw_row in split_value_tuples(match.group("vals")):
            assert len(raw_row) == len(cols), (table, len(raw_row), len(cols))
            result[table].append(tuple(decode_literal(v) for v in raw_row))
    return result


def self_check(sql: str, data: dict, texts, lines, words) -> list[str]:
    """从生成的 SQL 文本反解析，逐行对比期望值；再抽查一篇 body_fr 与源完全一致。"""
    parsed = parse_sql(sql)
    expected = {"input_texts": texts, "input_lines": lines, "input_words": words}
    notes: list[str] = []

    source_counts = {
        "input_texts": sum(1 for x in data["texts"] if _validate_text(x)),
        "input_lines": sum(
            len(x["lines"]) for x in data["texts"] if _validate_text(x)
        ),
        "input_words": sum(
            1 for x in data["texts"] if _validate_text(x)
            for w in (x.get("words") or [])
            if isinstance(w, dict)
            and _nonempty_str(w.get("word")) and _nonempty_str(w.get("meaning"))
        ),
    }

    for table, exp in expected.items():
        got = parsed.get(table)
        assert got is not None, f"SQL 中缺少 {table} 的 INSERT"
        assert len(got) == len(exp) == source_counts[table], (
            f"{table} 行数不一致：SQL={len(got)} 期望={len(exp)} 源统计={source_counts[table]}"
        )
        assert got == exp, f"{table} 行内容与期望不一致"
        notes.append(
            f"{table}: SQL {len(got)} 行 == 生成 {len(exp)} 行 == 源统计 {source_counts[table]} 行，逐字段一致"
        )

    # 抽查：取第一篇正文含单引号且含换行的语料，验证 SQL 还原后与源逐字符相同
    sample = next(
        (x for x in data["texts"] if _validate_text(x)
         and "'" in x["body_fr"] and "\n" in x["body_fr"]),
        next(x for x in data["texts"] if _validate_text(x)),
    )
    id_col = TEXT_COLS.index("id")
    body_col = TEXT_COLS.index("body_fr")
    matched = [r for r in parsed["input_texts"] if r[id_col] == sample["id"]]
    assert len(matched) == 1, f"抽查语料 {sample['id']} 未唯一命中"
    assert matched[0][body_col] == sample["body_fr"], f"抽查 {sample['id']} body_fr 不一致"
    notes.append(
        f"抽查 {sample['id']} body_fr：SQL 转义还原后 {len(matched[0][body_col])} 字符 == 源文件"
        f" {len(sample['body_fr'])} 字符，逐字符一致（含 {sample['body_fr'].count(chr(10))} 个换行"
        f" / {sample['body_fr'].count(chr(39))} 个单引号）"
    )
    return notes


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS, help="texts.json 路径")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 SQL 路径")
    ap.add_argument("--timestamp", default=DEFAULT_TIMESTAMP,
                    help="固定 created_at/updated_at（默认脚本运行日 UTC 00:00:00Z）")
    args = ap.parse_args(argv)

    try:
        data = json.loads(args.corpus.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[失败] 语料读取/解析失败：{exc}", file=sys.stderr)
        return 1
    if not isinstance(data, dict) or not isinstance(data.get("texts"), list):
        print("[失败] 顶层结构非法，应为 {version, texts:[]}", file=sys.stderr)
        return 1

    texts, lines, words, skipped_texts, skipped_words = build_rows(data, args.timestamp)
    sql = render_sql(texts, lines, words, data, args.timestamp, skipped_texts, skipped_words)

    notes = self_check(sql, data, texts, lines, words)  # 先校验，再落盘

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(sql, encoding="utf-8", newline="\n")

    print(f"转换器：{Path(__file__).resolve()}")
    print(f"语料源：{args.corpus}（{len(data['texts'])} 篇）")
    print(f"输出：{args.output}")
    print(f"固定时间戳：{args.timestamp}")
    print("--- 生成统计 ---")
    print(f"input_texts  : {len(texts)} 行")
    print(f"input_lines  : {len(lines)} 行")
    print(f"input_words  : {len(words)} 行")
    print(f"跳过语料：{len(skipped_texts)} 篇")
    for idx, text_id, reason in skipped_texts:
        print(f"  - #{idx} id={text_id!r}: {reason}")
    print(f"跳过生词：{len(skipped_words)} 条")
    for text_id, raw, reason in skipped_words:
        print(f"  - {text_id} {raw}: {reason}")
    print(f"SQL 字符数：{len(sql)}（UTF-8 字节数 {len(sql.encode('utf-8'))}）")
    print("--- 自校验 ---")
    for note in notes:
        print(f"[PASS] {note}")
    print("[PASS] 全部校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
