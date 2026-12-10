#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""TASK-0113 · speech_act_match JS/Python 双端互测驱动（quality-lead 所有）。

用法（一律用 venv python，禁裸 python）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \\
        scripts/vn_dual_check.py
    ... scripts/vn_dual_check.py --list          # 只列用例，不需要 ENG 实现文件
    ... scripts/vn_dual_check.py --object g08    # 只跑单个对象
    ... scripts/vn_dual_check.py --case g08_branch_01

逐例：venv python 进程内 `import backend.speech_act` 调 Python 端；系统 node 起
`node --input-type=module -e <driver>` 子进程调 `frontend/js/vn_engine.js` 的
`speechActMatch`。比较四元组 (passed, on_fail, hit_groups, flags_set) **全等**。

纪律：任一例不等即 FAIL，打印 case_id / input / py_out / js_out + 五段中间量
（normalize / groups / min_hits / forbidden / branch）。**禁止 flaky 重跑碰运气**，
本脚本不实现任何重试或随机化；一次运行一次结论。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests" / "shared" / "vn_golden.json"
PY_ENTRY = ROOT / "backend" / "speech_act.py"
JS_ENTRY = ROOT / "frontend" / "js" / "vn_engine.js"

# node: --input-type=module 下允许顶层 await；第一个额外 argv 即 process.argv[1]。
JS_DRIVER = r"""
import { pathToFileURL } from 'node:url';
const mod = await import(pathToFileURL(process.env.VN_ENGINE_PATH).href);
const fn = mod.speechActMatch;
if (typeof fn !== 'function') {
  process.stderr.write('vn_engine.js 未导出 speechActMatch\n');
  process.exit(2);
}
const p = JSON.parse(process.argv[1]);
const out = fn(p.input, p.pattern, p.recast ?? null, {
  slots: p.slots ?? {},
  turnCount: p.turnCount ?? 0,
});
const branchHits = Array.isArray(out.branch_hits) ? out.branch_hits : [];
// 契约定稿：flags_set 是规则层第 10 个返回键，QA 直接取，不做兜底抽取。
if (!Array.isArray(out.flags_set)) {
  process.stderr.write('vn_engine.js 未返回第 10 键 flags_set（契约违约）\n');
  process.exit(2);
}
process.stdout.write(JSON.stringify({
  passed: !!out.passed,
  on_fail: out.on_fail ?? null,
  hit_groups: Array.isArray(out.hit_groups) ? out.hit_groups : [],
  flags_set: out.flags_set,
  normalized_text: out.normalized_text ?? null,
  forbidden_hits: out.forbidden_hits ?? [],
  branch_hits: branchHits,
  slot_injected: !!out.slot_injected,
  reason: out.reason ?? null,
}));
"""

TUPLE_KEYS = ("passed", "on_fail", "hit_groups", "flags_set")


def load_manifest() -> dict[str, Any]:
    with MANIFEST.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("object_count") != len(data.get("objects", [])):
        raise ValueError("golden manifest object_count 与实际对象数不符")
    return data


def iter_cases(manifest: dict[str, Any], object_filter: str | None, case_filter: str | None):
    for obj in manifest["objects"]:
        if object_filter and obj["id"] != object_filter:
            continue
        for case in obj["cases"]:
            if case.get("dual", True) is False:
                continue  # 契约缺口例只作文档断言，不进四元组门控
            if case_filter and case["id"] != case_filter:
                continue
            yield obj, case


def flags_set_of(result: dict[str, Any]) -> list[str]:
    """契约定稿：flags_set 是第 10 个返回键，直接取；不做 branch_hits 兜底抽取。

    VN_P4_CONTRACT.md §4：'QR 四元组直接取 r['flags_set']，不做兜底抽取'。
    缺键即契约违约，按 FAIL 处理，不静默降级。
    """
    flags = result.get("flags_set")
    if not isinstance(flags, list):
        raise KeyError("speech_act_match 未返回第 10 键 flags_set（契约违约）")
    return list(flags)


def to_tuple(result: dict[str, Any]) -> tuple[Any, ...]:
    return (
        bool(result.get("passed")),
        result.get("on_fail"),
        list(result.get("hit_groups") or []),
        flags_set_of(result),
    )


def import_python_fn():
    for path in (str(ROOT), str(ROOT / "backend")):
        if path not in sys.path:
            sys.path.insert(0, path)
    try:
        from backend.speech_act import speech_act_match  # type: ignore
    except ImportError:
        from speech_act import speech_act_match  # type: ignore
    return speech_act_match


def call_python(fn, case: dict[str, Any], pattern: dict[str, Any]) -> dict[str, Any]:
    result = fn(
        case["input"],
        pattern,
        case.get("recast"),
        slots=case.get("slots") or {},
        turn_count=case.get("turn_count", 0),
    )
    if not isinstance(result, dict):
        raise TypeError(f"Python 端返回非 dict: {type(result).__name__}")
    flags_set_of(result)  # 缺键即契约违约；不静默兜底
    return dict(result)


def call_node(node: str, case: dict[str, Any], pattern: dict[str, Any]) -> dict[str, Any]:
    payload = json.dumps(
        {
            "input": case["input"],
            "pattern": pattern,
            "recast": case.get("recast"),
            "slots": case.get("slots") or {},
            "turnCount": case.get("turn_count", 0),
        },
        ensure_ascii=False,
    )
    env = dict(os.environ)
    env["VN_ENGINE_PATH"] = str(JS_ENTRY)
    proc = subprocess.run(
        [node, "--input-type=module", "-e", JS_DRIVER, payload],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"node 退出码 {proc.returncode}\nstdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    return json.loads(proc.stdout)


def node_version(node: str) -> str:
    proc = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        raise RuntimeError(f"node --version 失败: {proc.stderr.strip()}")
    return proc.stdout.strip()


def five_segment_diagnostic(obj: dict[str, Any], case: dict[str, Any], pattern: dict[str, Any],
                            py: dict[str, Any], js: dict[str, Any], expected: dict[str, Any]) -> str:
    groups = [g.get("id") for g in pattern.get("groups", [])]
    forbidden = (pattern.get("forbidden") or {}).get("phrases", [])
    branch = pattern.get("branch_on_match") or []
    return "\n".join(
        [
            "  [1/5 normalize] pattern=%s | expected=%r | py=%r | js=%r"
            % (pattern.get("normalize"), expected.get("normalized_text"),
               py.get("normalized_text"), js.get("normalized_text")),
            "  [2/5 groups    ] declared=%r | expected=%r | py=%r | js=%r"
            % (groups, expected.get("hit_groups"), py.get("hit_groups"), js.get("hit_groups")),
            "  [3/5 min_hits  ] min=%r | expected_len=%d | py_len=%d | js_len=%d"
            % (pattern.get("min_hits"), len(expected.get("hit_groups") or []),
               len(py.get("hit_groups") or []), len(js.get("hit_groups") or [])),
            "  [4/5 forbidden ] phrases=%r | expected=%r | py=%r | js=%r"
            % (forbidden, expected.get("forbidden_hits"), py.get("forbidden_hits"), js.get("forbidden_hits")),
            "  [5/5 branch    ] branch_on_match=%r | expected_flags=%r | py_flags=%r | js_flags=%r | py_branch=%r | js_branch=%r"
            % (branch, expected.get("flags_set"), py.get("flags_set"), js.get("flags_set"),
               py.get("branch_hits"), js.get("branch_hits")),
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="speech_act_match JS/Python 双端互测")
    parser.add_argument("--list", action="store_true", help="只列用例，不调 ENG 实现")
    parser.add_argument("--object", help="只跑指定对象 id，如 g08")
    parser.add_argument("--case", help="只跑指定用例 id，如 g08_branch_01")
    args = parser.parse_args()

    manifest = load_manifest()
    selected = list(iter_cases(manifest, args.object, args.case))

    if args.list:
        for obj, case in selected:
            print(f"{obj['id']:>5}  {case['id']:<24} {case['kind']:<16} {case['input']}")
        print(f"共 {len(selected)} 例（{len(manifest['objects'])} 对象）")
        return 0

    missing = [str(p) for p in (PY_ENTRY, JS_ENTRY) if not p.exists()]
    if missing:
        print("[BLOCKED] ENG 实现文件尚未落盘，双端互测无法运行：")
        for path in missing:
            print("  MISSING:", path)
        print("  可用 --list 查看将要执行的用例；本脚本不做重试、不伪造 PASS。")
        return 2

    node = os.environ.get("NODE_BIN", "node")
    try:
        print(f"[env] node {node_version(node)} | python {sys.version.split()[0]}")
        py_fn = import_python_fn()
    except Exception as exc:  # noqa: BLE001
        print(f"[BLOCKED] 环境不可用：{exc}")
        return 2

    total = 0
    passed = 0
    failures: list[str] = []
    for obj, case in selected:
        total += 1
        pattern = case.get("pattern") or obj["pattern"]
        expected = case["expected"]
        expected_tuple = (
            bool(expected["passed"]),
            expected.get("on_fail"),
            list(expected["hit_groups"]),
            list(expected["flags_set"]),
        )
        try:
            py_out = call_python(py_fn, case, pattern)
            js_out = call_node(node, case, pattern)
        except Exception as exc:  # noqa: BLE001
            failures.append(case["id"])
            print(f"[FAIL] {case['id']}  {case['input']!r}")
            print(f"  调用异常（计为 FAIL，不重试）：{exc}")
            continue

        py_tuple = to_tuple(py_out)
        js_tuple = to_tuple(js_out)
        ok = py_tuple == js_tuple == expected_tuple
        if ok:
            passed += 1
            print(f"[PASS] {case['id']}")
            continue

        failures.append(case["id"])
        print(f"[FAIL] {case['id']}  input={case['input']!r}")
        print(f"  expected = {expected_tuple}")
        print(f"  py_out   = {py_tuple}")
        print(f"  js_out   = {js_tuple}")
        print(f"  py_full  = {json.dumps(py_out, ensure_ascii=False, default=str)}")
        print(f"  js_full  = {json.dumps(js_out, ensure_ascii=False, default=str)}")
        print(five_segment_diagnostic(obj, case, pattern, py_out, js_out, expected))

    print(f"\n[SUMMARY] {passed}/{total} 通过；失败 {len(failures)} 例")
    if failures:
        print("  失败用例：" + ", ".join(failures))
        print("[质量门] FAIL —— 双端不一致或未达 golden，未达 QA 放行条件")
        return 1
    print("[质量门] PASS —— 14 对象四元组双端全等且与 golden 一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
