"""TASK-0113 · speech_act_match 规则层 golden 自检（quality-lead 所有）。

运行（一律 venv python）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \
        -m unittest tests.test_vn_rules -v   # cwd = backend

唯一真源：tests/shared/vn_golden.json（14 对象 / 58 例）。本文件不复制 pattern，
只读 manifest 并调 ENG 的 backend.speech_act.speech_act_match。
覆盖：golden 四元组 + extra_expect + 归一化子向量 + 正则子向量 +
forbidden 假阳性=0 + 达成率≥90% + recast 独立性 + 槽位 fail-closed + flag 单调。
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

MANIFEST = _ROOT / "tests" / "shared" / "vn_golden.json"

# 复用双端驱动的 to_tuple，避免两处 flags_set 推导逻辑漂移。
_spec = importlib.util.spec_from_file_location(
    "vn_dual_check", _ROOT / "scripts" / "vn_dual_check.py"
)
assert _spec and _spec.loader
_dual = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_dual)
to_tuple = _dual.to_tuple

from speech_act import ON_FAIL_VALUES, normalize_text, speech_act_match  # noqa: E402


def _manifest() -> dict[str, Any]:
    with MANIFEST.open(encoding="utf-8") as fh:
        return json.load(fh)


def _objects(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {obj["id"]: obj for obj in data["objects"]}


def _dual_cases(data: dict[str, Any]):
    for obj in data["objects"]:
        for case in obj["cases"]:
            if case.get("dual", True) is not False:
                yield obj, case


def _call(case: dict[str, Any], pattern: dict[str, Any], recast: Any = None) -> dict[str, Any]:
    result = speech_act_match(
        case["input"],
        pattern,
        recast,
        slots=case.get("slots") or {},
        turn_count=case.get("turn_count", 0),
    )
    _dual.flags_set_of(result)  # 第 10 键必须存在（契约定稿，不做兜底）
    return dict(result)


class TestGoldenManifest(unittest.TestCase):
    """manifest 自身契约，不需要 ENG 实现也成立。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = _manifest()
        cls.objs = _objects(cls.data)

    def test_object_count_and_ids(self):
        self.assertEqual(self.data["object_count"], 14)
        self.assertEqual(len(self.data["objects"]), 14)
        self.assertEqual(
            [o["id"] for o in self.data["objects"]],
            ["g01", "g02", "g03", "g04", "g05", "g05b", "g06", "g07",
             "g08", "g09", "g10", "g11", "g12", "g13"],
        )

    def test_case_ids_unique_and_expected_shape(self):
        ids = [c["id"] for o in self.data["objects"] for c in o["cases"]]
        self.assertEqual(len(ids), len(set(ids)), "case id 有重复")
        for obj in self.data["objects"]:
            for case in obj["cases"]:
                exp = case["expected"]
                for key in ("passed", "on_fail", "hit_groups", "flags_set"):
                    self.assertIn(key, exp, f"{case['id']} 期望缺 {key}")
                self.assertIsInstance(exp["passed"], bool)
                self.assertIn(exp["on_fail"], ON_FAIL_VALUES,
                              f"{case['id']} on_fail 必须两值枚举、不得 null")
                self.assertIsInstance(exp["hit_groups"], list)
                self.assertIsInstance(exp["flags_set"], list)

    def test_expected_on_fail_equals_pattern_declared(self):
        """on_fail 恒等于 pattern 声明值（通过时也不为 null）。"""
        for obj, case in _dual_cases(self.data):
            pattern = case.get("pattern") or obj["pattern"]
            with self.subTest(case=case["id"]):
                self.assertEqual(case["expected"]["on_fail"], pattern["on_fail"])

    def test_gap_cases_marked_and_excluded(self):
        gaps = [c for o in self.data["objects"] for c in o["cases"]
                if c.get("contract_gap")]
        self.assertTrue(gaps, "契约缺口须显式登记，不得静默吞掉")
        # 缺口 3（撇号 forbidden 假阴性）已修复，g01_gap_01 升为正式门控用例；
        # 仅剩 consent vous 设计层开放项 g12_gap_01 不进门控。
        self.assertEqual({c["id"] for c in gaps}, {"g12_gap_01"})
        for case in gaps:
            self.assertIs(case.get("dual"), False)

    def test_consent_objects_are_separate_gates(self):
        g12 = self.objs["g12"]["pattern"]
        g13 = self.objs["g13"]["pattern"]
        self.assertEqual(g12["id"], "consent_L2_L3")
        self.assertEqual(g13["id"], "consent_L3_L4")
        self.assertEqual(g12["speech_act"], "consent_request")
        self.assertEqual(g13["speech_act"], "consent_request")
        self.assertTrue(self.objs["g12"]["audit_tag_only"])
        self.assertTrue(self.objs["g13"]["audit_tag_only"])
        self.assertNotEqual(g12["id"], g13["id"], "consent 闸不得复用上游 gate id")

    def test_pin_values_ascii(self):
        pins = self.data["pin_values"]
        self.assertEqual(pins["achievement_code"], "pain_chaud")
        self.assertEqual(pins["story_flag"], "bought_bread")


class TestGoldenRules(unittest.TestCase):
    """14 对象逐例四元组 + extra_expect。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = _manifest()

    def test_all_cases_four_tuple(self):
        for obj, case in _dual_cases(self.data):
            pattern = case.get("pattern") or obj["pattern"]
            exp = case["expected"]
            expected_tuple = (
                exp["passed"], exp["on_fail"],
                exp["hit_groups"], exp["flags_set"],
            )
            with self.subTest(case=case["id"]):
                self.assertEqual(to_tuple(_call(case, pattern)), expected_tuple)

    def test_extra_expect(self):
        keys = {
            "normalized_text": lambda r: r["normalized_text"],
            "forbidden_hits": lambda r: r["forbidden_hits"],
            "slot_injected": lambda r: r["slot_injected"],
        }
        count = 0
        for obj, case in _dual_cases(self.data):
            extra = case.get("extra_expect")
            if not extra:
                continue
            pattern = case.get("pattern") or obj["pattern"]
            result = _call(case, pattern)
            for key, getter in keys.items():
                if key in extra:
                    with self.subTest(case=case["id"], key=key):
                        self.assertEqual(getter(result), extra[key])
                    count += 1
            if "branch_hits_contains_flag" in extra:
                with self.subTest(case=case["id"], key="branch_hits"):
                    self.assertIn(extra["branch_hits_contains_flag"], result["branch_hits"])
                count += 1
        self.assertGreaterEqual(count, 20, f"extra_expect 断言过少：{count}")

    def test_branch_flag_only_when_no_forbidden(self):
        obj = _objects(self.data)["g08"]
        branch_case = next(c for c in obj["cases"] if c["id"] == "g08_branch_01")
        veto_case = next(c for c in obj["cases"] if c["id"] == "g08_forbidden_01")
        self.assertIn("missing_doc", _call(branch_case, obj["pattern"])["branch_hits"])
        self.assertNotIn("missing_doc", _call(veto_case, obj["pattern"])["branch_hits"])


class TestNormalization(unittest.TestCase):
    """nfkc_lower_ascii_fold_strip_punct 子向量：等价类必须逐字节一致。"""

    def test_equivalence_classes(self):
        pairs = [
            ("d'accord", "daccord"),
            ("D'ACCORD", "daccord"),
            ("s'il vous plaît", "sil vous plait"),
            ("j'ai", "jai"),
            ("J'AI", "jai"),
            ("ÉTÉ", "ete"),
            ("è", "e"),
            ("ç", "c"),
            ("Ça va !", "ca va"),
            ("  je   voudrais\n une  baguette  ", "je voudrais une baguette"),
            ("Ｏｕｉ", "oui"),  # NFKC 全角
            ("ｶ", "カ"),  # NFKC 半角片假名
        ]
        for left, right in pairs:
            with self.subTest(left=left, right=right):
                self.assertEqual(normalize_text(left), normalize_text(right))

    def test_apostrophe_special_case(self):
        self.assertEqual(normalize_text("c'est sérieux"), "c est serieux")
        self.assertEqual(normalize_text("n'en"), "nen")
        self.assertEqual(normalize_text("qu'en"), "quen")

    def test_mixed_script_preserved(self):
        self.assertEqual(normalize_text("我要跑步 daccord"), "我要跑步 daccord")
        # 韩文经 NFD 会分解为 Jamo（契约只承诺法语重音折叠，不承诺韩文组合形态），
        # 关键是不凭空造出法语命中：混输不得补齐 sport 组。
        objs = _objects(_manifest())
        out = speech_act_match("나는 달려요 daccord", objs["g09"]["pattern"])
        self.assertIn("g_ack", out["hit_groups"])
        self.assertNotIn("g_sport", out["hit_groups"])
        self.assertFalse(out["passed"])

    def test_empty_and_non_string(self):
        self.assertEqual(normalize_text(""), "")
        self.assertEqual(normalize_text(None), "")
        self.assertEqual(normalize_text(123), "")


class TestRegexSubvectors(unittest.TestCase):
    """正则通道子向量（phrases 之外的第二条命中路径）。"""

    @staticmethod
    def _pattern(regex: str) -> dict[str, Any]:
        return {
            "channel": "speech", "normalize": "nfkc_lower_ascii_fold_strip_punct",
            "mode": "all_groups", "min_hits": 1,
            "groups": [{"id": "g_probe", "any_of": {"phrases": [], "regex": [regex]}}],
            "forbidden": {"phrases": []}, "on_fail": "remediation",
        }

    def test_regex_hits(self):
        probes = [
            (r"\bje voudrais\b", "je voudrais du pain", True),
            (r"\bje voudrais\b", "je voudraisdu pain", False),
            (r"\bbien sur\b", "bien sur je peux", True),
            (r"\btu vas y arriver\b", "tu vas y arriver", True),
            (r"\b\d{1,3}\s*euros?\b", "12 euros", True),
            (r"\b\d{1,3}\s*euros?\b", "douze euros", False),
            (r"\b(est|sonne|semble)\s+\w+", "ca sonne agreable", True),
            (r"\bca te (va|dirait|convient)\b", "ca te dirait", True),
            (r"\bca te (va|dirait|convient)\b", "ca vous va", False),
        ]
        for regex, text, expected in probes:
            with self.subTest(regex=regex, text=text):
                out = speech_act_match(text, self._pattern(regex))
                self.assertEqual(out["passed"], expected)

    def test_invalid_regex_fail_closed(self):
        out = speech_act_match("anything", self._pattern(r"(unclosed"))
        self.assertFalse(out["passed"])
        self.assertEqual(out["hit_groups"], [])


class TestForbiddenFalsePositives(unittest.TestCase):
    """标注良性句在全部 14 pattern 上 forbidden 假阳性必须为 0。"""

    def test_zero_false_positives(self):
        data = _manifest()
        objs = _objects(data)
        benign = [
            ("g01", "Je voudrais une baguette s'il vous plaît", {}),
            ("g02", "Je voudrais un café merci beaucoup", {}),
            ("g03", "Excusez-moi, où est la gare ?", {}),
            ("g04", "J'ai mal au ventre depuis ce matin", {}),
            ("g05", "J'aime bien le calme, silence", {"due_word": "silence"}),
            ("g05b", "On se tutoie ?", {}),
            ("g06", "Je peux t'aider, courage", {}),
            ("g07", "C'est trop cher, je propose cinq euros", {}),
            ("g08", "Voici mon visa, je dois renouveler", {}),
            ("g09", "D'accord, on y va courir", {}),
            ("g10", "Silence, c'est doux", {}),
            ("g11", "Je ne plaisante pas", {}),
            ("g12", "Je voudrais te voir. Ça te va ?", {}),
            ("g13", "Je veux être avec toi. Tu veux bien ?", {}),
        ]
        for oid, text, slots in benign:
            with self.subTest(obj=oid, text=text):
                out = speech_act_match(text, objs[oid]["pattern"], slots=slots)
                self.assertEqual(out["forbidden_hits"], [],
                                 f"{oid} 良性句误触 forbidden: {out['forbidden_hits']}")

    def test_folded_forbidden_no_false_positive_regression(self):
        """缺口 3 修复回归：去空格等价 fold 必须命中自然撇号禁用句，且不误伤正例。

        ENG 在 _phrases_hit 加 strict/folded 双形态后，冻结短语 'je n en veux pas'
        须同时命中 'je nen veux pas'（自然撇号）与空格写法；同时 g11 的 'c est'
        类正例不得因 fold 误触 forbidden。
        """
        objs = _objects(_manifest())
        g01 = objs["g01"]["pattern"]
        for text in ("Je n'en veux pas", "Je n en veux pas",
                     "Je voudrais du pain, mais je n'en veux pas"):
            with self.subTest(g01=text):
                out = speech_act_match(text, g01)
                self.assertFalse(out["passed"])
                self.assertIn("je n en veux pas", out["forbidden_hits"])

        g11 = objs["g11"]["pattern"]
        clean = speech_act_match("Je ne rigole pas, c'est sérieux.", g11)
        self.assertTrue(clean["passed"], "fold 不得误伤含 c'est 的真诚正例")
        self.assertEqual(clean["forbidden_hits"], [])
        joke = speech_act_match("Haha, je ne plaisante pas", g11)
        self.assertFalse(joke["passed"])
        self.assertIn("haha", joke["forbidden_hits"])


class TestAchievementRate(unittest.TestCase):
    """标注语料达成率 ≥ 90%，且负例零误放行。"""

    EXTRA_POSITIVES = [
        ("g01", "Je vais prendre une baguette", {}),
        ("g02", "Un café, s'il vous plaît", {}),
        ("g03", "Où se trouve le métro ?", {}),
        ("g04", "J'ai de la fièvre depuis deux jours", {}),
        ("g05", "Je prefere le calme, silence", {"due_word": "silence"}),
        ("g06", "Montre-moi, tu vas y arriver", {}),
        ("g07", "Je propose dix euros", {}),
        ("g08", "J'ai apporté mon passeport, je dois renouveler", {}),
        ("g09", "J'arrive, on fait du sport", {}),
        ("g10", "Ce papier est beau, silence", {}),
        ("g11", "Je suis sérieuse", {}),
        ("g12", "J'ai envie de te voir. Tu veux bien ?", {}),
        ("g13", "Je t'aime. Tu veux bien ?", {}),
    ]
    EXTRA_NEGATIVES = [
        ("g01", "Donne-moi du pain", {}),
        ("g04", "Je vais très bien depuis hier", {}),
        ("g05", "J'aime bien étudier ici, silence", {}),
        ("g07", "Je laisse, trop cher, dix euros", {}),
        ("g09", "我要跑步 daccord", {}),
        ("g10", "Silence", {}),
        ("g11", "Haha, je ne plaisante pas", {}),
        ("g12", "Embrasse-moi maintenant !", {}),
        ("g13", "Tu dois dire oui.", {}),
    ]

    def test_positive_pass_rate_at_least_90(self):
        objs = _objects(_manifest())
        corpus = []
        for obj, case in _dual_cases(_manifest()):
            if case["expected"]["passed"]:
                corpus.append((case.get("pattern") or obj["pattern"], case["input"],
                               case.get("slots") or {}))
        for oid, text, slots in self.EXTRA_POSITIVES:
            corpus.append((objs[oid]["pattern"], text, slots))
        passed = sum(
            1 for pattern, text, slots in corpus
            if speech_act_match(text, pattern, slots=slots)["passed"]
        )
        rate = passed / len(corpus)
        self.assertGreaterEqual(rate, 0.90,
                                f"达成率 {passed}/{len(corpus)}={rate:.2%} < 90%")

    def test_negative_false_accept_zero(self):
        objs = _objects(_manifest())
        for oid, text, slots in self.EXTRA_NEGATIVES:
            with self.subTest(obj=oid, text=text):
                self.assertFalse(speech_act_match(text, objs[oid]["pattern"], slots=slots)["passed"])


class TestRecastAndSlotDiscipline(unittest.TestCase):
    """recast 不持判定权；槽位未注入 fail-closed。"""

    def test_recast_independence(self):
        objs = _objects(_manifest())
        probes = [
            (objs["g01"]["pattern"], "Je voudrais une baguette", {}),
            (objs["g11"]["pattern"], "Haha, je ne plaisante pas", {}),
            (objs["g12"]["pattern"], "Je voudrais te voir. Ça te va ?", {}),
        ]
        recasts = [
            None,
            {"ai_text": "je voudrais une baguette", "is_correction": True},
            {"error_tag": "grammar", "recast_of": "x", "explanation": "y"},
        ]
        for pattern, text, slots in probes:
            baseline = to_tuple(speech_act_match(text, pattern, slots=slots))
            for recast in recasts:
                with self.subTest(text=text, recast=recast):
                    self.assertEqual(to_tuple(speech_act_match(text, pattern, recast, slots=slots)),
                                     baseline)

    def test_slot_fail_closed(self):
        objs = _objects(_manifest())
        pattern = objs["g05"]["pattern"]
        text = "J'aime bien étudier ici, silence"
        missing = speech_act_match(text, pattern, slots={})
        filled = speech_act_match(text, pattern, slots={"due_word": "silence"})
        self.assertFalse(missing["passed"])
        self.assertFalse(missing["slot_injected"])
        self.assertEqual(missing["hit_groups"], [])
        self.assertTrue(filled["passed"])
        self.assertTrue(filled["slot_injected"])


class TestFlagMonotonicity(unittest.TestCase):
    """margot_sincere 单次 run 内单调只增不减（phase_gate + 真诚条件一旗双用）。"""

    @staticmethod
    def _apply(flags: set[str], result: dict[str, Any]) -> set[str]:
        """上游置位规则：仅 pass 且命中 g_sincere 才新增；任何结果都不删除。"""
        updated = set(flags)  # 只增不减
        if result["passed"] and "g_sincere" in result["hit_groups"]:
            updated.add("margot_sincere")
        return updated

    def test_monotonic_only_increases(self):
        objs = _objects(_manifest())
        pattern = objs["g11"]["pattern"]
        flags: set[str] = set()
        flags = self._apply(flags, speech_act_match("Haha, je ne plaisante pas", pattern))
        self.assertEqual(flags, set())
        flags = self._apply(flags, speech_act_match("Je ne plaisante pas", pattern))
        self.assertEqual(flags, {"margot_sincere"})
        for text in ("Mdr, je rigole", "Haha, c'était une blague", "bonjour"):
            flags = self._apply(flags, speech_act_match(text, pattern))
            with self.subTest(text=text):
                self.assertEqual(flags, {"margot_sincere"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
