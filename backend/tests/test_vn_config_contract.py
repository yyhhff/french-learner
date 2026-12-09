"""TASK-0113 · vn_events.json / vn_affinity.json 配置契约测试（quality-lead 所有）。

运行（一律 venv python）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \
        -m unittest tests.test_vn_config_contract -v   # cwd = backend

只读 ENG 拥有的两份配置（data/input/vn_events.json / vn_affinity.json），断言：
两 JSON schema + 15 id + lucie 零命中 + 双速 inner⟺phase_gate + ASCII gate
+ id 判等不走 folding + whitelist 5 项 + 成就 pain_chaud + flag bought_bread
+ ⑧ forbidden 优先 + consent 双闸/同意池/隐私/渠道 + 15 槽位白名单
+ TASK-0122 P5：15 组 character_lines 纯增量 + Inès 语气/红线（2026-12-09 新口径）。
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parents[1]
_ROOT = _BACKEND.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from speech_act import normalize_text  # noqa: E402  (id folding 反证用)

EVENTS_JSON = _ROOT / "data" / "input" / "vn_events.json"
AFFINITY_JSON = _ROOT / "data" / "input" / "vn_affinity.json"

ASCII_ID = re.compile(r"^[a-z0-9_]+$")
ROMANCEABLE = {"chloe", "anais", "ines", "yuna", "lea", "manon", "margot"}
FUNCTIONAL_NPC = {
    "npc_boulangere", "npc_proprietaire", "npc_guichet", "npc_medecin",
    "npc_vendeur", "npc_libraire", "npc_barista",
}
FLAG_WHITELIST = {"bought_bread", "missing_doc", "margot_sincere", "yuna_sincere", "ines_tu_shift"}
PHASE_KINDS = {"consent_granted", "flag_set", "level_reached", "turn_count"}
PHASE_AT = {"L1toL2", "L2toL3", "L3toL4"}


def _load(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _find_required_utterance(event: dict[str, Any]) -> dict[str, Any] | None:
    """required_utterance 在 text_template 下；递归找，避免绑定 ENG 的嵌套层级。"""
    def walk(value: Any) -> dict[str, Any] | None:
        if isinstance(value, dict):
            if "required_utterance" in value and isinstance(value["required_utterance"], dict):
                return value["required_utterance"]
            for inner in value.values():
                found = walk(inner)
                if found is not None:
                    return found
        elif isinstance(value, list):
            for item in value:
                found = walk(item)
                if found is not None:
                    return found
        return None

    return walk(event)


@unittest.skipUnless(EVENTS_JSON.exists() and AFFINITY_JSON.exists(),
                     "ENG 配置尚未落盘：data/input/vn_{events,affinity}.json")
class TestConfigContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.events = _load(EVENTS_JSON)
        cls.affinity = _load(AFFINITY_JSON)
        cls.events_text = EVENTS_JSON.read_text(encoding="utf-8")
        cls.affinity_text = AFFINITY_JSON.read_text(encoding="utf-8")

    # ---------------- 两 JSON schema ----------------
    def test_events_schema(self):
        for key in ("config_id", "content_version", "normalize", "families_whitelist",
                    "slot_character_whitelist", "events"):
            self.assertIn(key, self.events, f"vn_events.json 缺顶层键 {key}")
        self.assertEqual(self.events["config_id"], "vn_events")
        self.assertIsInstance(self.events["content_version"], str)
        self.assertEqual(self.events["normalize"], "nfkc_lower_ascii_fold_strip_punct")
        self.assertEqual(len(self.events["families_whitelist"]), 8,
                         "family 白名单固定 8 族，新增只在族内加 event")
        self.assertEqual(len(self.events["slot_character_whitelist"]), 15)
        self.assertEqual(len(self.events["events"]), 12, "11 样例 + ⑤b 特例 = 12 事件")
        for event in self.events["events"]:
            for key in ("id", "family", "version", "conditions", "slots", "text_template",
                        "effects", "seed_namespace"):
                self.assertIn(key, event, f"事件 {event.get('id')} 缺 {key}")
            self.assertIn(event["family"], self.events["families_whitelist"])
            pattern = _find_required_utterance(event)
            self.assertIsInstance(pattern, dict, f"事件 {event['id']} 无 required_utterance")
            self.assertEqual(pattern.get("mode"), "all_groups")
            self.assertIn(pattern.get("on_fail"), ("remediation", "defer_flag_no_penalty"))
            self.assertIsInstance(pattern.get("groups"), list)

    def test_affinity_schema(self):
        for key in ("config_id", "affinity_config_version", "romanceable", "friend",
                    "functional_npc", "thresholds", "cefr_gate", "boundary_on_violation",
                    "flag_whitelist", "characters", "consent_gate"):
            self.assertIn(key, self.affinity, f"vn_affinity.json 缺顶层键 {key}")
        self.assertEqual(self.affinity["config_id"], "vn_affinity")
        self.assertIsInstance(self.affinity["affinity_config_version"], str)
        self.assertEqual(self.affinity["boundary_on_violation"],
                         {"affinity_delta": -3, "lock_days": 7})

    # ---------------- 15 id / lucie 零命中 ----------------
    def test_fifteen_ids_and_lucie_absent(self):
        romance = set(self.affinity["romanceable"])
        friend = set(self.affinity["friend"])
        npcs = set(self.affinity["functional_npc"])
        self.assertEqual(romance, ROMANCEABLE)
        self.assertEqual(friend, {"sam"})
        self.assertEqual(npcs, FUNCTIONAL_NPC)
        self.assertEqual(len(romance | friend | npcs), 15, "枚举总数须 15，非注释所写 13")
        self.assertNotIn("sam", romance, "Sam 独立挚友区，非攻略对象")
        self.assertNotIn("lucie", romance | friend | npcs)
        characters = set(self.affinity["characters"])
        self.assertEqual(characters, ROMANCEABLE, "characters 必须 7 个规范 id")

    def test_lucie_zero_hits_in_both_configs(self):
        for label, text in (("events", self.events_text), ("affinity", self.affinity_text)):
            with self.subTest(config=label):
                self.assertEqual(re.findall(r"lucie", text, flags=re.I), [],
                                 f"{label} 出现 lucie 残留")

    def test_lea_and_manon_cross_evidence(self):
        """Léa=快/口语/direct(1.3)；Manon=慢/文字/reserved(0.5)，禁照抄错位块。"""
        lea = self.affinity["characters"]["lea"]
        manon = self.affinity["characters"]["manon"]
        self.assertGreater(lea["advance_mult"], manon["advance_mult"])
        self.assertEqual(lea["consent_channel"], "oral")
        self.assertEqual(manon["consent_channel"], "written")
        self.assertIn("文字", manon.get("boundary_note", ""))
        self.assertNotEqual(lea["advance_mult"], manon["advance_mult"])

    # ---------------- ASCII gate ----------------
    def test_ascii_gate_all_identifiers(self):
        """ASCII gate 作用于 P4 新写的运行时标识（角色/NPC/事件/flag/code）。

        consent_L2_L3 / consent_L3_L4 是 GDD R1.6b 冻结的审计 id，含大写 L，
        逐字沿用不属于 P4 新写标识；见 test_frozen_consent_gate_ids 与 fixtures §7。
        """
        ids = (set(self.affinity["romanceable"]) | set(self.affinity["friend"])
               | set(self.affinity["functional_npc"]) | set(self.affinity["characters"])
               | set(self.affinity["flag_whitelist"]))
        ids |= {e["id"] for e in self.events["events"]}
        ids |= set(self.events["slot_character_whitelist"])
        for char in self.affinity["characters"].values():
            gate = char.get("phase_gate")
            if gate:
                ids.add(gate["flag"])
        for item in sorted(x for x in ids if isinstance(x, str)):
            with self.subTest(id=item):
                self.assertRegex(item, ASCII_ID,
                                 "id/flag/code 必须 ^[a-z0-9_]+$，禁连字符/重音/空格")

    def test_frozen_consent_gate_ids(self):
        """冻结 gate id 含大写 L，是 ASCII gate 的显式例外，不得被改写成小写。"""
        ids = [g["id"] for g in self.affinity["consent_gate"]["required_patterns"]]
        self.assertEqual(ids, ["consent_L2_L3", "consent_L3_L4"])
        for item in ids:
            self.assertRegex(item, r"^consent_L[0-9]_L[0-9]$")
            self.assertNotIn(item.lower(), ids, "冻结 id 大小写敏感，禁 folding 归一")

    def test_id_equality_not_folded(self):
        """ines 与 inès 归一化后相同，但 id 判等必须区分——配置只认 ASCII 键。"""
        self.assertEqual(normalize_text("ines"), normalize_text("inès"))
        self.assertIn("ines", self.affinity["characters"])
        self.assertNotIn("inès", self.affinity["characters"])
        self.assertNotIn("INes", self.affinity["characters"])
        # 7 个角色 id 两两归一化后仍互异（不存在折叠后撞车的两个键）
        folded = [normalize_text(x) for x in self.affinity["characters"]]
        self.assertEqual(len(folded), len(set(folded)))

    # ---------------- 双速 inner ⟺ phase_gate ----------------
    def test_dual_speed_inner_iff_phase_gate(self):
        for cid, char in self.affinity["characters"].items():
            with self.subTest(char=cid):
                inner = char.get("advance_mult_inner")
                gate = char.get("phase_gate")
                self.assertEqual(inner is not None, gate is not None,
                                 "硬约束：advance_mult_inner != null ⟺ phase_gate != null")
                self.assertNotIn("advance_mult_outer", char,
                                 "advance_mult_outer 仅文档别名，禁两键并存")
                self.assertIsInstance(char.get("advance_mult"), (int, float))
                if gate is not None:
                    self.assertIn(gate.get("kind"), PHASE_KINDS)
                    self.assertIn(gate.get("at"), PHASE_AT)
                    self.assertRegex(str(gate.get("flag")), ASCII_ID)
                    self.assertIn(gate["flag"], self.affinity["flag_whitelist"])

    def test_yuna_margot_sincere_flags_registered(self):
        for cid in ("yuna", "margot"):
            gate = self.affinity["characters"][cid]["phase_gate"]
            self.assertEqual(gate["kind"], "flag_set")
            self.assertEqual(gate["at"], "L2toL3")
            self.assertEqual(gate["flag"], f"{cid}_sincere")

    # ---------------- whitelist 5 项 / 拍板值 ----------------
    def test_flag_whitelist_exactly_five(self):
        whitelist = set(self.affinity["flag_whitelist"])
        self.assertEqual(len(whitelist), 5)
        self.assertEqual(whitelist, FLAG_WHITELIST)
        semantics = set(self.affinity["flag_semantics"])
        self.assertTrue(whitelist <= semantics, "每个白名单 flag 须有语义说明")

    def test_pin_achievement_and_flag(self):
        bread = next(e for e in self.events["events"] if e["id"] == "boulangerie_pain")
        self.assertEqual(bread["effects"]["achievement"], "pain_chaud")
        self.assertIn("bought_bread", bread["effects"]["flags_set"])
        self.assertIn("bought_bread", self.affinity["flag_whitelist"])
        self.assertRegex("pain_chaud", ASCII_ID)
        self.assertRegex("bought_bread", ASCII_ID)

    # ---------------- ⑧ forbidden 优先 ----------------
    def test_g08_forbidden_priority_over_branch(self):
        event = next(e for e in self.events["events"] if e["id"] == "titre_de_sejour")
        pattern = _find_required_utterance(event)
        assert pattern is not None
        forbidden = pattern["forbidden"]["phrases"]
        branches = pattern.get("branch_on_match") or []
        self.assertIn("je nai rien", forbidden)
        self.assertNotIn("jai oublie mes papiers a la maison", forbidden,
                         "忘带材料须在 branch_on_match，不得留在 forbidden")
        self.assertTrue(branches, "⑧ 须有 branch_on_match 补件支线")
        self.assertEqual(branches[0]["flag"], "missing_doc")
        self.assertEqual(branches[0]["route"], "supplement_doc")
        self.assertIn("jai oublie mes papiers a la maison", branches[0]["match"]["phrases"])
        self.assertEqual(pattern["on_fail"], "remediation", "on_fail 不得为 missing_doc 新增枚举")

    # ---------------- consent 双闸 / 同意池 / 隐私 / 渠道 ----------------
    def test_consent_two_gates_object_array(self):
        gates = self.affinity["consent_gate"]["required_patterns"]
        self.assertEqual([g.get("id") for g in gates], ["consent_L2_L3", "consent_L3_L4"])
        for gate in gates:
            with self.subTest(gate=gate["id"]):
                self.assertEqual(gate["speech_act"], "consent_request", "仅审计标签")
                self.assertIn(gate["channel"], ("speech", "text"))
                self.assertEqual(gate["min_hits"], 2)
                self.assertEqual([g["id"] for g in gate["groups"]], ["g_intent", "g_request"])
                self.assertEqual(gate["on_fail"], "remediation")
                self.assertNotIn("regex", gate["forbidden"], "forbidden 只留 phrases")

    def test_npc_agreement_pool_pool_only(self):
        pool = self.affinity["consent_gate"]["npc_agreement_pool"]
        self.assertEqual(len(pool), 15)
        ids = [item["text_id"] for item in pool]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("consent_l2l3_oral_01", ids)
        self.assertIn("consent_l3l4_ines_01", ids)
        for item in pool:
            with self.subTest(text_id=item["text_id"]):
                self.assertRegex(item["text_id"], ASCII_ID)
                self.assertIn(item["channel"], ("speech", "text"))
                self.assertIn(item["register"], ("vous", "tu"))
        ines = [item for item in pool if "ines" in item["text_id"]]
        for item in ines:
            self.assertNotIn("恋人", item["text"])
            self.assertNotIn("hijab", item["text"].lower())

    def test_consent_privacy_and_channel_mapping(self):
        privacy = self.affinity["consent_gate"]["privacy_scope_by_character"]
        self.assertEqual(privacy.get("ines"), "private")
        self.assertNotIn("margot", privacy, "Margot 走 phase_gate，不新增 privacy 规则")
        channels = self.affinity["consent_gate"]["channel_by_character"]
        self.assertEqual(channels["manon"], "text")
        for cid in ROMANCEABLE - {"manon"}:
            self.assertEqual(channels[cid], "speech")

    # ---------------- TASK-0122 P5：纯增量 character_lines ----------------
    def test_p5_character_lines_additive_only(self):
        self.assertEqual(self.events["content_version"], "1.0.0-p5")
        allowed_keys = {"intro_fr", "intro_cn", "npc_lines_fr", "npc_lines_cn",
                        "success_line_fr", "fail_line_fr"}
        forbidden_keys = {"required_utterance", "required_pattern_id", "min_hits",
                          "forbidden", "on_fail", "agree_text_id", "flags_set",
                          "affinity", "content_version", "version"}
        combos = 0
        ines_events = []
        for event in self.events["events"]:
            lines = event.get("character_lines") or {}
            for char, block in lines.items():
                self.assertIn(char, ROMANCEABLE, f"未知角色 {char}@{event['id']}")
                self.assertIsInstance(block, dict)
                self.assertEqual(set(block), allowed_keys,
                                 f"片段键须严格 6 项：{event['id']}/{char}")
                self.assertFalse(forbidden_keys & set(block))
                for value in block.values():
                    if isinstance(value, list):
                        self.assertEqual(len(value), 2)
                        self.assertTrue(all(isinstance(x, str) for x in value))
                    else:
                        self.assertIsInstance(value, str)
                if char == "ines":
                    ines_events.append(event["id"])
                combos += 1
        self.assertEqual(combos, 15, "P5 共 15 组事件×角色台词（6 角色 13 组 + Inès 2 组）")
        self.assertEqual(ines_events, ["bibliotheque", "ines_tu_shift"],
                         "Inès 台词只落 L1 vous 期与改口特例；mot_sur_papier 是 Manon 主场，禁写")
        ending = self.events["ending_template"]["character_text"]["ines"]
        self.assertEqual(ending["ending_line_fr"],
                         "Personne d'autre n'a besoin de savoir. Toi et moi, ça suffit.")

    def test_p5_ines_tone_and_redlines(self):
        """2026-12-09 用户裁定：第4点放宽礼貌好奇提问；头巾可作好奇对象但不作物件/奖励。"""
        events = {e["id"]: e for e in self.events["events"]}
        lib = events["bibliotheque"]["character_lines"]["ines"]
        shift = events["ines_tu_shift"]["character_lines"]["ines"]
        lib_text = " ".join(lib["npc_lines_fr"]) + " " + lib["intro_fr"] + " " + lib["fail_line_fr"]
        # L1 改口前：tout/vous 礼貌完整句，无 tu/te/toi/tien 独立词（A3 tu 时序）
        self.assertIn("vous", lib_text.lower())
        for token in ("tu", "te", "toi", "tien"):
            self.assertIsNone(re.search(r"\b" + token + r"\b", lib_text, flags=re.I),
                              f"L1 Inès 台词不得含独立 {token}")
        # 改口特例：她先用 tu，符合 ⑤b 突发改口
        self.assertIn("tu", (" ".join(shift["npc_lines_fr"]) + " " + shift["intro_fr"]).lower())
        # 红线 1：头巾只作可好奇的日常话题，不作奖励/解锁/移除（全 Inès 文本禁 unlock/remove/reward 语义）
        ines_all = json.dumps([lib, shift], ensure_ascii=False).lower()
        for banned in ("unlock", "reward", "retirer", "enlever", "dévoiler", "dévoile"):
            self.assertNotIn(banned, ines_all, f"Inès 台词触碰头巾物件化红线：{banned}")
        # 冻结红线 7：结局句逐字不变
        self.assertEqual(
            self.events["ending_template"]["character_text"]["ines"]["ending_line_fr"],
            "Personne d'autre n'a besoin de savoir. Toi et moi, ça suffit.")

    def test_p5_three_copies_identical(self):
        import hashlib
        paths = [
            EVENTS_JSON,
            _ROOT / "deploy_workbuddy" / "data" / "input" / "vn_events.json",
            _ROOT / "deploy_workbuddy_cloud" / "data" / "input" / "vn_events.json",
        ]
        digests = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        self.assertEqual(len(set(digests)), 1, "vn_events.json 三副本必须逐字节同源")


if __name__ == "__main__":
    unittest.main(verbosity=2)
