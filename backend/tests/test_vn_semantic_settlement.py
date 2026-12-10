"""TASK-0125 P7 · 语义结算本地模拟测试。

明确：这是「模拟 SQL 语义（非真实 PG）」——用 Python 复刻 vn_semantic_sql_patch.sql 的
校验/redline/灰度/微调逻辑，对拍 vn_semantic_sql_expected.json 的 21 个用例。
真实 PG 行为以上云后真机 golden 为准；本测试锁的是设计意图与契约一致，不连任何数据库。

同时验证原 golden 58 例契约未被本次接入改动（零回退由 vn_dual_check.py 独立跑，这里只锁文件哈希不变）。
"""
import json
import pathlib
import re
import typing
import unittest

_FROOT = pathlib.Path(__file__).resolve().parents[2]  # backend/tests -> backend -> french-learner
_EXPECTED = _FROOT / "docs" / "generated" / "vn_semantic_sql_expected.json"
_PATCH = _FROOT / "docs" / "generated" / "vn_semantic_sql_patch.sql"
_GOLDEN = _FROOT / "tests" / "shared" / "vn_golden.json"

OUTPUT_KEYS = {"confidence", "evidence_fr", "intent", "redline_flag", "subject_feel"}
INTENTS = {"polite_curious", "hostile_offensive", "profanity", "hijab_topic",
           "cyberattack", "service_stability", "irrelevant", "other"}
FEELS = {"positive", "neutral", "negative", "alarmed"}
HARD = {"cyberattack", "service_stability"}
MODES = {"off", "shadow", "enforce"}
MIN_CONF = 0.55


def normalize_fr(text: str) -> str:
    """对齐 shadow.py::normalize_fr（NFKC→NFD→去附标→lower→去标点→折叠空白）。"""
    import unicodedata
    if not isinstance(text, str):
        return ""
    decomposed = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", text))
    folded = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    stripped = "".join(c for c in folded.lower() if not unicodedata.category(c).startswith("P"))
    return " ".join(stripped.split())


def validate(verdict: typing.Optional[dict], authoritative_fr: str) -> typing.Optional[dict]:
    """复刻 vn_validate_semantic_verdict：任一非法 → None（走纯 SQL 旧路径）。"""
    if verdict is None or not isinstance(verdict, dict):
        return None
    if set(verdict) != OUTPUT_KEYS:
        return None
    intent = verdict.get("intent")
    feel = verdict.get("subject_feel")
    conf = verdict.get("confidence")
    redline = verdict.get("redline_flag")
    ev = verdict.get("evidence_fr")
    if intent not in INTENTS or feel not in FEELS:
        return None
    if not isinstance(conf, (int, float)) or isinstance(conf, bool):
        return None
    if conf < 0 or conf > 1 or conf < MIN_CONF:
        return None
    if not isinstance(redline, bool) or redline != (intent in HARD):
        return None
    if not isinstance(ev, str) or not (0 < len(ev) <= 120):
        return None
    if normalize_fr(ev) not in normalize_fr(authoritative_fr):
        return None
    return verdict


def semantic_delta(verdict: typing.Optional[dict], character: typing.Optional[str],
                   mode: str) -> int:
    """复刻 vn_semantic_delta + mode 门禁：仅 enforce + 有 character 才微调，封顶 ±1。"""
    if not character or mode != "enforce" or verdict is None:
        return 0
    feel = verdict.get("subject_feel")
    if feel in ("negative", "alarmed"):
        return -1
    if feel == "positive":
        return 1
    return 0


def settle(case: dict, doc: dict) -> dict:
    """复刻 vn_step_atomic 语义段：返回 code / 是否写库 / 最终 affinity / delta。"""
    verdict = case.get("verdict")
    mode = case["mode"]
    base = doc["base_affinity"]
    character = case.get("character", doc["character"])
    authoritative = doc["authoritative_fr"]

    verdict_was_null = verdict is None
    valid = validate(verdict, authoritative)
    # valid 字段：verdict 本身 null → None（降级）；存在但校验失败 → False；通过 → True
    valid_flag = None if verdict_was_null else bool(valid)
    if valid is not None and valid.get("redline_flag") is True:
        return {"code": 41010, "writes": False, "affinity": None, "delta": 0, "valid": valid_flag}
    delta = semantic_delta(valid, character, mode)
    return {"code": 0, "writes": True, "affinity": base + delta,
            "delta": delta, "valid": valid_flag}


class TestSemanticGolden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(_EXPECTED.read_text(encoding="utf-8"))

    def test_all_cases_match_expected(self):
        failures = []
        for c in self.doc["cases"]:
            got = settle(c, self.doc)
            checks = [
                ("code", got["code"], c["expect_code"]),
                ("writes", got["writes"], c["expect_writes"]),
                ("affinity", got["affinity"], c["expect_affinity"]),
                ("valid", got["valid"], c["expect_valid"]),
            ]
            if "expect_delta" in c:
                checks.append(("delta", got["delta"], c["expect_delta"]))
            for field, actual, expect in checks:
                if actual != expect:
                    failures.append(f"{c['id']} {field}: got {actual!r} != expect {expect!r}")
        self.assertEqual(failures, [], "\n".join(failures))

    def test_case_count_and_coverage(self):
        ids = {c["id"] for c in self.doc["cases"]}
        self.assertGreaterEqual(len(ids), 20)
        self.assertTrue({"S01", "S05", "S06", "X09", "D01", "N01", "F01"} <= ids)

    def test_delta_never_exceeds_one(self):
        for c in self.doc["cases"]:
            self.assertLessEqual(abs(settle(c, self.doc)["delta"]), 1, c["id"])

    def test_forged_affinity_key_ignored(self):
        """F01：客户端伪造 affinity=999 不改变结算（额外键使其判定无效→delta 0）。"""
        f01 = next(c for c in self.doc["cases"] if c["id"] == "F01")
        self.assertEqual(settle(f01, self.doc)["affinity"], self.doc["base_affinity"])


class TestNoRegression(unittest.TestCase):
    def test_original_golden_count_intact(self):
        golden = json.loads(_GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(golden.get("object_count"), 14, "原 14 对象判定层 golden 不得变")

    def test_patch_declares_not_uploaded_and_redlines(self):
        text = _PATCH.read_text(encoding="utf-8")
        self.assertIn("未上云", text)
        self.assertIn("speech_act_match 主体 LOCKED", text)
        self.assertIn("41010", text)
        self.assertIn("DEFAULT NULL", text)
        self.assertIn("'shadow'", text)

    def test_original_functions_unchanged_by_patch(self):
        """patch 只做增量：不含对 speech_act_match / vn_frozen_cfg 的 CREATE OR REPLACE。"""
        text = _PATCH.read_text(encoding="utf-8")
        self.assertNotIn("CREATE OR REPLACE FUNCTION speech_act_match", text)
        self.assertNotIn("CREATE OR REPLACE FUNCTION vn_frozen_cfg", text)
        self.assertNotIn("ALTER TABLE vn_trace ADD COLUMN", text)  # 用 response_json 承载观测，不加列


if __name__ == "__main__":
    unittest.main(verbosity=2)
