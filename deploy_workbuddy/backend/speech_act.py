"""TASK-0113 P4 · Étrangère 言语行为规则判定层（ADR-001 权威实现）。

判定权 100% 在本模块：归一化 → group any_of → min_hits → forbidden 一票否决
→ branch_on_match 旁路。recast / error_tag / is_correction 只作证据，
不参与通过或否决；consent_request 只是审计标签，不新增判定函数。

与 frontend/js/vn_engine.js 的 speechActMatch 为字节级双胞胎，QA 以四元组
(passed, on_fail, hit_groups, flags_set) 互测；flags_set 为第 10 个返回键，
由规则层按 branch_on_match 配置顺序直接产出，QA 不做兜底抽取。

零依赖（仅标准库）、零副作用、纯函数。backend 无 __init__.py，
按文件路径 importlib 加载本模块亦可（不 import 任何其他后端模块）。

归一化口径 nfkc_lower_ascii_fold_strip_punct（P4 定稿）：
  NFKC → 小写 → NFD 去 combining marks（é/è/ç 折叠） → 去标点 → 空白折叠。
  撇号特例（冻结 phrases 既有写法，两端口径一致）：
    c' → 空格（"c'est sérieux" → "c est serieux"）
    其余撇号 → 直接黏合（"j'ai"→"jai"、"d'accord"→"daccord"、"qu'en"→"quen"）
  其余 Unicode P/S 类标点 → 单个空格。

短语匹配在 strict 之外另用 folded（去空格）形态做等价比较：冻结短语混用
黏合/空格撇号写法，玩家用不用撇号都应命中同一条，堵住 forbidden 一票否决
被撇号绕过的 fail-closed 红线；normalize_text 输出仍为 strict 口径不变。
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

# ---------------------------------------------------------------- 常量
NORMALIZE_NAME = "nfkc_lower_ascii_fold_strip_punct"
ON_FAIL_VALUES = ("remediation", "defer_flag_no_penalty")
DEFAULT_ON_FAIL = "remediation"

REASON_OK = "ok"
REASON_SLOT_MISSING = "slot_missing"
REASON_FORBIDDEN = "forbidden"
REASON_MISSES = "misses"
REASON_MIN_HITS = "min_hits"

# 直撇号、印刷左右单引号、修饰撇号、抑扬符撇号：统一视为法语省音撇号。
_APOSTROPHES = frozenset({"'", "\u2019", "\u2018", "\u02bc", "\u02b9"})
_PLACEHOLDER_RE = re.compile(r"\{\{([^{}]+)\}\}")


# ---------------------------------------------------------------- 归一化
def normalize_text(text: Any) -> str:
    """NFKC → lower → NFD 去组合符 → 去标点（c' 特例）→ 空白折叠。纯函数。"""
    if not isinstance(text, str) or not text:
        return ""
    s = unicodedata.normalize("NFKC", text).lower()
    s = unicodedata.normalize("NFD", s)
    chars = [ch for ch in s if not unicodedata.category(ch).startswith("M")]
    out: list[str] = []
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch in _APOSTROPHES:
            # 未被 c' 分支消费的孤立撇号 → 黏合（删除）
            i += 1
            continue
        if ch == "c" and i + 1 < len(chars) and chars[i + 1] in _APOSTROPHES:
            # c'est → c est（冻结 phrases 用空格写法）：保留 c，撇号改空格
            out.append("c ")
            i += 2
            continue
        out.append(" " if unicodedata.category(ch)[0] in ("P", "S") else ch)
        i += 1
    return " ".join("".join(out).split())


# ---------------------------------------------------------------- 槽位
def _collect_placeholders(pattern: Any) -> set[str]:
    """递归收集 pattern 中全部 {{key}}；只扫字符串值，不扫键名。"""
    keys: set[str] = set()

    def scan(value: Any) -> None:
        if isinstance(value, str):
            keys.update(m.group(1).strip() for m in _PLACEHOLDER_RE.finditer(value))
        elif isinstance(value, list):
            for item in value:
                scan(item)
        elif isinstance(value, dict):
            for item in value.values():
                scan(item)

    scan(pattern)
    return keys


def _inject(value: Any, slots: dict[str, Any]) -> Any:
    """把 {{key}} 换成槽位值；缺失键换空串（调用方已先 fail-closed）。"""
    if not isinstance(value, str):
        return value

    def repl(match: "re.Match[str]") -> str:
        slot = slots.get(match.group(1).strip())
        return slot if isinstance(slot, str) else ""

    return _PLACEHOLDER_RE.sub(repl, value)


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        return [value]
    return []


# ---------------------------------------------------------------- 命中原语
def _fold(text: str) -> str:
    """去空格等价：删除全部空格，使黏合写法与空格写法互认。"""
    return text.replace(" ", "")


def _phrases_hit(norm_text: str, phrases: Any, slots: dict[str, Any]) -> list[Any]:
    """归一化短语子串命中；strict 与 folded 双形态任一命中即算。

    folded 只作用于短语匹配层，normalize_text 输出仍为 strict 口径。
    冻结短语混用撇号写法（jai/daccord/sil/quen 黏合 vs je n en veux pas/
    c est serieux 空格）：玩家写不写撇号都应命中同一条短语，否则 forbidden
    一票否决可被撇号绕过（fail-closed 红线）。返回命中的原始 phrase 作证据。
    """
    hits: list[Any] = []
    folded_text = _fold(norm_text)
    for phrase in _as_list(phrases):
        resolved = _inject(phrase, slots)
        if not isinstance(resolved, str) or not resolved:
            continue
        needle = normalize_text(resolved)
        if not needle:
            continue
        folded_needle = _fold(needle)
        if needle in norm_text or (folded_needle and folded_needle in folded_text):
            hits.append(phrase)
    return hits


def _regex_hit(norm_text: str, regexes: Any, slots: dict[str, Any]) -> list[Any]:
    """正则命中（作用于归一化文本）；非法正则 fail-closed：永不命中。"""
    hits: list[Any] = []
    for regex in _as_list(regexes):
        resolved = _inject(regex, slots)
        if not isinstance(resolved, str) or not resolved:
            continue
        try:
            if re.search(resolved, norm_text):
                hits.append(regex)
        except re.error:
            continue
    return hits


# ---------------------------------------------------------------- 主判定
def speech_act_match(
    user_text: str,
    pattern: dict[str, Any],
    recast: dict[str, Any] | None = None,
    *,
    slots: dict[str, Any] | None = None,
    turn_count: int = 0,
) -> dict[str, Any]:
    """对单条玩家话语判定言语行为是否达成（服务端权威；前端只做渲染预测）。

    参数
      user_text  : ASR/键盘产出的法语原句（未归一化）。
      pattern    : GDD R1.5① / R1.6 / R1.6b 的 required_utterance 对象。
      recast     : AI 重述证据（ai_text/recast_of/explanation/is_correction/error_tag），
                   仅留作上层证据链，绝不参与通过/否决。
      slots      : 事件实例注入的槽位值，如 {"due_word": "calme", "item": "baguette"}。
      turn_count : dialogue_turns 计数证据；轮数门槛在 patterns 之外由服务端单独校验。

    返回 10 键：passed / on_fail / hit_groups / misses / forbidden_hits /
                branch_hits / flags_set / normalized_text / slot_injected / reason。
    """
    # recast / turn_count 故意不参与判定（ADR-001 / ADR-005 口径）。
    del recast, turn_count

    pat = pattern if isinstance(pattern, dict) else {}
    slot_map = slots if isinstance(slots, dict) else {}
    declared_on_fail = pat.get("on_fail")
    on_fail = declared_on_fail if declared_on_fail in ON_FAIL_VALUES else DEFAULT_ON_FAIL

    groups = [g for g in _as_list(pat.get("groups")) if isinstance(g, dict)]
    result: dict[str, Any] = {
        "passed": False,
        "on_fail": on_fail,
        "hit_groups": [],
        "misses": [],
        "forbidden_hits": [],
        "branch_hits": [],
        # 第 10 键：branch_on_match 命中 flag，按配置顺序直接产出（QA 四元组直接取）
        "flags_set": [],
        "normalized_text": "",
        "slot_injected": True,
        "reason": REASON_MISSES,
    }

    norm = normalize_text(user_text)
    result["normalized_text"] = norm

    # ① 槽位未注入 → fail-closed（最高优先级，先于禁止/分支判定）
    missing_keys = [
        key
        for key in sorted(_collect_placeholders(pat))
        if not isinstance(slot_map.get(key), str) or not slot_map[key].strip()
    ]
    if missing_keys or "{{" in norm or "}}" in norm:
        result["slot_injected"] = False
        result["reason"] = REASON_SLOT_MISSING
        result["misses"] = [g.get("id") for g in groups]
        return result

    # ② group any_of：phrases（归一化后）或 regex 任一命中即该组通过
    hit_groups: list[Any] = []
    misses: list[Any] = []
    for group in groups:
        any_of = group.get("any_of")
        any_of = any_of if isinstance(any_of, dict) else {}
        ok = bool(
            _phrases_hit(norm, any_of.get("phrases"), slot_map)
            or _regex_hit(norm, any_of.get("regex"), slot_map)
        )
        (hit_groups if ok else misses).append(group.get("id"))
    result["hit_groups"] = hit_groups
    result["misses"] = misses

    mode = pat.get("mode") or "all_groups"
    min_hits = int(pat.get("min_hits") or 1)
    if mode == "all_groups":
        groups_ok = bool(groups) and not misses
    elif mode == "any_groups":
        groups_ok = bool(hit_groups)
    else:
        groups_ok = False  # 未知 mode → fail-closed
    hits_ok = len(hit_groups) >= min_hits
    passed = groups_ok and hits_ok

    # ③ forbidden：一票否决，且优先于 branch_on_match
    forbidden = pat.get("forbidden")
    forbidden = forbidden if isinstance(forbidden, dict) else {}
    forbidden_hits = _phrases_hit(norm, forbidden.get("phrases"), slot_map)
    forbidden_hits += _regex_hit(norm, forbidden.get("regex"), slot_map)
    result["forbidden_hits"] = forbidden_hits

    # ⑤ branch_on_match：仅在 forbidden 未命中时置位；不改变 passed、不扣分
    branch_flags: list[str] = []
    if not forbidden_hits:
        for branch in _as_list(pat.get("branch_on_match")):
            if not isinstance(branch, dict):
                continue
            match = branch.get("match")
            match = match if isinstance(match, dict) else {}
            matched = bool(
                _phrases_hit(norm, match.get("phrases"), slot_map)
                or _regex_hit(norm, match.get("regex"), slot_map)
            )
            flag = branch.get("flag")
            if matched and isinstance(flag, str) and flag and flag not in branch_flags:
                branch_flags.append(flag)
    result["branch_hits"] = sorted(branch_flags)
    # flags_set 保留配置顺序（branch_flags 即按 branch_on_match 定义顺序追加，已去重）；
    # 槽位失败提前返回、forbidden 命中时本值保持初始空列表。
    result["flags_set"] = list(branch_flags)

    # ④/⑥ forbidden 否决：reason=forbidden，不在此扣分（上层 boundary_on_violation 处理）
    if forbidden_hits:
        result["passed"] = False
        result["reason"] = REASON_FORBIDDEN
        return result

    result["passed"] = passed
    result["reason"] = (
        REASON_OK if passed else (REASON_MIN_HITS if groups_ok else REASON_MISSES)
    )
    return result


__all__ = ["normalize_text", "speech_act_match", "NORMALIZE_NAME", "ON_FAIL_VALUES"]
