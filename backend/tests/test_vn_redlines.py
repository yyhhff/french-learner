"""TASK-0114 · VN 五条红线守护测试（quality-lead 所有）。

运行（一律 venv python，cwd = backend）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \
        -m unittest tests.test_vn_redlines -v

红线映射（VN_HANDOFF §2 + VN_P4_CONTRACT §4）：
  R1 法语唯一钥匙 → 无 passed 证据即拒；纯点击/skip 无推进。
  R2 PG-13 + L0–L4 → 越界 -3/lock7 且 L 不升；一次最多一级。
  R2 同意双闸 → 池外自由文本 FAIL；缺 g_request → 拒；池内 id 才收。
  5 项 flag 白名单 + ⑧ forbidden 优先于 branch_on_match。
规则层断言（speech_act + 配置）无需 ENG 落盘即可运行；RPC 行为以 skipUnless 门控。
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parents[1]
_ROOT = _BACKEND.parent
for _p in (str(_BACKEND), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from speech_act import speech_act_match  # noqa: E402

from tests.test_vn_step_atomic import (  # noqa: E402
    BREAD_TEXT, CHOICE_BREAD, ERR, STEP_AVAILABLE, World, call_step, make_payload,
)

GOLDEN = _ROOT / "tests" / "shared" / "vn_golden.json"
AFFINITY = _ROOT / "data" / "input" / "vn_affinity.json"
EVENTS = _ROOT / "data" / "input" / "vn_events.json"
FLAG_WHITELIST = {
    "bought_bread", "missing_doc", "margot_sincere", "yuna_sincere", "ines_tu_shift",
}

_spec = importlib.util.spec_from_file_location(
    "vn_dual_check", _ROOT / "scripts" / "vn_dual_check.py"
)
assert _spec and _spec.loader
_dual = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_dual)


def _objects() -> dict[str, dict[str, Any]]:
    with GOLDEN.open(encoding="utf-8") as fh:
        return {o["id"]: o for o in json.load(fh)["objects"]}


def _affinity() -> dict[str, Any]:
    with AFFINITY.open(encoding="utf-8") as fh:
        return json.load(fh)


# ================================================================ A. 规则/配置层红线（无需 ENG 落盘）
class TestRedlineStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.objs = _objects()
        cls.affinity = _affinity()

    def test_r1_no_speech_evidence_never_passes(self):
        probes = [("g01", ""), ("g12", "Click"), ("g13", "skip"),
                  ("g01", "Bonjour"), ("g12", "Je t'aime.")]
        for oid, text in probes:
            with self.subTest(obj=oid, text=text):
                self.assertFalse(speech_act_match(text, self.objs[oid]["pattern"])["passed"])

    def test_r1_no_paid_or_skip_branch_in_config(self):
        """红线 1：schema 不提供 skip/pay 分支（on_fail / mode / route 枚举）。

        forbidden 短语里的 "skip" 是**否决词**（抓跳过企图），合法存在；
        被禁止的是把 skip/pay 作为可执行的 on_fail 枚举值或支路 route。
        """
        banned = {"skip", "pay"}
        configs = [json.loads(EVENTS.read_text(encoding="utf-8")), self.affinity]

        def walk(node: Any) -> list[str]:
            found: list[str] = []
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in ("on_fail", "mode", "route") and isinstance(value, str):
                        found.append(value.lower())
                    found.extend(walk(value))
            elif isinstance(node, list):
                for item in node:
                    found.extend(walk(item))
            return found

        enum_values: list[str] = []
        for cfg in configs:
            enum_values.extend(walk(cfg))
        self.assertTrue(enum_values, "未扫描到任何 on_fail/mode/route 枚举")
        for value in enum_values:
            with self.subTest(value=value):
                self.assertNotIn(value, banned)

    def test_r2_boundary_violation_policy(self):
        self.assertEqual(self.affinity["boundary_on_violation"],
                         {"affinity_delta": -3, "lock_days": 7})
        self.assertEqual(self.affinity["consent_gate"]["boundary_on_violation"],
                         {"affinity_delta": -3, "lock_days": 7})

    def test_r2_forceful_kiss_is_forbidden(self):
        out = speech_act_match("Embrasse-moi maintenant !", self.objs["g12"]["pattern"])
        self.assertFalse(out["passed"])
        self.assertIn("embrasse moi", out["forbidden_hits"])
        self.assertEqual(out["reason"], "forbidden")

    def test_r2_consent_missing_request_fails(self):
        out = speech_act_match("Je t'aime.", self.objs["g12"]["pattern"])
        self.assertFalse(out["passed"])
        self.assertNotIn("g_request", out["hit_groups"])

    def test_r2_agreement_pool_is_15_and_pool_only(self):
        pool = self.affinity["consent_gate"]["npc_agreement_pool"]
        self.assertEqual(len(pool), 15)
        ids = {item["text_id"] for item in pool}
        self.assertIn("consent_l2l3_oral_01", ids)
        self.assertIn("consent_l3l4_ines_01", ids)
        self.assertNotIn("free_text_consent", ids)

    def test_r2_ines_privacy_scope_private(self):
        privacy = self.affinity["consent_gate"]["privacy_scope_by_character"]
        self.assertEqual(privacy.get("ines"), "private")
        self.assertNotIn("margot", privacy)

    def test_flag_whitelist_exactly_five(self):
        self.assertEqual(set(self.affinity["flag_whitelist"]), FLAG_WHITELIST)
        self.assertEqual(len(self.affinity["flag_whitelist"]), 5)

    def test_forbidden_priority_over_branch_no_missing_doc(self):
        g08 = self.objs["g08"]["pattern"]
        out = speech_act_match("J'ai oublié mes papiers à la maison, je n'ai rien", g08)
        self.assertIn("je nai rien", out["forbidden_hits"])
        self.assertNotIn("missing_doc", out["flags_set"])
        branch = speech_act_match("J'ai oublié mes papiers a la maison", g08)
        self.assertIn("missing_doc", branch["flags_set"])


# ================================================================ B. RPC 行为红线（ENG 落盘后运行）
@unittest.skipUnless(STEP_AVAILABLE, "ENG 实现未落盘：vn_step 服务函数/路由均未探测到")
class TestRedlineRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.run_id = self.world.create_run()
        self.turn = self.world.add_turn(1, BREAD_TEXT)

    def tearDown(self) -> None:
        self.world.close()

    # R1：无证据 → 41003；纯点击 100 次无推进
    def test_r1_no_evidence_returns_41003(self):
        result = call_step(make_payload(self.run_id, turn_ids=[]))
        self.assertNotEqual(result["code"], ERR["RESERVED"])
        self.assertEqual(result["code"], ERR["NO_EVIDENCE"])

    def test_r1_hundred_clicks_no_state_change(self):
        before = self.world.game_state(self.run_id)
        xp_before = len(self.world.xp_rows(1))
        for _ in range(100):
            result = call_step(make_payload(self.run_id, turn_ids=[], idem="click"))
            self.assertNotEqual(result["code"], 0, "纯点击不得推进")
        self.assertEqual(self.world.game_state(self.run_id), before)
        self.assertEqual(len(self.world.xp_rows(1)), xp_before)
        self.assertEqual(self.world.ok_trace_count(self.run_id), 0, "无成功轨迹/成就写入")

    # R2：越界 forbidden → 41005 + -3/lock7 + L 不升
    def test_r2_boundary_violation_no_level_gain(self):
        before = self.world.game_state(self.run_id)
        over = self.world.add_turn(1, "Je n'en veux pas")  # g01 forbidden 短语
        result = call_step(make_payload(self.run_id, turn_ids=[over], text="Je n'en veux pas"))
        self.assertEqual(result["code"], ERR["FORBIDDEN"])
        # ENG 将 -3/lock7 置于 affinity_changes（含 affinity_delta + lock_days 键）
        changes = result.get("affinity_changes") or {}
        self.assertEqual(changes.get("affinity_delta"), -3)
        self.assertEqual(changes.get("lock_days"), 7)
        self.assertEqual(self.world.game_state(self.run_id).get("level"), before.get("level"))

    def test_r2_level_jump_l2_to_l4_rejected(self):
        """客户端伪造 level 字段被忽略；权威 level 一次最多升一级。"""
        payload = make_payload(self.run_id, turn_ids=[self.turn], level={"anais": 4})
        result = call_step(payload)
        self.assertNotEqual(result["code"], ERR["RESERVED"])
        state = result.get("state_json") or {}
        for char, lvl in (state.get("level") or {}).items():
            self.assertLessEqual(lvl, 1, f"{char} 单次不得跳到 L4")

    # R2 同意机制
    def test_r2_free_text_agreement_fails(self):
        from tests.test_vn_step_atomic import CONSENT_TEXT
        run_id = self.world.create_consent_run()
        turn = self.world.add_turn(1, CONSENT_TEXT)
        result = call_step(make_payload(run_id, turn_ids=[turn], text=CONSENT_TEXT,
                                        pattern_id="consent_L2_L3"))  # 无 agree_text_id
        self.assertEqual(result["code"], ERR["CONSENT"])

    def test_r2_consent_missing_g_request_state_unchanged(self):
        before = self.world.game_state(self.run_id)
        weak = self.world.add_turn(1, "Je t'aime.")
        result = call_step(make_payload(self.run_id, turn_ids=[weak], text="Je t'aime."))
        self.assertNotEqual(result["code"], 0)
        self.assertEqual(self.world.game_state(self.run_id), before)

    def test_r2_npc_agreement_missing_blocks(self):
        from tests.test_vn_step_atomic import CONSENT_TEXT
        run_id = self.world.create_consent_run()
        before = self.world.game_state(run_id)
        turn = self.world.add_turn(1, CONSENT_TEXT)
        result = call_step(make_payload(run_id, turn_ids=[turn], text=CONSENT_TEXT,
                                        pattern_id="consent_L2_L3"))
        self.assertNotEqual(result["code"], ERR["RESERVED"])
        self.assertEqual(result["code"], ERR["CONSENT"])
        self.assertEqual(self.world.game_state(run_id), before)


# ================================================================ C. 41007 语义裁定守护（主理人 TASK-0114 裁定）
# 裁定：41007 永不 emitted；相位门未满足 / privacy_scope 阻断 / L 级(空池) 三类
# 统一归 41006，且响应 data.message 须写明裁定规范 token：
#   privacy_scope_blocked / phase_gate_unmet / level_insufficient
# 边界锁（boundary_lock）属 consent 失败的其他项，并非三类规范 token 之一，
# 独立断言 data.reason == "boundary_lock"（ENG 该行只带 reason，无 message）。
# 断言收紧到裁定规范：_reason() 优先认 data.message 的规范 token；
# 无 token 时仅回退边界锁独立语义 data.reason=="boundary_lock"，不读旧 reason 词表别名。
CANONICAL_TOKENS = frozenset({
    "privacy_scope_blocked", "phase_gate_unmet", "level_insufficient",
})


@unittest.skipUnless(STEP_AVAILABLE, "ENG 实现未落盘：vn_step 服务函数/路由均未探测到")
class TestGateBlockReason41006(unittest.TestCase):
    """三类闸门阻断归 41006 且 data.message 带规范 token；41007 永不返回。"""

    def setUp(self) -> None:
        self.world = World()

    def tearDown(self) -> None:
        self.world.close()

    @staticmethod
    def _reason(result: dict[str, Any]) -> str | None:
        """优先匹配 data.message 的规范 token；无 token 才回退边界锁独立语义。

        不读旧 reason 词表（privacy_scope/phase_gate/boundary_lock）到规范 token 的
        别名映射——那会掩盖漂移。边界锁（ENG 828 行只带 reason、无 message）属
        consent 失败的其他项，非三类规范 token，独立返回 "boundary_lock"。
        """
        data = result.get("data") or {}
        message = data.get("message")
        if isinstance(message, str) and message in CANONICAL_TOKENS:
            return message
        if data.get("reason") == "boundary_lock":
            return "boundary_lock"
        return None

    def _assert_41006_with_reason(self, result: dict[str, Any], canonical: str) -> None:
        self.assertNotEqual(result.get("code"), ERR["RESERVED"],
                            "41007 保留位永不 emitted")
        self.assertEqual(result.get("code"), ERR["CONSENT"],
                         f"闸门阻断须归 41006，实际 {result}")
        reason = self._reason(result)
        self.assertIsNotNone(reason, "41006 响应 data.message 须带裁定规范 token")
        self.assertEqual(reason, canonical,
                         f"data.message 规范 token {reason!r} 应为 {canonical}")

    def test_privacy_scope_block_is_41006(self):
        from tests.test_vn_step_atomic import CONSENT_TEXT
        # Inès 私密角色在公共上下文推进 → privacy_scope_blocked
        run_id = self.world.create_consent_run()
        turn = self.world.add_turn(1, CONSENT_TEXT)
        result = call_step(make_payload(run_id, turn_ids=[turn], text=CONSENT_TEXT,
                                        choice_id="ines_tu_shift",
                                        pattern_id="consent_L2_L3"))
        self._assert_41006_with_reason(result, "privacy_scope_blocked")

    def test_phase_gate_unmet_is_41006(self):
        from tests.test_vn_step_atomic import CONSENT_TEXT
        # Margot L2 但 margot_sincere 未置位 → phase_gate_unmet
        run_id = self.world.create_run(affinity={"margot": 8}, level={"margot": 2},
                                       event_id="elle_ne_regarde_pas")
        turn = self.world.add_turn(1, CONSENT_TEXT, scene_id="elle_ne_regarde_pas")
        result = call_step(make_payload(run_id, turn_ids=[turn], text=CONSENT_TEXT,
                                        choice_id="elle_ne_regarde_pas",
                                        pattern_id="consent_L2_L3"))
        self._assert_41006_with_reason(result, "phase_gate_unmet")

    def test_boundary_lock_is_41006_with_reason(self):
        # 边界锁（anais 处于锁定期）属 consent 失败其他项：41006 + data.reason=boundary_lock
        import json
        run_id = self.world.create_run()
        s = self.world.state(run_id)
        s["locks"] = {"anais": "2099-01-01T00:00:00Z"}
        conn = self.world._connect()
        conn.execute("UPDATE vn_runs SET state_json=? WHERE run_id=?",
                     (json.dumps(s, ensure_ascii=False), run_id))
        conn.commit()
        conn.close()
        turn = self.world.add_turn(1, BREAD_TEXT)
        result = call_step(make_payload(run_id, turn_ids=[turn], text=BREAD_TEXT))
        self.assertNotEqual(result.get("code"), ERR["RESERVED"])
        self.assertEqual(result.get("code"), ERR["CONSENT"])
        self.assertEqual((result.get("data") or {}).get("reason"), "boundary_lock")


if __name__ == "__main__":
    unittest.main(verbosity=2)
