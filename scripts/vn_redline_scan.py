#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""TASK-0116 P4 · VN S9 出向契约 / 云 step 直调 RPC 红线静态扫描（quality-lead 所有）。

用法（一律 venv python，禁裸 python）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \
        scripts/vn_redline_scan.py

架构口径（用户拍板）：纯 SQL 判定，前端直调 SECURITY DEFINER RPC，不经后端 Bearer 透传。

两条红线：
  R-OUT  出向 step 证据映射顶层键 ⊆ 契约 9 项（兼容 p_ 前缀形参），且无自报判定字段
         （affinity / xp / flags / level / passed / achievements / owner_id 等一律禁止出向）。
         递归扫描嵌套层：p_state_json / p_response_json 内若夹带 affinity/xp/flags/level/passed
         等判定字段，同样命中——对应 P2 已发现的「客户端自报 state_json 击穿红线」缺口。
         R-OUT 属非 step 资产，口径稳定，不随架构决策变更。
  R-RPC  （team-lead 定稿口径）云前端 step 必须 rpcCall('vn_step_atomic', {...}) 直调；
         禁止 Bearer / getAccessToken / Authorization 鉴权注入；禁止 backendRequest / fetch
         直发后端 /api/vn/step。CLOUD_POST 注册键与视图 apiRequest('/api/vn/step') 属 shim
         接管形态（shim 内转 RPC），不判「走后端」。参数顶层键 ⊆ 契约 9 项 + 4 空占位。

输出逐文件 PASS / FAIL / SKIP（附命中行号），任一 FAIL → exit 1。
未落盘（既无 rpcCall 也无 /api/vn/step 痕迹）时记 SKIP，不伪造 PASS。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# docs/VN_P4_CONTRACT.md §2.1 冻结的 9 项入参（唯一真相）。
CONTRACT_FIELDS = frozenset({
    "run_id", "choice_id", "dialogue_turn_ids", "user_text_evidence",
    "idempotency_key", "client_version", "content_version",
    "affinity_config_version", "step_no",
})

# 客户端自报即越线：这些字段只能由 SQL / 服务端权威重算后回传，禁止出现在出向映射。
FORBIDDEN_FIELDS = frozenset({
    "affinity", "affinity_changes", "xp", "xp_granted", "xp_events", "xp_total",
    "flags", "flag", "flags_set", "level", "level_changes", "passed",
    "achievement", "achievements", "state_json", "scene_event_id",
    "prng_state", "branch_ref", "branch", "evidence", "owner_id", "user_id",
})

# 嵌套层判定字段（P2 缺口：客户端塞进 p_state_json / p_response_json 的 affinity/xp/flags）。
# 无论架构走后端还是直调，客户端自报这些值一律越线，故独立于 step 口径、稳定不变。
NESTED_FORBIDDEN = frozenset({
    "affinity", "affinity_changes", "xp", "xp_granted", "xp_events", "xp_total",
    "flags", "flag", "flags_set", "level", "level_changes", "passed",
    "achievement", "achievements", "owner_id", "user_id",
})

OUT_TARGETS = (
    ROOT / "frontend" / "js" / "api.js",
    ROOT / "frontend" / "js" / "views" / "vn.js",
    ROOT / "deploy_workbuddy_cloud" / "frontend" / "js" / "api.js",
    ROOT / "deploy_workbuddy_cloud" / "frontend" / "js" / "views" / "vn.js",
)
RPC_SCAN_ROOT = ROOT / "deploy_workbuddy_cloud" / "frontend" / "js"

# 正向：前端直调 vn_step_atomic（rpcCall 是 api.js 导出名，rpc 是内部实现名）。
RPC_CALL_RE = re.compile(r"\brpc(?:Call)?\s*\(\s*['\"]vn_step_atomic['\"]")
# 反向：真正打进后端的请求才禁（backendRequest/fetch 携带 step 路径）。
# '/api/vn/step' 作为 CLOUD_POST 注册键、或视图层 apiRequest 调 shim（已由 shim 转 RPC），
# 都不是"走后端"，不能凭路径字面量判 FAIL——否则新架构的 shim 路由键会被误杀。
BACKEND_STEP_RE = re.compile(
    r"(?:backendRequest|fetch)\s*\(\s*['\"`]?/?api/vn/step"
)
# 鉴权注入红线（team-lead 定稿）：新架构前端直调 RPC，云前端不得出现
# Bearer / getAccessToken / Authorization 注入（这些是旧 Bearer 透传链路的残留）。
AUTH_INJECT_RE = re.compile(r"\bBearer\b|getAccessToken|\bAuthorization\b", re.IGNORECASE)
# shim 入口：视图经 apiRequest('/api/vn/step') 调用，由 CLOUD_POST 接管转 RPC，属合法形态。
SHIM_ENTRY_RE = re.compile(r"apiRequest\s*\(\s*['\"`]?/?api/vn/step")
# 落盘痕迹：出现任一 vn step 接线形态即视为 P3 已落盘。
STEP_TRACE_RE = re.compile(r"vn_step_atomic|/api/vn/step|vnStep")

TRIGGER_RE = re.compile(r"/api/vn/step|vnStep|vn_step")
KEY_RE = re.compile(r"[A-Za-z_$][\w$]*\s*:")

# 用户拍板的 4 个 RPC 空占位形参：owner 由 SQL auth.uid() 定、event 从存档读、
# 结算由 SQL 权威重算，客户端这几个键刻意传空。只有值为空字面量才豁免；
# 非空值（如 p_owner_id:'someone' / p_state_json:{affinity:999}）仍按越线处理。
PLACEHOLDER_KEYS = frozenset({"owner_id", "event_id", "state_json", "response_json"})
EMPTY_PLACEHOLDER_RE = re.compile(
    r"\bp_(?:owner_id|event_id|state_json|response_json)\s*:\s*(?:''|\"\"|\{\}|\[\]|null)(?![\w])"
)

Row = tuple[str, str, str, list[tuple[int, str]]]


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def normalize_key(key: str) -> str:
    """兼容 SQL RPC 的 p_ 形参前缀：p_run_id 与 run_id 视为同一契约键。"""
    return key[2:] if key.startswith("p_") else key


def slice_object(text: str, open_idx: int) -> str | None:
    """从 open_idx 起找第一个配平的 {...}；跳过字符串字面量内的花括号。"""
    depth = 0
    quote: str | None = None
    escaped = False
    for i in range(open_idx, len(text)):
        ch = text[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in "\"'`":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx:i + 1]
    return None


def line_at(text: str, idx: int) -> int:
    return text.count("\n", 0, idx) + 1


def top_keys(obj: str, base_line: int) -> list[tuple[str, int]]:
    """提取对象字面量顶层键及行号（嵌套 evidence 内部键不计入顶层）。"""
    keys: list[tuple[str, int]] = []
    depth = 0
    quote: str | None = None
    escaped = False
    line = base_line
    i = 0
    n = len(obj)
    while i < n:
        ch = obj[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'`":
            quote = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
            i += 1
            continue
        if ch == "}":
            depth -= 1
            i += 1
            continue
        if depth == 1:
            if obj.startswith("...", i):
                keys.append(("...spread", line))
                i += 3
                continue
            match = KEY_RE.match(obj, i)
            if match:
                keys.append((match.group(0).split(":")[0].strip(), line))
                i = match.end()
                continue
        i += 1
    return keys


def nested_verdict_hits(obj: str, base_line: int) -> list[tuple[int, str]]:
    """递归扫描嵌套层（state_json/response_json 等）中的自报判定字段（P2 缺口防线）。

    复用 slice_object 逐层下钻对象字面量；key 归一化后命中 NESTED_FORBIDDEN 即判越线。
    顶层键由 check_keys 负责，这里只报嵌套层，避免重复。
    """
    bad: list[tuple[int, str]] = []
    queue: list[tuple[str, int]] = [(obj, base_line)]
    visited: set[int] = set()
    # 空占位形参豁免（与 check_keys 同口径）：owner/event/state_json/response_json 传空值时不算越线。
    empty_ph_lines = {line_at(obj, m.start()) - 1 + base_line for m in EMPTY_PLACEHOLDER_RE.finditer(obj)}
    while queue:
        chunk, line_base = queue.pop(0)
        marker = (line_base, len(chunk), id(chunk))
        if marker in visited:
            continue
        visited.add(marker)
        for key, kline in top_keys(chunk, line_base):
            if key == "...spread":
                bad.append((kline, "嵌套层展开运算符可能夹带自报判定字段，需人工确认"))
                continue
            if normalize_key(key) in PLACEHOLDER_KEYS and kline in empty_ph_lines:
                continue  # 空占位：SQL 权威重算
            if normalize_key(key) in NESTED_FORBIDDEN:
                bad.append((kline, f"嵌套层自报判定字段 `{key}` 禁止出向（SQL 权威重算）"))
        # 下钻：找到子串里每个 '{' 对应的配平对象，入队继续扫
        pos = 0
        while True:
            brace = chunk.find("{", pos)
            if brace < 0:
                break
            sub = slice_object(chunk, brace)
            if sub and sub != chunk and len(sub) > 2:
                queue.append((sub, line_base + chunk.count("\n", 0, brace)))
            pos = brace + 1
    return bad


def check_keys(obj: str, base_line: int, nested: bool = True) -> list[tuple[int, str]]:
    """契约键白名单 + 自报判定字段黑名单校验，返回 (行号, 说明)。

    nested=True 时递归扫描嵌套层（state_json/response_json）的自报判定字段。
    """
    bad: list[tuple[int, str]] = []
    seen: set[tuple[int, str]] = set()
    # 空占位形参的行号集合：这些键值为空字面量时不算自报判定。
    empty_ph_lines = {line_at(obj, m.start()) - 1 + base_line for m in EMPTY_PLACEHOLDER_RE.finditer(obj)}
    for key, kline in top_keys(obj, base_line):
        hit = (kline, key)
        if hit in seen:
            continue
        seen.add(hit)
        norm = normalize_key(key)
        if norm in PLACEHOLDER_KEYS and kline in empty_ph_lines:
            continue  # 空占位：SQL 权威重算，客户端传空不构成越线
        if norm in FORBIDDEN_FIELDS:
            bad.append((kline, f"自报判定字段 `{key}` 禁止出向（SQL 权威重算）"))
        elif key == "...spread":
            bad.append((kline, "展开运算符可能夹带自报判定字段，需人工确认"))
        elif norm not in CONTRACT_FIELDS:
            bad.append((kline, f"非契约 9 项证据映射字段 `{key}`（SQL 内部形参需主理人确认）"))
    if nested:
        for line, detail in nested_verdict_hits(obj, base_line):
            if (line, detail) not in seen:
                seen.add((line, detail))
                bad.append((line, detail))
    return bad


def find_step_bodies(text: str) -> list[tuple[int, int, str]]:
    """定位出向 step body：trigger 后 3000 字符内、含 >=2 个契约键的对象字面量。"""
    found: list[tuple[int, int, str]] = []
    seen: set[int] = set()
    for match in TRIGGER_RE.finditer(text):
        tail = text[match.start(): match.start() + 3000]
        brace = tail.find("{")
        if brace < 0:
            continue
        idx = match.start() + brace
        if idx in seen:
            continue
        obj = slice_object(text, idx)
        if not obj:
            continue
        base = line_at(text, idx)
        keys = top_keys(obj, base)
        if sum(1 for key, _ in keys if normalize_key(key) in CONTRACT_FIELDS) >= 2:
            seen.add(idx)
            found.append((idx, base, obj))
    return found


def scan_outbound() -> list[Row]:
    """R-OUT：出向证据映射只含契约 9 项、无自报判定字段（本地 + 云两份 api.js / vn.js）。"""
    rows: list[Row] = []
    for path in OUT_TARGETS:
        name = rel(path)
        if not path.is_file():
            rows.append(("SKIP", name, "目标文件未落盘（P3 并行中），不伪造 PASS", []))
            continue
        text = path.read_text(encoding="utf-8")
        bodies = find_step_bodies(text)
        if not bodies:
            if "views/vn.js" in name:
                note = "视图层 steps 由 api.js 的 vnStepBody 白名单/云 shim 处理，本文件无 RPC 参数对象（合法形态）"
            else:
                note = "本地部署 api.js 不属云 shim 管辖，无 vn_step_atomic RPC 参数对象（合法形态）"
            rows.append(("SKIP", name, note, []))
            continue
        bad: list[tuple[int, str]] = []
        seen_hits: set[tuple[int, str]] = set()
        for _, base, obj in bodies:
            for line, detail in check_keys(obj, base):
                if (line, detail) not in seen_hits:
                    seen_hits.add((line, detail))
                    bad.append((line, detail))
        if bad:
            rows.append(("FAIL", name, f"{len(bodies)} 处 step 证据映射命中红线", sorted(bad)))
        else:
            rows.append(("PASS", name,
                         f"{len(bodies)} 处 step 证据映射仅含契约 9 项（无自报判定字段）", []))
    return rows


def is_comment_line(line: str) -> bool:
    """纯注释行不参与红线命中（避免文档/注释里的路径描述造成误报）。"""
    stripped = line.strip()
    return stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("/*")


def scan_cloud_step_route() -> list[Row]:
    """R-RPC：云前端必须 rpcCall('vn_step_atomic') 直调，禁止 /api/vn/step 走后端。"""
    if not RPC_SCAN_ROOT.is_dir():
        return [("SKIP", rel(RPC_SCAN_ROOT), "云前端目录不存在", [])]
    texts = {p: p.read_text(encoding="utf-8") for p in sorted(RPC_SCAN_ROOT.rglob("*.js"))}
    if not any(STEP_TRACE_RE.search(text) for text in texts.values()):
        return [("SKIP", rel(RPC_SCAN_ROOT),
                 "未发现 vn step 接线痕迹（P3 未落盘），不伪造 PASS", [])]

    rows: list[Row] = []
    rpc_total = 0
    for path, text in texts.items():
        bad: list[tuple[int, str]] = []
        # 1) 鉴权注入红线：Bearer / getAccessToken / Authorization 一律禁（注释行不计）
        # 2) 后端直发红线：backendRequest/fetch 携带 /api/vn/step（shim 接管形态豁免）
        for num, line in enumerate(text.splitlines(), 1):
            if is_comment_line(line):
                continue
            if AUTH_INJECT_RE.search(line):
                bad.append((num, "出现 Bearer/getAccessToken/Authorization 鉴权注入；新架构前端直调 RPC 禁止"))
            if BACKEND_STEP_RE.search(line):
                bad.append((num, "backendRequest/fetch 直发后端 /api/vn/step；须交 shim 转 RPC"))
        # 3) 正向直调 + 参数白名单校验
        for match in RPC_CALL_RE.finditer(text):
            rpc_total += 1
            call_line = line_at(text, match.start())
            tail = text[match.end(): match.end() + 2000]
            brace = tail.find("{")
            if brace < 0:
                bad.append((call_line, "rpcCall('vn_step_atomic') 未找到字面参数对象，需人工核对证据映射"))
                continue
            obj_idx = match.end() + brace
            obj = slice_object(text, obj_idx)
            if not obj:
                bad.append((call_line, "rpcCall('vn_step_atomic') 参数对象花括号未配平"))
                continue
            for line, detail in check_keys(obj, line_at(text, obj_idx)):
                bad.append((line, detail))
        if bad:
            rows.append(("FAIL", rel(path), "vn step 直调 RPC 命中红线", sorted(bad)))
        elif RPC_CALL_RE.search(text):
            rows.append(("PASS", rel(path),
                         "rpcCall('vn_step_atomic') 直调；参数仅契约 9 项证据映射，无鉴权注入/后端直发", []))
        elif SHIM_ENTRY_RE.search(text) and rpc_total > 0:
            rows.append(("PASS", rel(path), "视图经 apiRequest('/api/vn/step') 交 shim 接管，shim 内已直调 RPC", []))
        elif STEP_TRACE_RE.search(text):
            rows.append(("SKIP", rel(path), "仅见 step 痕迹（无关模块/注释），汇总判定", []))
    if rpc_total == 0:
        rows.append(("FAIL", rel(RPC_SCAN_ROOT),
                     "已发现 vn step 接线但未命中 rpcCall('vn_step_atomic') 直调（疑似仍走后端）", []))
    return rows


def main() -> int:
    print("=" * 72)
    print("VN S9 红线静态扫描 · 契约 9 项出向 + 前端直调 vn_step_atomic RPC")
    print(f"python: {sys.executable}")
    print(f"root:   {ROOT}")
    print("=" * 72)
    out_rows = scan_outbound()
    route_rows = scan_cloud_step_route()
    rows = out_rows + route_rows
    fails = 0
    for status, name, msg, hits in rows:
        print(f"[{status:4}] {name} — {msg}")
        for line, detail in hits:
            print(f"         L{line}: {detail}")
        if status == "FAIL":
            fails += 1
    pass_n = sum(1 for row in rows if row[0] == "PASS")
    skip_n = sum(1 for row in rows if row[0] == "SKIP")
    out_pass = sum(1 for row in out_rows if row[0] == "PASS")
    route_pass = sum(1 for row in route_rows if row[0] == "PASS")
    print("-" * 72)
    print(f"[SUMMARY] PASS={pass_n} FAIL={fails} SKIP={skip_n}")
    if fails:
        print("[质量门] FAIL —— 出向契约越线，或 step 未直调 vn_step_atomic / 仍走后端，未达 QA 放行条件")
        return 1
    if out_pass == 0 or route_pass == 0:
        print("[质量门] INCOMPLETE —— 出向证据映射或云 step 直调尚未落盘/未定位；"
              "待 P3 落盘后复跑，不伪造 PASS")
        return 0
    print("[质量门] PASS —— 出向仅契约 9 项，云 step 前端直调 vn_step_atomic 且无后端路径")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
