"""TASK-0113 P4 · Étrangère 事件引擎确定性核心（Python 孪生，VN_ARCHITECTURE §2）。

与 frontend/js/vn_engine.js 的对应函数为字节级双胞胎；QA 以固定 seed 的
golden 向量互测。纯函数、零 I/O、零随机全局态——绝不调用 random/Math.random。

范围：seed 派生、mulberry32 PRNG、加权抽签、声明式条件 DSL、state 骨架与
effects 合入（供渲染预测与互测）。终局判定（毕业/学期结束）与
vn_step_atomic 的服务端权威结算见 docs/VN_P4_CONTRACT.md（P5 实现）。
"""
from __future__ import annotations

from typing import Any, Callable

_MASK = 0xFFFFFFFF
_FNV_PRIME = 0x01000193
_FNV_OFFSET = 0x811C9DC5
_MULBERRY_INC = 0x6D2B79F5


# ---------------------------------------------------------------- seed / PRNG
def hash32(text: str) -> int:
    """FNV-1a 32bit：与 JS 侧 TextEncoder(UTF-8) + Math.imul 同构。"""
    h = _FNV_OFFSET
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * _FNV_PRIME) & _MASK
    return h


def draw(prng: int, n: float = 1.0) -> tuple[float, int]:
    """mulberry32：返回 ([0,1) 浮点数, 下一 PRNG 状态)。

    n 为保留参数，按 VN_ARCHITECTURE §2 伪代码语义不参与返回值生成
    （累计权重归一化到 [0,1) 后比较），两端口径一致。
    """
    del n
    prng = (prng + _MULBERRY_INC) & _MASK
    t = prng
    t = ((t ^ (t >> 15)) * (t | 1)) & _MASK
    t ^= (t + ((t ^ (t >> 7)) * (t | 61))) & _MASK
    return ((t ^ (t >> 14)) & _MASK) / float(1 << 32), prng


def weighted_sample(
    items: list[dict[str, Any]],
    prng: int,
    weight_fn: Callable[[dict[str, Any]], float] | None = None,
) -> tuple[dict[str, Any] | None, int]:
    """累计权重抽签；空池返回 (None, prng)，负权按 0 处理。"""
    if not items:
        return None, prng
    weights = [
        float(weight_fn(item)) if weight_fn else float(item.get("weight", 1))
        for item in items
    ]
    weights = [max(0.0, w) for w in weights]
    total = sum(weights)
    if total <= 0:
        return items[0], prng
    r, prng = draw(prng, total)
    acc = 0.0
    for item, weight in zip(items, weights):
        acc += weight / total
        if r < acc:
            return item, prng
    return items[-1], prng  # 浮点兜底


# ---------------------------------------------------------------- 条件 DSL
def cond(node: dict[str, Any] | None, state: dict[str, Any]) -> bool:
    """声明式条件求值（禁 eval）：all/any/not + 白名单字段比较。"""
    if not node:
        return True
    if "all" in node:
        return all(cond(child, state) for child in node["all"])
    if "any" in node:
        return any(cond(child, state) for child in node["any"])
    if "not" in node:
        return not cond(node["not"], state)

    field = node.get("field")
    op = node.get("op")
    value = node.get("value")
    current = state.get(field)

    if op == ">=":
        return current is not None and current >= value
    if op == "<=":
        return current is not None and current <= value
    if op == ">":
        return current is not None and current > value
    if op == "<":
        return current is not None and current < value
    if op in ("==", "eq"):
        return current == value
    if op in ("!=", "ne"):
        return current != value
    if op == "in":
        return current in (value or ())
    if op == "has":
        return isinstance(current, (list, tuple, set, dict)) and value in current
    return False  # 未知 op → fail-closed


def eligible(defs: list[dict[str, Any]], state: dict[str, Any]) -> list[dict[str, Any]]:
    """过滤出条件满足、未触发过且不在冷却内的事件定义。"""
    fired = set(state.get("fired", []))
    tick = state.get("tick", 0)
    out: list[dict[str, Any]] = []
    for event in defs:
        if event.get("id") in fired:
            continue
        conds = event.get("conditions") or {}
        cooldown = int(conds.get("cooldown_days", 0) or 0)
        last = (state.get("last_fired") or {}).get(event.get("id"))
        if last is not None and cooldown and tick - int(last) < cooldown:
            continue
        if cond(conds.get("dsl"), state):
            out.append(event)
    return out


# ---------------------------------------------------------------- 状态 / effects
def new_state(
    seed: int,
    content_version: str = "",
    affinity_config_version: str = "",
) -> dict[str, Any]:
    """新建 run 状态骨架；flags 用 list 保序、写入走幂等集合并。"""
    seed = int(seed) & _MASK
    return {
        "seed": seed,
        "prng": seed,
        "tick": 0,
        "level": {},
        "affinity": {},
        "flags": [],
        "fired": [],
        "last_fired": {},
        "pending": None,
        "content_version": content_version,
        "affinity_config_version": affinity_config_version,
        "status": "running",
    }


def apply_effects(state: dict[str, Any], effects: dict[str, Any] | None) -> dict[str, Any]:
    """把 effects 合入状态（就地改，供确定性重放）。

    flags_set 单调只增不减；xp / achievement 仅作展示字段返回给上层，
    真正的 XP/成就入账由 vn_step_atomic 服务端结算（见 P4 契约）。
    """
    effects = effects if isinstance(effects, dict) else {}
    flags = state.setdefault("flags", [])
    for flag in effects.get("flags_set") or []:
        if isinstance(flag, str) and flag and flag not in flags:
            flags.append(flag)
    for key, delta in (effects.get("affinity_delta") or {}).items():
        affinity = state.setdefault("affinity", {})
        affinity[key] = affinity.get(key, 0) + delta
    for key, delta in (effects.get("state_delta") or {}).items():
        state[key] = state.get(key, 0) + delta
    return state


__all__ = [
    "hash32",
    "draw",
    "weighted_sample",
    "cond",
    "eligible",
    "new_state",
    "apply_effects",
]
