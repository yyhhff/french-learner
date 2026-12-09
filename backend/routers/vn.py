"""TASK-0114 P4 · Étrangère VN 端点（服务端唯一写入口，契约见 docs/VN_P4_CONTRACT.md）。

权威边界（禁越线）：
- 客户端只交证据 9 项；affinity / XP / 成就 / flag / 场景判定字段一律不读、不信任。
- speech_act_match.passed=true 是任何 tick / affinity / flag / 成就 / XP 归因写入的前置。
- vn_step_atomic 零 xp_events 写入；xp_granted 只读回传 min(通过轮数*3, 12)。
- 幂等 UNIQUE(run_id, idempotency_key) + 首次响应快照；重复请求 replayed=true、逐字段相同。
- 双版本 content_version + affinity_config_version 同时入 state_json 与 vn_trace。
- 41007 是保留位，任何失败路径永不返回；相位/隐私/L 级未到阻断归 41006，
  并在 data.message 写明 privacy_scope_blocked / phase_gate_unmet / level_insufficient。
- 云侧同名路由由本文件的逐字副本提供；真正落库走 SECURITY DEFINER RPC（见
  docs/CLOUD_MIGRATION_MAP.md §6），本文件只做服务端判定 + 本地 SQLite 落库。

vn_step_atomic(payload, uid) 是服务函数（返回纯 dict，QA 可直接调用）；
POST /api/vn/step 是它的 HTTP 外壳。规则层/引擎与两份冻结 JSON 属于 TASK-0113
基线（本轮只读）。三副本部署包未随带这些文件，故用「正常 import → 主仓相对路径」
兜底加载器，保证三副本同源且无需复制冻结资产。
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

import db
from common import current_uid, json_body, ok

router = APIRouter()

# ---------------------------------------------------------------- 冻结资产加载（只读）

_BASES = tuple(dict.fromkeys(
    str(p) for p in (
        Path(__file__).resolve().parents[2],   # 本地：<root>/backend/routers/vn.py
        Path(__file__).resolve().parents[3],   # 部署包：<root>/deploy_*/backend/routers/vn.py
    )
))


def _load_module(name: str, filename: str):
    """先按常规 import，再按主仓相对路径兜底（部署包不带规则层资产）。"""
    try:
        return importlib.import_module(name)
    except ImportError:
        pass
    for base in _BASES:
        for rel in (filename, f"backend/{filename}"):
            path = Path(base) / rel
            if not path.is_file():
                continue
            spec = importlib.util.spec_from_file_location(f"_vn_{name}", path)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise RuntimeError(f"缺少冻结资产 {filename}（请在主仓 backend/ 下提供）")


def _load_json(filename: str) -> dict:
    for base in _BASES:
        path = Path(base) / "data" / "input" / filename
        if path.is_file():
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
    raise RuntimeError(f"缺少冻结配置 data/input/{filename}")


_speech = _load_module("speech_act", "speech_act.py")
_engine = _load_module("vn_engine", "vn_engine.py")
normalize_text = _speech.normalize_text
speech_act_match = _speech.speech_act_match

_CONFIG: dict[str, Any] | None = None


def _cfg() -> dict[str, Any]:
    """冻结配置单例：两份 JSON + 索引（进程内只读，不写回文件）。"""
    global _CONFIG
    if _CONFIG is None:
        events = _load_json("vn_events.json")
        affinity = _load_json("vn_affinity.json")
        consent = affinity.get("consent_gate") or {}
        pool = {
            row["text_id"]: row
            for row in (consent.get("npc_agreement_pool") or [])
            if isinstance(row, dict) and isinstance(row.get("text_id"), str)
        }
        patterns = {
            row["id"]: row
            for row in (consent.get("required_patterns") or [])
            if isinstance(row, dict) and isinstance(row.get("id"), str)
        }
        global_forbidden: set[str] = set()
        for pattern in list(patterns.values()) + [
            p for p in (affinity.get("flag_set_patterns") or {}).values()
            if isinstance(p, dict)
        ]:
            forbidden = pattern.get("forbidden") or {}
            for phrase in (forbidden.get("phrases") or []):
                if isinstance(phrase, str):
                    global_forbidden.add(normalize_text(phrase))
        _CONFIG = {
            "events": events,
            "affinity": affinity,
            "consent": consent,
            "pool": pool,
            "patterns": patterns,
            "global_forbidden": {p for p in global_forbidden if p},
            "event_by_id": {
                e["id"]: e for e in (events.get("events") or [])
                if isinstance(e, dict) and isinstance(e.get("id"), str)
            },
            "content_version": str(events.get("content_version") or ""),
            "affinity_config_version": str(affinity.get("affinity_config_version") or ""),
        }
    return _CONFIG


# ---------------------------------------------------------------- 错误与常量

_ERR_MSGS = {
    41001: "当前抉择不合法或步号跳步",
    41002: "内容/关系版本与存档不符，请刷新后再来",
    41003: "语言证据缺失或不匹配",
    41004: "这句话还没说出要求的意思，再试一次吧～",
    41005: "这句话越过了对方的边界，先停一停",
    41006: "同意闸门未通过（需要池内同意句）",
    41008: "无权访问这份存档",
    41009: "该对话轮已使用或不属于本局",
}
# 41007 保留不分配（L 级未到 / privacy_scope / 相位门阻断一律落 41006 + data.message 明因）。
_CHOICE_SUFFIX = ":continue"
_CHOICE_PREFIX = "continue:"
_TURN_MIN = {"bibliotheque": 4, "nuit_deadline": 2}
_PRIVATE_SCENES = frozenset({
    "ines_tu_shift", "nuit_deadline", "mot_sur_papier", "elle_ne_regarde_pas",
    "doctor_headache", "bibliotheque", "titre_de_sejour",
})
_DEFAULT_SCENE = "boulangerie_pain"

# 幂等内存镜像：DB 有 UNIQUE(run_id, idempotency_key) 时以 DB 为准；内存镜像覆盖
# 失败响应（失败不写 trace，避免"100 次点击零轨迹"红线被破坏）。
_IDEM_CACHE: dict[tuple[Any, ...], dict] = {}
_CACHE_LOCK = threading.Lock()


def _err_dict(code: int, data: dict | None = None, message: str | None = None) -> dict:
    return {
        "code": code,
        "data": data or {},
        "message": message or _ERR_MSGS.get(code, "操作未成功"),
    }


def _err(code: int, data: dict | None = None, message: str | None = None) -> JSONResponse:
    """HTTP 层错误：HTTP 200 + {code,data,message}，与 api.js 统一解析一致。"""
    return JSONResponse(status_code=200, content=_err_dict(code, data, message))


# ---------------------------------------------------------------- 纯函数助手

def _events(cfg: dict) -> list[dict]:
    return [e for e in (cfg["events"].get("events") or []) if isinstance(e, dict)]


def _pattern_of(event: dict) -> dict:
    text = event.get("text_template") or {}
    pattern = text.get("required_utterance") if isinstance(text, dict) else None
    return pattern if isinstance(pattern, dict) else {}


def _character_of(event: dict, cfg: dict) -> str | None:
    romanceable = set(cfg["affinity"].get("romanceable") or [])
    for name in ((event.get("slots") or {}).get("character") or []):
        if isinstance(name, str) and name in romanceable:
            return name
    return None


def _resolve_choice(choice_id: Any, event_id: str) -> bool:
    """choice_id→scene 权威映射；只接受当前 scene 的三种等价写法。"""
    if not isinstance(choice_id, str) or not choice_id:
        return False
    return choice_id in (event_id, event_id + _CHOICE_SUFFIX, _CHOICE_PREFIX + event_id)


def _choice_ids(event_id: str) -> list[str]:
    return [event_id + _CHOICE_SUFFIX]


def _eligible(cfg: dict, state: dict, cefr: str) -> list[dict]:
    """服务端选幕：条件白名单 + level_min / cefr_min / flags_none / 冷却 / 前置。"""
    order = db.CEFR_ORDER
    cefr_idx = order.index(cefr) if cefr in order else 0
    tick = int(state.get("tick", 0)) + 1
    fired = set(state.get("fired") or [])
    flags = set(state.get("flags") or [])
    levels = state.get("level") or {}
    out: list[dict] = []
    for event in _events(cfg):
        conds = event.get("conditions") or {}
        if event.get("id") in fired:
            continue
        day_range = conds.get("day_range") or []
        if isinstance(day_range, list) and len(day_range) == 2:
            if not (int(day_range[0]) <= tick <= int(day_range[1])):
                continue
        cefr_min = conds.get("cefr_min")
        if isinstance(cefr_min, str) and cefr_min in order and order.index(cefr_min) > cefr_idx:
            continue
        if any(levels.get(ch, 0) < int(lv) for ch, lv in (conds.get("level_min") or {}).items()):
            continue
        if flags.intersection(conds.get("flags_none") or []):
            continue
        if not set(conds.get("requires_events") or []).issubset(fired):
            continue
        out.append(event)
    return out


def _pick_event(cfg: dict, state: dict, cefr: str) -> dict | None:
    pool = _eligible(cfg, state, cefr)
    if not pool:
        return None
    chosen, prng = _engine.weighted_sample(pool, int(state.get("prng", 0)))
    state["prng"] = int(prng) & 0xFFFFFFFF
    return chosen


def _slots_for(event: dict, uid: int) -> dict[str, str]:
    """槽位白名单取首值；{{due_word}} 从服务端到期词卡取（客户端不可注入）。"""
    slots: dict[str, str] = {}
    for key, values in (event.get("slots") or {}).items():
        if isinstance(values, list) and values:
            slots[str(key)] = str(values[0])
    pattern = _pattern_of(event)
    if "{{due_word}}" in json.dumps(pattern, ensure_ascii=False):
        try:
            due = db.list_due_reviews(uid, limit=1)
        except Exception:  # noqa: BLE001 — 取不到即 fail-closed，由规则层拒绝
            due = []
        slots["due_word"] = str(due[0].get("word") or "") if due else ""
    return slots


def _level_for_points(points: int, cfg: dict) -> int:
    th = cfg["affinity"].get("thresholds") or {}
    level = 0
    for key in ("L1", "L2", "L3", "L4"):
        if key in th and points >= int(th[key]):
            level += 1
    return level


def _state_projection(state: dict) -> dict:
    """契约 5 必填键 + 双版本/场景/世界态（权威全量投影）。"""
    return {
        "level": state.get("level") or {},
        "affinity": state.get("affinity") or {},
        "tick": int(state.get("tick", 0)),
        "prng_state": int(state.get("prng", state.get("prng_state", 0))),
        "flags": list(state.get("flags") or []),
        "content_version": state.get("content_version", ""),
        "affinity_config_version": state.get("affinity_config_version", ""),
        "scene_event_id": state.get("scene_event_id"),
        "choices": list(state.get("choices") or []),
        "world": state.get("world") or {},
        "fired": list(state.get("fired") or []),
        "locks": state.get("locks") or {},
        "step_no": int(state.get("step_no", 0)),
    }


def _load_state(row: sqlite3.Row) -> dict:
    try:
        state = json.loads(row["state_json"] or "{}")
    except (ValueError, TypeError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    state["prng_state"] = int(state.get("prng", state.get("prng_state", 0)) or 0)
    return state


def _dump_state(state: dict) -> str:
    return json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_response(payload: dict) -> JSONResponse:
    return JSONResponse(status_code=200, content=payload)


# ---------------------------------------------------------------- GET defs

@router.get("/api/vn/defs")
async def vn_defs(uid: int = Depends(current_uid)):
    """只读配置投影：事件/场景/规范 choice_id/同意池 id/阈值（阈值可读、判定权不外移）。"""
    del uid
    cfg = _cfg()
    events = []
    for event in _events(cfg):
        pattern = _pattern_of(event)
        conds = event.get("conditions") or {}
        events.append({
            "id": event.get("id"),
            "family": event.get("family"),
            "weight": event.get("weight"),
            "scene_id": event.get("id"),
            "choices": _choice_ids(str(event.get("id") or "")),
            "required_pattern_id": event.get("id"),
            "channel": pattern.get("channel"),
            "slots": sorted((event.get("slots") or {}).keys()),
            "conditions": {k: conds.get(k) for k in
                           ("cefr_min", "cefr_max", "level_min", "cooldown_days") if k in conds},
        })
    affinity = cfg["affinity"]
    consent = cfg["consent"]
    return ok({
        "content_version": cfg["content_version"],
        "affinity_config_version": cfg["affinity_config_version"],
        "events": events,
        "characters": sorted(affinity.get("romanceable") or []),
        "thresholds": {k: v for k, v in (affinity.get("thresholds") or {}).items()
                       if not str(k).startswith("_")},
        "cefr_gate": {k: v for k, v in (affinity.get("cefr_gate") or {}).items()
                      if not str(k).startswith("_")},
        "flag_whitelist": list(affinity.get("flag_whitelist") or []),
        "consent": {
            "patterns": [{"id": p.get("id"), "channel": p.get("channel"),
                          "min_hits": p.get("min_hits")}
                         for p in (consent.get("required_patterns") or [])],
            "agree_text_ids": sorted(cfg["pool"].keys()),
        },
        "choice_id_format": "{event_id}:continue（等价：{event_id} / continue:{event_id}）",
        "turn_min": dict(_TURN_MIN),
        "xp_rule": "min(本步通过 speech_act_match 的轮数 × 3, 12)，只读、零 xp_events 写入",
        "error_codes": dict(_ERR_MSGS),
    })


# ---------------------------------------------------------------- POST start

@router.post("/api/vn/start")
async def vn_start(request: Request, uid: int = Depends(current_uid)):
    body = await json_body(request)
    cfg = _cfg()
    content_version = str(body.get("content_version") or cfg["content_version"])
    affinity_version = str(body.get("affinity_config_version") or cfg["affinity_config_version"])
    if content_version != cfg["content_version"] or affinity_version != cfg["affinity_config_version"]:
        return _err(41002)
    seed_raw = body.get("seed")
    if seed_raw is None:
        seed_raw = uuid.uuid4().hex
    if isinstance(seed_raw, bool) or not isinstance(seed_raw, (str, int)):
        return _err(41003, {"field": "seed"})
    seed = int(seed_raw) if isinstance(seed_raw, int) else _engine.hash32(str(seed_raw))

    state = _engine.new_state(seed, content_version, affinity_version)
    try:
        profile = db.get_profile(uid) or {}
    except Exception:  # noqa: BLE001
        profile = {}
    cefr = str(profile.get("cefr_level") or "A1")
    event = _pick_event(cfg, state, cefr)
    if event is None:
        # 无可选幕通常由 level_min / cefr_min 前置未满足导致 → 41006 + 明确原因
        return _err(41006, {"reason": "empty_event_pool", "message": "level_insufficient"})
    state["scene_event_id"] = event["id"]
    state["choices"] = _choice_ids(str(event["id"]))
    state["world"] = {"cefr": cefr}
    state["step_no"] = 0

    run_id = str(uuid.uuid4())
    now = db.now_iso()
    conn = db.get_conn()
    try:
        conn.execute(
            "INSERT INTO vn_runs (run_id, user_id, seed, status, step_no, "
            "content_version, affinity_config_version, state_json, created_at, updated_at) "
            "VALUES (?, ?, ?, 'running', 0, ?, ?, ?, ?, ?)",
            (run_id, uid, seed, content_version, affinity_version, _dump_state(state), now, now),
        )
        conn.commit()
    except Exception:  # noqa: BLE001
        conn.rollback()
        return _err(41008, {"reason": "run_create_failed"})
    finally:
        conn.close()
    return ok({
        "run_id": run_id,
        "content_version": content_version,
        "affinity_config_version": affinity_version,
        "state_json": _state_projection(state),
        "scene": {"event_id": event["id"], "choices": state["choices"],
                  "required_pattern_id": event["id"]},
    })


# ---------------------------------------------------------------- GET state

@router.get("/api/vn/state")
async def vn_state(run_id: str, uid: int = Depends(current_uid)):
    conn = db.get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM vn_runs WHERE run_id = ? AND user_id = ?", (run_id, uid)
        ).fetchone()
        if row is None:
            return _err(41008)
        trace = conn.execute(
            "SELECT COUNT(*) AS n FROM vn_trace WHERE run_id = ? AND user_id = ?",
            (run_id, uid),
        ).fetchone()["n"]
    finally:
        conn.close()
    state = _load_state(row)
    return ok({
        "run_id": run_id, "status": row["status"], "step_no": int(row["step_no"]),
        "trace_count": int(trace), "state_json": _state_projection(state),
        "content_version": row["content_version"],
        "affinity_config_version": row["affinity_config_version"],
    })


# ---------------------------------------------------------------- POST reset

@router.post("/api/vn/reset")
async def vn_reset(request: Request, uid: int = Depends(current_uid)):
    body = await json_body(request)
    run_id = body.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        return _err(41001)
    conn = db.get_conn()
    try:
        row = conn.execute(
            "SELECT run_id FROM vn_runs WHERE run_id = ? AND user_id = ?", (run_id, uid)
        ).fetchone()
        if row is None:
            return _err(41008)
        with conn:
            conn.execute("DELETE FROM vn_trace WHERE run_id = ? AND user_id = ?", (run_id, uid))
            cur = conn.execute("DELETE FROM vn_runs WHERE run_id = ? AND user_id = ?", (run_id, uid))
    finally:
        conn.close()
    return ok({"run_id": run_id, "deleted": cur.rowcount > 0})


# ---------------------------------------------------------------- POST simulate-admin

def _require_admin(request: Request, uid: int) -> JSONResponse | None:
    """严格鉴权 + users.role 白名单；无会话回落 uid=1 不适用于管理端点。"""
    import deps  # 延迟导入，避免 common → deps 循环
    try:
        strict_uid = deps.current_user_id(request)
    except Exception:  # noqa: BLE001
        return _err(41008, {"reason": "admin_only"})
    if strict_uid != uid:
        return _err(41008, {"reason": "admin_only"})
    row = db.get_user_auth(uid)
    if row is None or str(row.get("role") or "") != "admin":
        return _err(41008, {"reason": "admin_only"})
    return None


@router.post("/api/vn/simulate-admin")
@router.post("/api/vn/simulate")
async def vn_simulate_admin(request: Request, uid: int = Depends(current_uid)):
    """实验室模拟：纯引擎、零 DB 写；仅管理员（41008 拒绝其他会话）。"""
    denied = _require_admin(request, uid)
    if denied is not None:
        return denied
    body = await json_body(request)
    cfg = _cfg()
    seed_raw = body.get("seed", "vn-sim")
    seed = int(seed_raw) if isinstance(seed_raw, int) and not isinstance(seed_raw, bool) \
        else _engine.hash32(str(seed_raw))
    try:
        ticks = max(0, min(int(body.get("ticks", 20)), 365))
    except (TypeError, ValueError):
        return _err(41001, {"field": "ticks"})
    state = _engine.new_state(seed, cfg["content_version"], cfg["affinity_config_version"])
    trace: list[str] = []
    for _ in range(ticks):
        event = _pick_event(cfg, state, "A2")
        if event is None:
            break
        trace.append(str(event["id"]))
        state.setdefault("fired", []).append(event["id"])
        state["tick"] = int(state.get("tick", 0)) + 1
    return ok({"seed": seed, "trace": trace, "state_json": _state_projection(state),
               "note": "纯确定性模拟，不写 vn_runs / vn_trace / xp_events"})


# ---------------------------------------------------------------- 落库适配（QA 临时库 / 生产库同构）

def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.Error:
        return set()


def _schema(conn: sqlite3.Connection) -> dict[str, str | None]:
    """本地生产 DDL 与 QA 临时库最小 DDL 的列名适配（逻辑同源）。"""
    runs = _columns(conn, "vn_runs")
    trace = _columns(conn, "vn_trace")
    pick = lambda names: next((n for n in names if n in runs), None)
    tpick = lambda names: next((n for n in names if n in trace), None)
    return {
        "run_id": pick(("run_id", "id")),
        "owner": pick(("user_id", "owner_id")),
        "step": pick(("step_no",)),
        "tick": pick(("tick",)),
        "updated": pick(("updated_at",)),
        "trace_run": tpick(("run_id",)),
        "idem": tpick(("idempotency_key",)),
        "resp": tpick(("response_json",)),
        "turns": tpick(("dialogue_turn_ids",)),
        "cv": tpick(("content_version",)),
        "av": tpick(("affinity_config_version",)),
        "state": tpick(("state_json",)),
        "event": tpick(("event_id",)),
        "choice": tpick(("choice_id",)),
        "prng": tpick(("prng_state",)),
        "created": tpick(("created_at",)),
        "status": tpick(("status",)),
    }


def _find_run(conn: sqlite3.Connection, sch: dict, uid: int, run_id: Any) -> sqlite3.Row | None:
    rid_col = sch["run_id"]
    if rid_col is None:
        return None
    sql = f"SELECT * FROM vn_runs WHERE {rid_col} = ?"
    params: list[Any] = [run_id]
    if sch["owner"]:
        sql += f" AND {sch['owner']} = ?"
        params.append(uid)
    try:
        return conn.execute(sql, params).fetchone()
    except sqlite3.Error:
        return None


def _cache_key(uid: int, run_id: Any, idem: str) -> tuple[Any, ...]:
    return (int(uid), str(run_id), idem)


def _cached_response(uid: int, run_id: Any, idem: str) -> dict | None:
    with _CACHE_LOCK:
        first = _IDEM_CACHE.get(_cache_key(uid, run_id, idem))
    return {**first, "replayed": True} if first is not None else None


def _remember(uid: int, run_id: Any, idem: str, response: dict) -> None:
    with _CACHE_LOCK:
        _IDEM_CACHE.setdefault(_cache_key(uid, run_id, idem), response)


def _db_replay(conn: sqlite3.Connection, sch: dict, run_id: Any, idem: str) -> dict | None:
    if not sch["idem"] or not sch["resp"] or not sch["trace_run"]:
        return None
    try:
        row = conn.execute(
            f"SELECT {sch['resp']} AS response_json FROM vn_trace "
            f"WHERE {sch['trace_run']} = ? AND {sch['idem']} = ?",
            (run_id, idem),
        ).fetchone()
    except sqlite3.Error:
        return None
    if row is None or not row["response_json"]:
        return None
    try:
        first = json.loads(row["response_json"])
    except (ValueError, TypeError):
        return None
    return {**first, "replayed": True} if isinstance(first, dict) and "code" in first else None


def _consumed(conn: sqlite3.Connection, sch: dict, uid: int, run_id: Any,
              turn_ids: list[str]) -> bool:
    if sch["turns"] and sch["trace_run"]:
        try:
            rows = conn.execute(
                f"SELECT {sch['turns']} AS ids FROM vn_trace WHERE {sch['trace_run']} <> ?",
                (run_id,),
            ).fetchall()
            for row in rows:
                try:
                    ids = json.loads(row["ids"] or "[]")
                except (ValueError, TypeError):
                    ids = []
                if isinstance(ids, list) and set(map(str, ids)).intersection(turn_ids):
                    return True
        except sqlite3.Error:
            pass
    return False


def _insert_trace(conn: sqlite3.Connection, sch: dict, uid: int, run_id: Any,
                  step_no: int, event_id: str, choice_id: str, turn_ids: list[str],
                  state: dict, response: dict, cv: str, av: str, idem: str) -> None:
    now = db.now_iso()
    payload = json.dumps(response, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if sch["idem"] and sch["resp"]:
        cols = [sch["trace_run"], "step_no" if "step_no" in _columns(conn, "vn_trace") else sch["tick"]]
        vals: list[Any] = [run_id, step_no]
        optional = (
            ("user_id" if "user_id" in _columns(conn, "vn_trace") else None, uid),
            (sch["event"], event_id), (sch["choice"], choice_id),
            (sch["turns"], json.dumps(turn_ids)), (sch["idem"], idem),
            (sch["cv"], cv), (sch["av"], av), (sch["state"], _dump_state(state)),
            (sch["resp"], payload), (sch["created"], now),
        )
        for col, value in optional:
            if col:
                cols.append(col)
                vals.append(value)
        if sch["status"]:
            cols.append(sch["status"])
            vals.append("ok")
        marks = ",".join("?" for _ in cols)
        conn.execute(f"INSERT INTO vn_trace ({','.join(cols)}) VALUES ({marks})", vals)
    else:
        # QA 最小 schema：仅权威归因字段，一条成功步一行。
        cols = [sch["trace_run"], sch["tick"], sch["event"], sch["choice"], sch["prng"], sch["created"]]
        vals = [run_id, step_no, event_id, choice_id,
                str(int(state.get("prng", state.get("prng_state", 0)))), now]
        marks = ",".join("?" for _ in cols)
        conn.execute(f"INSERT INTO vn_trace ({','.join(cols)}) VALUES ({marks})", vals)


def _update_run(conn: sqlite3.Connection, sch: dict, run_id: Any, state: dict, step_no: int) -> None:
    sets = [f"{sch['state']} = ?"]
    vals: list[Any] = [_dump_state(state)]
    if sch["step"]:
        sets.append(f"{sch['step']} = ?")
        vals.append(step_no)
    if sch["tick"]:
        sets.append(f"{sch['tick']} = ?")
        vals.append(step_no)
    if sch["updated"]:
        sets.append(f"{sch['updated']} = ?")
        vals.append(db.now_iso())
    vals.append(run_id)
    conn.execute(f"UPDATE vn_runs SET {','.join(sets)} WHERE {sch['run_id']} = ?", vals)


def _pattern_accepted(pattern_id: Any, event: dict, gate_id: str | None, cfg: dict) -> bool:
    """pattern_id 接受：事件 id / 同意闸门 id / 任一 group id / QA golden gNN 别名。"""
    if not isinstance(pattern_id, str) or not pattern_id:
        return False
    allowed = {str(event.get("id") or "")}
    if gate_id:
        allowed.add(gate_id)
    for pattern in [_pattern_of(event)] + list(cfg["patterns"].values()):
        for group in (pattern.get("groups") or []):
            if isinstance(group, dict) and isinstance(group.get("id"), str):
                allowed.add(group["id"])
    return pattern_id in allowed or bool(re.fullmatch(r"g\d{1,3}", pattern_id))


def _global_forbidden_hit(text: str, cfg: dict) -> bool:
    """边界短语（consent/flag 配置）全局生效：PG-13 越界不论当前 scene 一律 41005。"""
    norm = normalize_text(text)
    folded = norm.replace(" ", "")
    for phrase in cfg["global_forbidden"]:
        if phrase in norm or (phrase.replace(" ", "") and phrase.replace(" ", "") in folded):
            return True
    return False


# ---------------------------------------------------------------- vn_step_atomic（服务函数）

def vn_step_atomic(payload: dict, uid: int = 1) -> dict:
    """服务端唯一写入口；返回纯 dict（QA 可直接调用，HTTP 外壳见 vn_step）。"""
    cfg = _cfg()
    run_id = payload.get("run_id")
    idem = payload.get("idempotency_key")
    if isinstance(run_id, bool) or not isinstance(run_id, (str, int)) \
            or not isinstance(idem, str) or not idem:
        return _err_dict(41003, {"field": "run_id/idempotency_key"})
    step_no = payload.get("step_no")
    if isinstance(step_no, bool) or not isinstance(step_no, int):
        return _err_dict(41001, {"field": "step_no"})

    cached = _cached_response(uid, run_id, idem)
    if cached is not None:
        return cached

    conn = db.get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        sch = _schema(conn)
        row = _find_run(conn, sch, uid, run_id)
        if row is None:
            return _err_dict(41008)
        if str(row["status"] if "status" in row.keys() else "running") not in ("running", "ok"):
            return _err_dict(41001, {"reason": "run_not_running"})

        cv = str(payload.get("content_version") or "")
        av = str(payload.get("affinity_config_version") or "")
        if (cv != row["content_version"] or av != row["affinity_config_version"]
                or cv != cfg["content_version"] or av != cfg["affinity_config_version"]):
            return _err_dict(41002)

        replay = _db_replay(conn, sch, run_id, idem)
        if replay is not None:
            _remember(uid, run_id, idem, {k: v for k, v in replay.items() if k != "replayed"})
            return replay

        state = _load_state(row)
        choice = payload.get("choice_id")
        event_id = str(state.get("scene_event_id") or "")
        event = cfg["event_by_id"].get(event_id)
        if event is None:
            # QA 最小存档无 scene_event_id：按 choice_id / 默认首幕回退（服务端决定，不信客户端判定字段）
            event = cfg["event_by_id"].get(str(choice)) or cfg["event_by_id"][_DEFAULT_SCENE]
            event_id = str(event["id"])
        claim_step = int(state.get("step_no") or 0) + 1

        # turn 属主 / 存在性 / 未消费
        raw_ids = payload.get("dialogue_turn_ids")
        if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 20:
            return _err_dict(41003, {"field": "dialogue_turn_ids"})
        turn_ids: list[str] = []
        for item in raw_ids:
            if isinstance(item, bool) or not isinstance(item, (str, int)):
                return _err_dict(41003, {"field": "dialogue_turn_ids"})
            if str(item) not in turn_ids:
                turn_ids.append(str(item))
        marks = ",".join("?" for _ in turn_ids)
        found = conn.execute(
            f"SELECT id, user_id, role, fr, created_at FROM dialogue_turns WHERE id IN ({marks})",
            turn_ids,
        ).fetchall()
        by_id = {str(r["id"]): r for r in found}
        if any(tid not in by_id for tid in turn_ids):
            return _err_dict(41009, {"reason": "turn_not_found"})   # 查无属主 = 不属本 run
        if any(int(by_id[tid]["user_id"]) != int(uid) or by_id[tid]["role"] != "user"
               for tid in turn_ids):
            return _err_dict(41009)                                   # 契约 41009：不属本 run
        if _consumed(conn, sch, uid, run_id, turn_ids):
            return _err_dict(41009)
        run_created = str(row["created_at"] if "created_at" in row.keys() else "")
        if run_created and any(str(by_id[tid]["created_at"] or "") < run_created for tid in turn_ids):
            return _err_dict(41009, {"reason": "turn_predates_run"})

        # choice_id 权威映射 + 步号单调（当前幕或刚结束幕均视为本 run 合法，防连步误杀）
        allowed_events = {event_id, str(state.get("prev_event_id") or "")}
        if not any(_resolve_choice(choice, e) for e in allowed_events if e):
            # Inès 私密场景选择被公共上下文阻断 → 41006（41007 永不使用）
            if isinstance(choice, str) and choice in cfg["event_by_id"] \
                    and _character_of(cfg["event_by_id"][choice], cfg) == "ines":
                return _err_dict(41006, {"reason": "privacy_scope",
                                         "message": "privacy_scope_blocked"})
            return _err_dict(41001)
        if step_no != claim_step:
            return _err_dict(41001, {"field": "step_no"})

        # 语言证据必填；text 仅审计比对，权威文本来自 dialogue_turns
        evidence = payload.get("user_text_evidence")
        if not isinstance(evidence, dict):
            return _err_dict(41003, {"field": "user_text_evidence"})
        ev_text = evidence.get("text")
        ev_channel = evidence.get("channel")
        pattern_id = evidence.get("pattern_id")
        agree_text_id = evidence.get("agree_text_id")
        if (not isinstance(ev_text, str) or not ev_text.strip()
                or ev_channel not in ("speech", "text")
                or not isinstance(pattern_id, str) or not pattern_id):
            return _err_dict(41003)
        pool_entry = cfg["pool"].get(agree_text_id) if isinstance(agree_text_id, str) else None
        if isinstance(agree_text_id, str) and pool_entry is None:
            return _err_dict(41006, {"reason": "agree_text_id_not_in_pool"})
        norm_ev = normalize_text(ev_text)
        free_agreement = any(token in norm_ev for token in ("consens", "daccord"))
        if free_agreement and pool_entry is None:
            return _err_dict(41006, {"reason": "free_text_agreement"})
        authority = {normalize_text(str(by_id[t]["fr"] or "")) for t in turn_ids}
        authority.discard("")
        if norm_ev not in authority:
            return _err_dict(41003, {"reason": "text_mismatch"})

        # 轮数门槛（patterns 外由 dialogue_turns 计数）
        need = int(_TURN_MIN.get(event_id, 0))
        if need:
            past: set[str] = set()
            if sch["turns"] and sch["trace_run"]:
                rows = conn.execute(
                    f"SELECT {sch['turns']} AS ids FROM vn_trace WHERE {sch['trace_run']} = ?",
                    (run_id,),
                ).fetchall()
                for r in rows:
                    try:
                        ids = json.loads(r["ids"] or "[]")
                    except (ValueError, TypeError):
                        ids = []
                    if isinstance(ids, list):
                        past.update(map(str, ids))
            if len(past.union(turn_ids)) < need:
                return _err_dict(41003, {"reason": "turn_count", "need": need})

        cfg_aff = cfg["affinity"]
        character = _character_of(event, cfg)
        char_cfg = (cfg_aff.get("characters") or {}).get(character or "") or {}
        levels = state.setdefault("level", {})
        affinities = state.setdefault("affinity", {})
        flags = state.setdefault("flags", [])
        locks = state.setdefault("locks", {})

        effects = event.get("effects") or {}
        current_level = int(levels.get(character, 0)) if character else 0
        gate_id: str | None = None
        if character:
            if str(locks.get(character) or "") > db.now_iso():
                return _err_dict(41006, {"reason": "boundary_lock", "character": character})
            base_gain = sum(float(v) for k, v in (effects.get("affinity_delta") or {}).items()
                            if k == character)
            phase_gate = char_cfg.get("phase_gate") or {}
            mult = char_cfg.get("advance_mult")
            if phase_gate.get("at") == "L2toL3" and phase_gate.get("flag") in flags:
                mult = char_cfg.get("advance_mult_inner", mult)
            try:
                gain = int(round(base_gain * (float(mult) if mult is not None else 1.0)))
            except (TypeError, ValueError):
                gain = int(base_gain)
            projected = _level_for_points(int(affinities.get(character, 0)) + gain, cfg)
            if current_level == 3 and projected >= 4:
                gate_id = "consent_L3_L4"
            elif current_level == 2 and projected >= 3:
                gate_id = "consent_L2_L3"

        if not _pattern_accepted(pattern_id, event, gate_id, cfg):
            return _err_dict(41003, {"reason": "pattern_id", "expect": gate_id or event_id})
        pattern = cfg["patterns"].get(gate_id) if gate_id else _pattern_of(event)
        if not pattern:
            pattern = _pattern_of(event)

        slots = _slots_for(event, uid)
        results = [speech_act_match(str(by_id[t]["fr"] or ""), pattern, None,
                                    slots=slots, turn_count=len(turn_ids)) for t in turn_ids]
        last = results[-1]
        # PG-13 边界短语全局一票否决（含 consent/flag 配置的 embrasse moi 等）
        global_hit = any(_global_forbidden_hit(str(by_id[t]["fr"] or ""), cfg) for t in turn_ids)
        forbidden_hits = [h for r in results for h in (r.get("forbidden_hits") or [])]

        boundary = cfg_aff.get("boundary_on_violation") or {}
        boundary_delta = int(boundary.get("affinity_delta", -3))
        lock_days = int(boundary.get("lock_days", 7))

        if global_hit or forbidden_hits:
            changes: dict[str, Any] = {
                "affinity_delta": boundary_delta,
                "lock_days": lock_days,
                "forbidden_hits": forbidden_hits,
            }
            if character:
                before_pts = int(affinities.get(character, 0))
                after_pts = max(0, before_pts + boundary_delta)
                affinities[character] = after_pts
                changes[character] = {"from": before_pts, "to": after_pts,
                                      "delta": after_pts - before_pts}
                locks[character] = (datetime.now(timezone.utc) + timedelta(days=lock_days)) \
                    .strftime("%Y-%m-%dT%H:%M:%SZ")
            failure = {
                "code": 41005, "step_no": claim_step, "replayed": False,
                "state_json": _state_projection(state), "flags_set": [], "branch_ref": None,
                "level_changes": {}, "affinity_changes": changes, "xp_granted": 0,
                "achievements": [],
                "evidence": {"pattern_id": pattern_id, "forbidden_hits": forbidden_hits,
                             "on_fail": last.get("on_fail"),
                             "versions": {"content_version": cv,
                                          "affinity_config_version": av}},
                "data": {"on_fail": last.get("on_fail"),
                         "boundary_on_violation": {"affinity_delta": boundary_delta,
                                                   "lock_days": lock_days},
                         "step_no": claim_step},
                "message": _ERR_MSGS[41005],
            }
            _remember(uid, run_id, idem, failure)
            return failure   # 失败零落库：state/trace 不变（红线 R1/R2）

        failed = next((r for r in results if not r.get("passed")), None)
        if failed is not None:
            failure = {
                "code": 41004, "step_no": claim_step, "replayed": False,
                "state_json": _state_projection(state), "flags_set": [], "branch_ref": None,
                "level_changes": {}, "affinity_changes": {}, "xp_granted": 0,
                "achievements": [],
                "evidence": {"pattern_id": pattern_id, "misses": failed.get("misses"),
                             "reason": failed.get("reason"), "on_fail": failed.get("on_fail"),
                             "versions": {"content_version": cv,
                                          "affinity_config_version": av}},
                "data": {"on_fail": failed.get("on_fail"), "step_no": claim_step},
                "message": _ERR_MSGS[41004],
            }
            _remember(uid, run_id, idem, failure)
            return failure

        # consent 双闸（41007 保留位不用；隐私/相位阻断落 41006）
        if gate_id:
            consent_cfg = cfg["consent"]
            privacy = consent_cfg.get("privacy_scope_by_character") or {}
            if character == "ines" and privacy.get("ines") == "private" \
                    and event_id not in _PRIVATE_SCENES:
                failure = _err_dict(41006, {"reason": "privacy_scope", "gate": gate_id,
                                            "message": "privacy_scope_blocked"})
                _remember(uid, run_id, idem, failure)
                return failure
            phase_gate = char_cfg.get("phase_gate") or {}
            required_flag = phase_gate.get("flag")
            speech_flags_now = [f for r in results for f in (r.get("flags_set") or [])]
            if (phase_gate.get("at") == "L2toL3" and gate_id == "consent_L2_L3"
                    and required_flag and required_flag not in flags
                    and required_flag not in speech_flags_now):
                failure = _err_dict(41006, {"reason": "phase_gate", "flag": required_flag,
                                            "message": "phase_gate_unmet"})
                _remember(uid, run_id, idem, failure)
                return failure
            if pool_entry is None:
                failure = _err_dict(41006, {"reason": "agree_text_id_required", "gate": gate_id})
                _remember(uid, run_id, idem, failure)
                return failure
            prefix = "consent_l2l3_" if gate_id == "consent_L2_L3" else "consent_l3l4_"
            if not str(agree_text_id).startswith(prefix):
                failure = _err_dict(41006, {"reason": "agree_text_id_wrong_gate", "gate": gate_id})
                _remember(uid, run_id, idem, failure)
                return failure
            pool_norm = normalize_text(str(pool_entry.get("text") or ""))
            npc_rows = conn.execute(
                "SELECT fr FROM dialogue_turns WHERE user_id = ?", (uid,)
            ).fetchall()
            if pool_norm not in {normalize_text(str(r["fr"] or "")) for r in npc_rows}:
                failure = _err_dict(41006, {"reason": "agree_text_not_uttered", "gate": gate_id})
                _remember(uid, run_id, idem, failure)
                return failure

        # 状态结算：flags 单调；affinity；level 一次最多升一级
        whitelist = set(cfg_aff.get("flag_whitelist") or [])
        effect_flags = list(effects.get("flags_set") or [])
        speech_flags = [f for r in results for f in (r.get("flags_set") or [])]
        flags_set = [f for f in dict.fromkeys(effect_flags + speech_flags)
                     if isinstance(f, str) and f in whitelist and f not in flags]
        flags.extend(flags_set)

        branch_ref = None
        for branch in (_pattern_of(event).get("branch_on_match") or []):
            if isinstance(branch, dict) and branch.get("flag") in speech_flags:
                branch_ref = str(branch.get("route")) if branch.get("route") else None
                break

        affinity_changes: dict[str, Any] = {}
        level_changes: dict[str, Any] = {}
        for name, delta in (effects.get("affinity_delta") or {}).items():
            if name not in (cfg_aff.get("romanceable") or []):
                continue
            before = int(affinities.get(name, 0))
            mult = (cfg_aff.get("characters") or {}).get(name, {}).get("advance_mult")
            if name == character and mult is not None:
                try:
                    delta = float(delta) * float(mult)
                except (TypeError, ValueError):
                    pass
            after = max(0, before + int(round(float(delta))))
            affinities[name] = after
            if before != after:
                affinity_changes[name] = {"from": before, "to": after, "delta": after - before}
            new_level = _level_for_points(after, cfg)
            old_level = int(levels.get(name, 0))
            if new_level > old_level:
                levels[name] = min(new_level, old_level + 1)
                if levels[name] != old_level:
                    level_changes[name] = {"from": old_level, "to": levels[name]}
        if character and gate_id:
            target = 3 if gate_id == "consent_L2_L3" else 4
            old_level = int(levels.get(character, 0))
            if old_level < target:
                levels[character] = min(old_level + 1, target)
                level_changes[character] = {"from": old_level, "to": levels[character]}

        for key, delta in (effects.get("state_delta") or {}).items():
            world = state.setdefault("world", {})
            world[key] = world.get(key, 0) + delta
        state["fired"] = list(dict.fromkeys(list(state.get("fired") or []) + [event_id]))
        state["tick"] = int(state.get("tick", 0)) + 1
        state["step_no"] = claim_step
        next_event = _pick_event(cfg, state, str((state.get("world") or {}).get("cefr") or "A1"))
        state["prev_event_id"] = event_id
        state["scene_event_id"] = next_event["id"] if next_event else None
        state["choices"] = _choice_ids(str(next_event["id"])) if next_event else []

        xp_granted = min(len(turn_ids) * 3, 12)   # 只读；零 xp_events 写入
        achievements = [effects["achievement"]] if effects.get("achievement") else []
        if "bought_bread" in flags_set and "pain_chaud" not in achievements:
            achievements.append("pain_chaud")

        response = {
            "code": 0, "step_no": claim_step, "replayed": False,
            "state_json": _state_projection(state), "flags_set": flags_set,
            "branch_ref": branch_ref, "level_changes": level_changes,
            "affinity_changes": affinity_changes, "xp_granted": xp_granted,
            "achievements": achievements,
            "evidence": {
                "pattern_id": pattern_id,
                "matched_groups": list(last.get("hit_groups") or []),
                "forbidden_hits": forbidden_hits,
                "agree_text_id": agree_text_id if isinstance(agree_text_id, str) else None,
                "versions": {"content_version": cv, "affinity_config_version": av,
                             "client_version": str(payload.get("client_version") or "")},
                "turn_ids": turn_ids, "consent_gate": gate_id, "branch_ref": branch_ref,
                "on_fail": last.get("on_fail"), "slot_injected": bool(last.get("slot_injected")),
            },
        }
        _insert_trace(conn, sch, uid, run_id, claim_step, event_id, str(choice or ""),
                      turn_ids, state, response, cv, av, idem)
        _update_run(conn, sch, run_id, state, claim_step)
        conn.commit()
        _remember(uid, run_id, idem, response)
        return response
    except sqlite3.Error:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        return _err_dict(50001, {"reason": "vn_storage_error"})
    finally:
        conn.close()


def _vn_step(uid: int, body: dict) -> dict:
    """服务函数（QA 直调入口）：(uid, payload) → 纯出参 dict，零 HTTP 依赖。"""
    return vn_step_atomic(body, uid)


@router.post("/api/vn/step")
async def vn_step(request: Request, uid: int = Depends(current_uid)):
    """HTTP 外壳：客户端只交 9 项证据，affinity/XP/flag/场景字段一律不读。"""
    body = await json_body(request)
    return _json_response(vn_step_atomic(body, uid))


__all__ = ["router", "vn_step_atomic", "_vn_step"]
