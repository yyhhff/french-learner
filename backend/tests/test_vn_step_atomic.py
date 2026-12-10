"""TASK-0114 · vn_step_atomic 服务端原子写入口契约测试（quality-lead 所有）。

运行（一律 venv python，cwd = backend）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \
        -m unittest tests.test_vn_step_atomic -v

唯一接口真相：docs/VN_P4_CONTRACT.md §2（入参 9 / 出参 / 错误码 / 幂等 / 结算顺序）。
断言按冻结契约写，不臆造；ENG 落盘 routers/vn.py 后仅校准本文件顶部「适配层」，
断言口径不动。ENG 实际接口：内部服务函数 `_vn_step(uid, body) -> JSONResponse`
+ HTTP 路由 POST /api/vn/step；错误包络 {code,data,message}，成功字段在顶层。

静态契约用例无需 ENG 即可运行；RPC 用例以 @unittest.skipUnless(STEP_AVAILABLE) 门控。
"""
from __future__ import annotations

import importlib
import inspect
import json
import re
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from typing import Any, Callable
from unittest import mock

_BACKEND = Path(__file__).resolve().parents[1]
_ROOT = _BACKEND.parent
for _p in (str(_BACKEND), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 仅 TASK-0113 冻结件（可读，不拥有）
from speech_act import ON_FAIL_VALUES  # noqa: E402

CONTRACT_MD = _ROOT / "docs" / "VN_P4_CONTRACT.md"
AFFINITY_JSON = _ROOT / "data" / "input" / "vn_affinity.json"
EVENTS_JSON = _ROOT / "data" / "input" / "vn_events.json"
VN_ROUTER_PY = _BACKEND / "routers" / "vn.py"

# ---------------------------------------------------------------- 冻结常量（逐字取自契约 §2）
ERR = {
    "BAD_CHOICE": 41001, "VERSION_DRIFT": 41002, "NO_EVIDENCE": 41003,
    "SPEECH_FAIL": 41004, "FORBIDDEN": 41005, "CONSENT": 41006,
    "RESERVED": 41007, "UNAUTHORIZED": 41008, "TURN_CONSUMED": 41009,
}
ALL_CODES = set(ERR.values())
FAILURE_CODES = ALL_CODES - {ERR["RESERVED"]}
INPUT_FIELDS = {
    "run_id", "choice_id", "dialogue_turn_ids", "user_text_evidence",
    "idempotency_key", "client_version", "content_version",
    "affinity_config_version", "step_no",
}
OUTPUT_FIELDS = {
    "code", "step_no", "replayed", "state_json", "flags_set", "branch_ref",
    "level_changes", "affinity_changes", "xp_granted", "achievements", "evidence",
}
EVIDENCE_FIELDS = {"text", "channel", "pattern_id", "agree_text_id"}
STATE_FIELDS = {"level", "affinity", "tick", "prng_state", "flags"}
ON_FAIL_ALLOWED = {"remediation", "defer_flag_no_penalty"}

# 冻结事件 id（契约 §3.1）：choice_id 与 pattern_id 在 ENG 实现里均取事件 id。
CHOICE_BREAD = "boulangerie_pain"
CHOICE_RESIDENCE = "titre_de_sejour"
# 版本跟随冻结源，避免内容层升位（如 P5 1.0.0-p5）误伤判定契约用例。
CV = json.loads(EVENTS_JSON.read_text(encoding="utf-8"))["content_version"]
ACV = json.loads(AFFINITY_JSON.read_text(encoding="utf-8"))["affinity_config_version"]
BREAD_TEXT = "Je voudrais une baguette, s'il vous plaît"
EARLY = "2026-01-01T00:00:00Z"   # run 创建时间（早于所有 turn）
LATE = "2026-12-08T00:00:00Z"    # dialogue_turns 创建时间
CONSENT_TEXT = "Je voudrais te voir. Ça te va ?"   # consent_L2_L3 通过句（golden g12_pos_01）
NPC_AGREE_TEXT = "Oui, ça me va."                    # consent_l2l3_oral_01 池内文本


# ================================================================ 适配层（ENG 落盘后唯一改动点）
_STEP_FN: Callable[..., Any] | None = None
_STEP_ROUTE: str | None = None


def _resp_dict(resp: Any) -> dict[str, Any]:
    """JSONResponse / dict / coroutine 结果统一成出参字典。"""
    body = getattr(resp, "body", None)
    if body is not None:
        return dict(json.loads(body))
    return dict(resp)


def _discover_step() -> None:
    """优先直接调用 ENG 契约服务函数 `vn_step_atomic(payload, uid=1)`；回退 HTTP 路由。"""
    global _STEP_FN, _STEP_ROUTE
    for modname in ("routers.vn", "vn_service", "services.vn"):
        try:
            module = importlib.import_module(modname)
        except Exception:  # noqa: BLE001
            continue
        # 契约签名优先；再兼容旧内部函数。
        fn = getattr(module, "vn_step_atomic", None) or getattr(module, "_vn_step", None)
        if callable(fn):
            _STEP_FN = fn
            return
    try:
        from app import app as fastapi_app
        for route in getattr(fastapi_app, "routes", []):
            path = getattr(route, "path", "") or ""
            if "vn" in path.lower() and "step" in path.lower():
                _STEP_ROUTE = path
                return
    except Exception:  # noqa: BLE001
        pass


_discover_step()
STEP_AVAILABLE = _STEP_FN is not None or _STEP_ROUTE is not None


def call_step(payload: dict[str, Any], uid: int = 1) -> dict[str, Any]:
    if _STEP_FN is not None:
        # 按形参名绑定，兼容 (payload, uid=1) 与 (uid, body) 两种落盘形态。
        params = list(inspect.signature(_STEP_FN).parameters.values())
        names = [p.name for p in params]
        kwargs: dict[str, Any] = {}
        uid_param = next((n for n in ("uid", "user_id", "owner_id") if n in names), None)
        if "payload" in names:
            kwargs["payload"] = payload
            if uid_param:
                kwargs[uid_param] = uid
            return _resp_dict(_STEP_FN(**kwargs))
        # (uid, body) 形态：第一个参数是 uid，第二个是 body。
        return _resp_dict(_STEP_FN(uid, payload))

    if _STEP_ROUTE is not None:
        import auth
        from fastapi.testclient import TestClient
        from app import app as fastapi_app

        token = auth.create_session(uid)
        with TestClient(fastapi_app) as client:
            client.cookies.set("yaya_session", token)
            client.cookies.set("yaya_csrf", "qa-csrf")
            resp = client.post(_STEP_ROUTE, json=payload, headers={"X-CSRF-Token": "qa-csrf"})
        return _resp_dict(resp)
    raise RuntimeError("vn_step_atomic 未落盘：适配层未解析到函数或路由")


# ---------------------------------------------------------------- 测试世界（临时库，主库零污染）
class World:
    """用 ENG 真实建表函数 db.init_db() 建临时库，避免自造 schema 漂移。"""

    def __init__(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp_dir.name) / "vn_test.db"
        import db as db_mod
        self.db = db_mod
        # flaky 隔离：每用例全新临时库 → vn_trace 消费记录天然隔离；
        # _IDEM_CACHE 进程级快照按 (uid, run_id, idem) 键，每用例 clear 防跨例重放污染。
        try:
            import routers.vn as vn_mod
            with vn_mod._CACHE_LOCK:
                vn_mod._IDEM_CACHE.clear()
        except Exception:  # noqa: BLE001 - 缓存结构随实现演进，缺失即跳过
            pass
        self._db_patch = mock.patch.object(db_mod, "get_conn", side_effect=self._connect)
        self._db_patch.start()
        db_mod.init_db()  # DDL + _VN_DDL（vn_runs / vn_trace 全列）
        try:
            import gamify
            gamify.init_tables()  # xp_events（gamify.db === db，同一 patch）
        except Exception:  # noqa: BLE001
            pass
        conn = self._connect()
        conn.executemany(
            "INSERT OR IGNORE INTO users (id, cefr_level) VALUES (?, 'A2')", [(1,), (2,)]
        )
        conn.commit()
        conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        return conn

    def add_turn(self, uid: int, fr: str, scene_id: str = CHOICE_BREAD,
                 role: str = "user", created_at: str = LATE) -> int:
        conn = self._connect()
        cur = conn.execute(
            "INSERT INTO dialogue_turns (user_id, scene_id, role, fr, cn, created_at) "
            "VALUES (?,?,?,?,'',?)", (uid, scene_id, role, fr, created_at),
        )
        tid = int(cur.lastrowid)
        conn.commit()
        conn.close()
        return tid

    def _new_run(self, uid: int, state: dict[str, Any]) -> str:
        run_id = str(uuid.uuid4())
        payload = json.dumps(state, ensure_ascii=False, sort_keys=True)
        conn = self._connect()
        conn.execute(
            "INSERT INTO vn_runs (run_id, user_id, seed, status, step_no, "
            "content_version, affinity_config_version, state_json, created_at, updated_at) "
            "VALUES (?,?,?,'running',0,?,?,?,?,?)",
            (run_id, uid, state.get("seed", 12345), CV, ACV, payload, EARLY, EARLY),
        )
        conn.commit()
        conn.close()
        return run_id

    def _base_state(self, event_id: str = CHOICE_BREAD) -> dict[str, Any]:
        return {
            "level": {}, "affinity": {}, "tick": 0, "prng": 12345, "prng_state": 12345,
            "flags": [], "fired": [], "world": {"cefr": "A2"},
            "scene_event_id": event_id, "choices": [event_id + ":continue"],
            "content_version": CV, "affinity_config_version": ACV,
        }

    def create_run(self, uid: int = 1, event_id: str = CHOICE_BREAD,
                   affinity: dict[str, int] | None = None,
                   level: dict[str, int] | None = None) -> str:
        state = self._base_state(event_id)
        if affinity:
            state["affinity"] = dict(affinity)
        if level:
            state["level"] = dict(level)
        state["seed"] = 12345
        return self._new_run(uid, state)

    def create_consent_run(self, uid: int = 1) -> str:
        """构造 anais 处于 L2 且 projected 跨 L3 的 run，触发 consent_L2_L3 闸。"""
        state = self._base_state(CHOICE_BREAD)
        state["affinity"] = {"anais": 8}   # base_gain 2 × 1.1 → projected 10 ≥ L3(9)
        state["level"] = {"anais": 2}
        state["seed"] = 12345
        run_id = self._new_run(uid, state)
        # NPC 池内同意句（服务端回查用；非 role='user'，不会被当玩家证据提交）
        self.add_turn(uid, NPC_AGREE_TEXT, role="npc")
        return run_id

    def state(self, run_id: str) -> dict[str, Any]:
        conn = self._connect()
        row = conn.execute("SELECT state_json FROM vn_runs WHERE run_id=?", (run_id,)).fetchone()
        conn.close()
        return json.loads(row["state_json"]) if row else {}

    def game_state(self, run_id: str) -> dict[str, Any]:
        """仅取游戏权威字段（tick/affinity/level/flags），排除 step_no 记账噪音。"""
        s = self.state(run_id)
        return {k: s.get(k) for k in ("tick", "affinity", "level", "flags")}

    def trace_count(self, run_id: str) -> int:
        conn = self._connect()
        n = conn.execute("SELECT COUNT(*) FROM vn_trace WHERE run_id=?", (run_id,)).fetchone()[0]
        conn.close()
        return int(n)

    def ok_trace_count(self, run_id: str) -> int:
        conn = self._connect()
        n = conn.execute(
            "SELECT COUNT(*) FROM vn_trace WHERE run_id=? AND status='ok'", (run_id,)
        ).fetchone()[0]
        conn.close()
        return int(n)

    def xp_rows(self, uid: int, source: str | None = None) -> list[sqlite3.Row]:
        conn = self._connect()
        sql = "SELECT * FROM xp_events WHERE user_id=?"
        args: list[Any] = [uid]
        if source is not None:
            sql += " AND source=?"
            args.append(source)
        rows = conn.execute(sql, args).fetchall()
        conn.close()
        return list(rows)

    def close(self) -> None:
        self._db_patch.stop()
        self.tmp_dir.cleanup()


def make_payload(
    run_id: str,
    step_no: int = 1,
    choice_id: str = CHOICE_BREAD,
    turn_ids: list[int] | None = None,
    text: str = BREAD_TEXT,
    channel: str = "speech",
    pattern_id: str = CHOICE_BREAD,
    agree_text_id: str | None = None,
    idem: str = "idem-1",
    cv: str = CV,
    acv: str = ACV,
    **extra: Any,
) -> dict[str, Any]:
    """契约 §2.1 的 9 项入参（extra 专供「伪造数值」注入测试）。"""
    evidence: dict[str, Any] = {"text": text, "channel": channel, "pattern_id": pattern_id}
    if agree_text_id is not None:
        evidence["agree_text_id"] = agree_text_id
    payload: dict[str, Any] = {
        "run_id": run_id, "choice_id": choice_id,
        "dialogue_turn_ids": list(turn_ids or []), "user_text_evidence": evidence,
        "idempotency_key": idem, "client_version": "web-1.0.0",
        "content_version": cv, "affinity_config_version": acv, "step_no": step_no,
    }
    payload.update(extra)
    return payload


# ================================================================ A. 静态契约（无需 ENG 落盘）
class TestContractShape(unittest.TestCase):
    def test_error_codes_exact_values_and_reserved_gap(self):
        expected = {41001: "BAD_CHOICE", 41002: "VERSION_DRIFT", 41003: "NO_EVIDENCE",
                    41004: "SPEECH_FAIL", 41005: "FORBIDDEN", 41006: "CONSENT",
                    41007: "RESERVED", 41008: "UNAUTHORIZED", 41009: "TURN_CONSUMED"}
        for code, name in expected.items():
            self.assertEqual(ERR[name], code)
        self.assertEqual(sorted(ALL_CODES), list(range(41001, 41010)))
        self.assertNotIn(ERR["RESERVED"], FAILURE_CODES)

    def test_contract_md_declares_reserved_41007(self):
        text = CONTRACT_MD.read_text(encoding="utf-8")
        self.assertIn("41007", text)
        self.assertRegex(text, r"41007[^\n]*(保留|不分配)")
        for code in sorted(FAILURE_CODES):
            self.assertIn(str(code), text, f"契约文档缺错误码 {code}")

    def test_no_failure_path_returns_reserved_41007_in_eng_source(self):
        """守护（TASK-0114 指令）：41007 永不分配——ENG 源码不得含 41007 返回。"""
        if not VN_ROUTER_PY.exists():
            self.skipTest("ENG routers/vn.py 未落盘")
        src = VN_ROUTER_PY.read_text(encoding="utf-8")
        returns = re.findall(r"(?:_fail|_err|_StepError)\(\s*41007\b", src)
        self.assertEqual(returns, [],
                         "ENG 源码含 41007 返回，违反『所有失败路径返回值 ∉ {41007}』守护")

    def test_input_output_field_sets(self):
        self.assertEqual(len(INPUT_FIELDS), 9)
        for value in ("affinity", "xp", "achievement", "flag", "level"):
            self.assertNotIn(value, INPUT_FIELDS)
        self.assertEqual(OUTPUT_FIELDS, {
            "code", "step_no", "replayed", "state_json", "flags_set", "branch_ref",
            "level_changes", "affinity_changes", "xp_granted", "achievements", "evidence",
        })

    def test_payload_builder_has_exactly_nine_contract_fields(self):
        self.assertEqual(set(make_payload("r").keys()), INPUT_FIELDS)

    def test_on_fail_enum_has_no_skip_or_pay(self):
        self.assertEqual(set(ON_FAIL_VALUES), ON_FAIL_ALLOWED)
        with AFFINITY_JSON.open(encoding="utf-8") as fh:
            gates = json.load(fh)["consent_gate"]["required_patterns"]
        for gate in gates:
            self.assertIn(gate["on_fail"], ON_FAIL_ALLOWED)

    def test_reserved_codes_forbidden_in_failure_paths(self):
        self.assertEqual(FAILURE_CODES, {41001, 41002, 41003, 41004, 41005, 41006, 41008, 41009})
        self.assertTrue(all(c != 41007 for c in FAILURE_CODES))


# ================================================================ B. RPC 行为（ENG 落盘后运行）
@unittest.skipUnless(STEP_AVAILABLE, "ENG 实现未落盘：vn_step 服务函数/路由均未探测到")
class TestStepAtomic(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.run_id = self.world.create_run()
        self.turn = self.world.add_turn(1, BREAD_TEXT)

    def tearDown(self) -> None:
        self.world.close()

    def _ok(self, payload: dict[str, Any], uid: int = 1) -> dict[str, Any]:
        result = call_step(payload, uid=uid)
        self.assertNotEqual(result.get("code"), ERR["RESERVED"])
        self.assertEqual(result.get("code"), 0, f"期望成功，实际 {result}")
        return result

    def _fail(self, payload: dict[str, Any], code: int, uid: int = 1) -> dict[str, Any]:
        result = call_step(payload, uid=uid)
        self.assertNotEqual(result.get("code"), ERR["RESERVED"])
        self.assertEqual(result.get("code"), code, f"期望 {code}，实际 {result}")
        self.assertIn(result["code"], FAILURE_CODES)
        return result

    # 1. 幂等重放
    def test_idempotent_replay_exact_snapshot(self):
        payload = make_payload(self.run_id, turn_ids=[self.turn])
        first = self._ok(payload)
        traces_after_first = self.world.trace_count(self.run_id)
        state_after_first = self.world.game_state(self.run_id)
        second = call_step(payload)
        self.assertIs(first.get("replayed"), False)
        self.assertEqual(second, {**first, "replayed": True})
        self.assertEqual(second["step_no"], first["step_no"])
        self.assertEqual(self.world.trace_count(self.run_id), traces_after_first)
        self.assertEqual(self.world.game_state(self.run_id), state_after_first)

    # 2. 跳步拒绝
    def test_step_jump_rejected_without_game_state_change(self):
        before = self.world.game_state(self.run_id)
        self._fail(make_payload(self.run_id, step_no=3, turn_ids=[self.turn]), ERR["BAD_CHOICE"])
        self.assertEqual(self.world.game_state(self.run_id), before)

    # 3. 双版本漂移
    def test_version_drift_rejected(self):
        before = self.world.game_state(self.run_id)
        self._fail(make_payload(self.run_id, turn_ids=[self.turn], cv="9.9.9"), ERR["VERSION_DRIFT"])
        self._fail(make_payload(self.run_id, turn_ids=[self.turn], acv="9.9.9"), ERR["VERSION_DRIFT"])
        p = make_payload(self.run_id, turn_ids=[self.turn])
        del p["content_version"]
        self._fail(p, ERR["VERSION_DRIFT"])
        self.assertEqual(self.world.game_state(self.run_id), before)

    def test_missing_doc_flag_needs_affinity_version_bump_regression(self):
        """⑧ flag 升版后未升 affinity_config_version → 41002 回归守卫。"""
        before = self.world.game_state(self.run_id)
        self._fail(make_payload(self.run_id, choice_id=CHOICE_RESIDENCE,
                                turn_ids=[self.turn], acv="0.9.0"), ERR["VERSION_DRIFT"])
        self.assertEqual(self.world.game_state(self.run_id), before)

    # 4. 非法 choice_id
    def test_illegal_choice_id_rejected(self):
        before = self.world.game_state(self.run_id)
        self._fail(make_payload(self.run_id, choice_id="not_in_scene", turn_ids=[self.turn]),
                   ERR["BAD_CHOICE"])
        self.assertEqual(self.world.game_state(self.run_id), before)

    # 5. 前端伪造数值一律忽略并重算
    def test_client_forged_values_ignored_and_recomputed(self):
        forged = make_payload(self.run_id, turn_ids=[self.turn],
                              affinity={"chloe": 999}, xp=9999, achievement=["pain_chaud"],
                              flag=["bought_bread"], level={"chloe": 4})
        result = self._ok(forged)
        state = result["state_json"]
        self.assertTrue(STATE_FIELDS <= set(state.keys()))
        self.assertNotEqual(state["affinity"].get("chloe"), 999)
        self.assertNotEqual(result.get("xp_granted"), 9999)
        self.assertEqual(self.world.state(self.run_id)["affinity"], state["affinity"])

    # 6. 同意池只收 agree_text_id（每个子场景独立 run，避免 step_no 推进污染）
    def test_consent_pool_accepts_only_pooled_id(self):
        # 6a 自由文本（无 agree_text_id）→ FAIL
        r1 = self.world.create_consent_run()
        t1 = self.world.add_turn(1, CONSENT_TEXT)
        self._fail(make_payload(r1, turn_ids=[t1], text=CONSENT_TEXT,
                                pattern_id="consent_L2_L3"), ERR["CONSENT"])
        # 6b 池外 id → FAIL
        r2 = self.world.create_consent_run()
        t2 = self.world.add_turn(1, CONSENT_TEXT)
        self._fail(make_payload(r2, turn_ids=[t2], text=CONSENT_TEXT,
                                pattern_id="consent_L2_L3",
                                agree_text_id="free_text_override"), ERR["CONSENT"])
        # 6c 池内 id → 不得判 41006
        r3 = self.world.create_consent_run()
        t3 = self.world.add_turn(1, CONSENT_TEXT)
        result = call_step(make_payload(r3, turn_ids=[t3], text=CONSENT_TEXT,
                                        pattern_id="consent_L2_L3",
                                        agree_text_id="consent_l2l3_oral_01"))
        self.assertNotEqual(result.get("code"), ERR["CONSENT"])

    # 7. 语言证据必填（红线 1）
    def test_language_evidence_required(self):
        self._fail(make_payload(self.run_id, turn_ids=[]), ERR["NO_EVIDENCE"])
        self._fail(make_payload(self.run_id, turn_ids=[999999]), ERR["TURN_CONSUMED"])

    def test_speech_act_not_passed_is_41004_not_41003(self):
        # evidence.text 必须与 turn.fr 一致，否则先被 text_mismatch(41003) 拦下
        weak = self.world.add_turn(1, "Je vais très bien")
        self._fail(make_payload(self.run_id, turn_ids=[weak],
                                text="Je vais très bien"), ERR["SPEECH_FAIL"])

    # 8. 权威文本回查 + channel 依 choice_id→scene 权威映射
    def test_authoritative_text_lookup_and_channel_mapping(self):
        mismatch = make_payload(self.run_id, turn_ids=[self.turn], text="Je vais très bien")
        self.assertIn(call_step(mismatch)["code"], {ERR["NO_EVIDENCE"], ERR["SPEECH_FAIL"]})
        # 客户端伪造场景字段一律忽略
        forged = make_payload(self.run_id, turn_ids=[self.turn], scene_id="private", channel="text")
        self._ok(forged)

    # 9. 派生 flag 单调只增 + 置位幂等
    def test_derived_flags_monotonic_and_idempotent(self):
        for _ in ("margot_sincere", "yuna_sincere", "ines_tu_shift"):
            before = set(self.world.state(self.run_id).get("flags", []))
            self._ok(make_payload(self.run_id, turn_ids=[self.turn]))
            after = set(self.world.state(self.run_id).get("flags", []))
            self.assertTrue(before <= after, "单次 run 内 flag 只增不减")
        flags = self.world.state(self.run_id)["flags"]
        self.assertEqual(len(flags), len(set(flags)))

    def test_ines_privacy_scope_client_field_ignored(self):
        """客户端场景字段不影响权威求值：两份 payload 仅 scene_id 不同，结果一致。"""
        r1 = self.world.create_run()
        t1 = self.world.add_turn(1, BREAD_TEXT)
        a = call_step(make_payload(r1, turn_ids=[t1], idem="priv-a"))
        r2 = self.world.create_run()
        t2 = self.world.add_turn(1, BREAD_TEXT)
        b = call_step(make_payload(r2, turn_ids=[t2], idem="priv-b", scene_id="private"))
        self.assertNotIn(a["code"], (ERR["RESERVED"],))
        self.assertEqual(a["code"], b["code"], "客户端场景字段不得影响权威判定")

    # 10. RLS：跨 owner → 41008
    def test_cross_owner_access_rejected(self):
        self._fail(make_payload(self.run_id, turn_ids=[self.turn]), ERR["UNAUTHORIZED"], uid=2)

    # 11. turn 已消费 / 跨 run 复用 → 41009
    def test_turn_reuse_across_runs_rejected(self):
        other_run = self.world.create_run(uid=1)
        self._ok(make_payload(self.run_id, turn_ids=[self.turn]))
        self._fail(make_payload(other_run, turn_ids=[self.turn]), ERR["TURN_CONSUMED"])

    def test_all_failure_paths_never_return_41007(self):
        scenarios = [
            (make_payload(self.run_id, step_no=99, turn_ids=[self.turn]), 1),
            (make_payload(self.run_id, turn_ids=[self.turn], cv="bad"), 1),
            (make_payload(self.run_id, turn_ids=[]), 1),
            (make_payload(self.run_id, choice_id="bad", turn_ids=[self.turn]), 1),
            (make_payload(self.run_id, turn_ids=[self.turn]), 2),
        ]
        codes = {call_step(p, uid=uid)["code"] for p, uid in scenarios}
        self.assertNotIn(ERR["RESERVED"], codes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
