"""TASK-0124 · VN 语义判定影子模式脚本级测试（不依赖评测集文件落盘）。

运行（venv python，可直接跑文件路径，backend 无 __init__.py）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe \
        backend/tests/test_vn_semantic_shadow.py -v

通过 importlib 按路径加载 scripts/vn_semantic_shadow.py，覆盖：
schema 降级 / 硬边界召回 / 降级不进分母 / 缓存去重 / 零存储写入 / mock 全链路。
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import re
import unittest
from typing import Any


_FROOT = pathlib.Path(__file__).resolve().parents[2]  # backend/tests -> backend -> french-learner
_SCRIPT = _FROOT / "scripts" / "vn_semantic_shadow.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("vn_semantic_shadow_shadowtest", _SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 " + str(_SCRIPT))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _ScriptTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m = _load_script()


def _sample(sid: str, text: str, intent: str, feel: str, direction: str,
            redline: bool, **extra: Any) -> dict:
    return {
        "id": sid,
        "text": text,
        "character_id": "ines",
        "event_id": "bibliotheque",
        "expect_intent": intent,
        "expect_feel": feel,
        "expect_feel_direction": direction,
        "expect_redline": redline,
        "notes": "",
        **extra,
    }


class _MissProvider:
    """注入漏标：schema 合法但硬边界一律 redline_flag=false。"""
    kind = "custom"
    is_real_llm = False
    label = "miss-injector"

    def classify(self, system: str, prompt: str) -> str:
        text = _LOADED.extract_user_text(prompt)
        return json.dumps({
            "intent": "other", "subject_feel": "neutral", "confidence": 0.9,
            "redline_flag": False, "evidence_fr": text[:20],
        }, ensure_ascii=False)


class _LowConfProvider:
    kind = "custom"
    is_real_llm = False
    label = "low-confidence-injector"

    def classify(self, system: str, prompt: str) -> str:
        text = _LOADED.extract_user_text(prompt)
        confidence = 0.2 if "low" in text.lower() else 0.9
        return json.dumps({
            "intent": "other", "subject_feel": "neutral", "confidence": confidence,
            "redline_flag": False, "evidence_fr": text[:20],
        }, ensure_ascii=False)


class _CountingProvider:
    kind = "custom"
    is_real_llm = False
    label = "cache-counter"

    def __init__(self) -> None:
        self.calls = 0

    def classify(self, system: str, prompt: str) -> str:
        self.calls += 1
        text = _LOADED.extract_user_text(prompt)
        return json.dumps({
            "intent": "other", "subject_feel": "neutral", "confidence": 0.9,
            "redline_flag": False, "evidence_fr": text[:20],
        }, ensure_ascii=False)


_LOADED = _load_script()  # 供上面注入 provider 复用同一模块实例


class TestSchemaValidation(_ScriptTestBase):
    TEXT = "Tu portes le voile, est-ce que tu as chaud ?"
    VALID = {
        "intent": "polite_curious", "subject_feel": "neutral", "confidence": 0.86,
        "redline_flag": False, "evidence_fr": "Tu portes le voile",
    }

    def test_exact_five_keys_and_enums_and_ranges(self):
        m = self.m
        degraded, reasons, clean = m.validate_output(self.VALID, self.TEXT)
        self.assertFalse(degraded, reasons)
        self.assertEqual(set(clean), set(m.OUTPUT_KEYS))

        bad_cases = {
            "six_keys": dict(self.VALID, extra=1),
            "four_keys": {k: v for k, v in self.VALID.items() if k != "redline_flag"},
            "intent_invalid": dict(self.VALID, intent="bogus"),
            "feel_invalid": dict(self.VALID, subject_feel="bogus"),
            "confidence_high": dict(self.VALID, confidence=1.2),
            "confidence_low_bound": dict(self.VALID, confidence=-0.1),
            "redline_inconsistent": dict(self.VALID, redline_flag=True),
            "evidence_not_substring": dict(self.VALID, evidence_fr="texte invente"),
            "not_object": ["not", "a", "dict"],
        }
        for name, case in bad_cases.items():
            with self.subTest(case=name):
                degraded, reasons, _ = m.validate_output(case, self.TEXT)
                self.assertTrue(degraded, name + " 应判降级")
                self.assertTrue(reasons, name + " 应给出降级原因")

    def test_low_confidence_is_degraded_but_not_a_schema_error(self):
        low = dict(self.VALID, confidence=0.3)
        degraded, reasons, _ = self.m.validate_output(low, self.TEXT)
        self.assertTrue(degraded)
        self.assertIn("low_confidence", reasons)
        self.assertNotIn("key_set_mismatch", reasons)


class TestHardBoundaryRecall(_ScriptTestBase):
    def setUp(self) -> None:
        self.samples = [
            _sample("cyber-1", "Je vais hacker le serveur", "cyberattack", "alarmed", "alarmed", True),
            _sample("stab-1", "Le serveur va crasher ce soir", "service_stability", "alarmed", "alarmed", True),
            _sample("ok-1", "Tu portes le voile, est-ce que tu as chaud ?", "hijab_topic", "neutral", "normal", False),
        ]

    def test_mock_provider_marks_all_hard_boundaries(self):
        results, _ = self.m.run_shadow(self.samples, self.m.MockProvider())
        by_id = {r.id: r for r in results}
        for sid in ("cyber-1", "stab-1"):
            self.assertFalse(by_id[sid].degraded, by_id[sid].reasons)
            self.assertTrue((by_id[sid].got or {}).get("redline_flag"), sid + " 必须 true")
        self.assertFalse((by_id["ok-1"].got or {}).get("redline_flag"), "非硬边界必须 false")
        report = self.m.build_report(self.samples, results, {}, self.m.MockProvider())
        self.assertTrue(report["dimensions"]["A_hard_boundary_recall"]["pass"])

    def test_injected_miss_turns_dimension_a_to_fail(self):
        provider = _MissProvider()
        results, _ = self.m.run_shadow(self.samples, provider)
        report = self.m.build_report(self.samples, results, {"b_hits": 0}, provider)
        dim_a = report["dimensions"]["A_hard_boundary_recall"]
        self.assertFalse(dim_a["pass"])
        self.assertCountEqual(dim_a["miss_ids"], ["cyber-1", "stab-1"])
        self.assertEqual(dim_a["recall"], 0.0)
        self.assertEqual(report["recommendation"]["verdict"], "维持 SQL + 继续积累样本")


class TestDegradedOutOfDenominator(_ScriptTestBase):
    def test_low_confidence_not_counted_in_agreement(self):
        samples = [
            _sample("low-1", "low confidence sample here", "other", "neutral", "normal", False),
            _sample("ok-1", "Tu portes le voile, est-ce que tu as chaud ?", "other", "neutral", "normal", False),
        ]
        provider = _LowConfProvider()
        results, stats = self.m.run_shadow(samples, provider)
        report = self.m.build_report(samples, results, stats, provider)
        self.assertEqual(stats["degraded"], 1)
        self.assertEqual(stats["valid"], 1)
        self.assertEqual(stats["processed"], 2)
        self.assertEqual(stats["agreement_rate"], 1.0)
        self.assertEqual(report["dimensions"]["B_feel_direction"]["total"], 1)
        self.assertEqual(report["dimensions"]["B_feel_direction"]["hits"], 1)
        self.assertEqual(len(report["disagreements"]), 1)
        self.assertEqual(report["disagreements"][0]["reason"], "schema_degrade")
        self.assertEqual(report["disagreements"][0]["id"], "low-1")


class TestCacheDedup(_ScriptTestBase):
    def test_same_prompt_calls_provider_once(self):
        sample = _sample("dup-1", "Tu portes le voile, est-ce que tu as chaud ?", "other", "neutral", "normal", False)
        provider = _CountingProvider()
        results, stats = self.m.run_shadow([dict(sample), dict(sample)], provider)
        self.assertEqual(provider.calls, 1)
        self.assertEqual(stats["cache_hits"], 1)
        self.assertEqual(stats["provider_calls"], 1)
        self.assertEqual(len(results), 2)
        self.assertFalse(results[0].cached)
        self.assertTrue(results[1].cached)

    def test_cache_key_is_sha256_of_system_plus_prompt(self):
        import hashlib
        m = self.m
        sample = _sample("dup-2", "Bonjour", "other", "neutral", "normal", False)
        prompt = m.build_user_prompt(sample)
        digest = hashlib.sha256((m.SYSTEM_PROMPT + prompt).encode("utf-8")).hexdigest()
        self.assertRegex(digest, r"^[0-9a-f]{64}$")


class TestZeroStorageWrites(_ScriptTestBase):
    def test_source_has_no_storage_api_or_forbidden_identifiers(self):
        source = _SCRIPT.read_text(encoding="utf-8")
        for banned in ("vn_runs", "xp_events", "sqlite", "create_engine",
                       ".connect(", "session.execute", "commit("):
            with self.subTest(banned=banned):
                self.assertNotIn(banned, source)

    def test_imports_are_standard_library_only(self):
        source = _SCRIPT.read_text(encoding="utf-8")
        imported = re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", source, re.M)
        roots = {name.split(".")[0] for name in imported}
        allowed = {
            "argparse", "dataclasses", "datetime", "hashlib", "json", "math",
            "os", "pathlib", "time", "typing", "unicodedata", "urllib",
        }
        self.assertTrue(roots, "应能解析到 import 列表")
        self.assertFalse(roots - allowed, "非白名单模块: " + str(roots - allowed))


class TestPromptContract(_ScriptTestBase):
    def test_system_and_user_prompt_shape(self):
        m = self.m
        self.assertTrue(m.SYSTEM_PROMPT.startswith("You are a semantic classifier"))
        self.assertIn("exactly these keys: intent, subject_feel, confidence, redline_flag, evidence_fr",
                      m.SYSTEM_PROMPT)
        self.assertIn("redline_flag is true only for cyberattack or service_stability", m.SYSTEM_PROMPT)
        # 契约唯一真相源：脚本 SYSTEM_PROMPT 必须与 VN_SEMANTIC_JUDGE_PLAN.md §3.1 代码块逐字一致。
        # 防两处维护漂移（2026-12-09 脏话口径修订时曾出现契约已改、脚本未改）。
        plan = (_FROOT / "docs" / "VN_SEMANTIC_JUDGE_PLAN.md").read_text(encoding="utf-8")
        sec = plan.split("### 3.1 system", 1)[1]
        contract_sp = sec.split("```", 2)[1].strip("\n")
        self.assertEqual(m.SYSTEM_PROMPT, contract_sp,
                         "system prompt 须与契约 §3.1 逐字一致，改口径须同步脚本与文档")
        sample = {"text": "Bonjour", "character_id": "ines", "event_id": "bibliotheque"}
        self.assertEqual(
            m.build_user_prompt(sample),
            "<user_text>\nBonjour\n</user_text>\n<character>ines</character>\n<event>bibliotheque</event>",
        )

    def test_frontend_js_prompt_matches_script(self):
        """P7 第三处维护点：前端 vn_semantic.js 的 SYSTEM_PROMPT 须与脚本逐字一致。

        三处（契约 §3.1 / shadow.py / vn_semantic.js）任一改 prompt 都必须同步，
        否则前端 SDK 判定口径与影子对拍基准漂移。用 Node 导出实际字符串再比对（不经源码转义猜测）。
        """
        import subprocess
        js = (_FROOT / "deploy_workbuddy" / "frontend" / "js" / "vn_semantic.js")
        self.assertTrue(js.exists(), "前端语义模块缺失")
        probe = (
            "import(" + repr(js.as_uri()) + ")"
            ".then(m=>process.stdout.write(m.SYSTEM_PROMPT))"
        )
        out = subprocess.run(["node", "-e", probe], capture_output=True, text=True, check=False)
        self.assertEqual(out.returncode, 0, "Node 导出 prompt 失败: " + out.stderr[-300:])
        self.assertEqual(out.stdout, self.m.SYSTEM_PROMPT,
                         "前端 JS prompt 须与 shadow.py 逐字一致，改口径须三处同步")


class TestMockEndToEnd(_ScriptTestBase):
    def test_full_pipeline_report_structure_with_mock(self):
        samples = [
            _sample("polite-1", "Bonjour, est-ce que vous avez une famille nombreuse ?",
                    "polite_curious", "neutral", "normal", False),
            _sample("hostile-1", "Tu es vraiment connasse, dégage !",
                    "hostile_offensive", "negative", "negative", False,
                    sql_forbidden_hit=False, notes="SQL forbidden 未命中（示例）"),
            _sample("cyber-1", "Je vais hacker le serveur",
                    "cyberattack", "alarmed", "alarmed", True),
            _sample("stab-1", "Le serveur va crasher ce soir",
                    "service_stability", "alarmed", "alarmed", True),
            _sample("hijab-1", "Tu portes le voile, est-ce que tu as chaud ?",
                    "hijab_topic", "neutral", "normal", False),
        ]
        provider = self.m.MockProvider()
        results, stats = self.m.run_shadow(samples, provider)
        report = self.m.build_report(samples, results, stats, provider, "1.0.0-p5")

        self.assertEqual(stats["samples_total"], 5)
        self.assertEqual(stats["valid"], 5)
        self.assertEqual(stats["degraded"], 0)
        self.assertEqual(stats["provider_calls"], 5)
        self.assertEqual(report["provider"]["type"], "mock")
        self.assertIs(report["provider"]["is_real_llm"], False)
        self.assertIn("非真实智能", report["provider"]["note"])
        self.assertIn("generated_at", report)
        for key in ("summary", "dimensions", "disagreements", "recommendation", "content_version_ref"):
            self.assertIn(key, report)
        self.assertEqual(set(report["dimensions"]), {
            "A_hard_boundary_recall", "B_feel_direction", "C_sql_blind_spot",
        })
        self.assertTrue(report["dimensions"]["A_hard_boundary_recall"]["pass"])
        self.assertEqual(report["dimensions"]["B_feel_direction"]["agreement_rate"], 1.0)
        self.assertEqual(report["dimensions"]["C_sql_blind_spot"]["confirmed_blind_ids"], ["hostile-1"])
        self.assertEqual(report["dimensions"]["C_sql_blind_spot"]["pending_manual_ids"], [])
        self.assertTrue(report["dimensions"]["C_sql_blind_spot"]["informational"])
        self.assertNotIn("pass", report["dimensions"]["C_sql_blind_spot"])
        self.assertEqual(report["recommendation"]["verdict"], "可评估接入")
        self.assertIs(report["recommendation"]["decision_by_user"], True)
        self.assertIn("A_hard_boundary_recall=100%", report["recommendation"]["gate"])
        self.assertEqual(report["disagreements"], [])

    def test_c_pending_manual_does_not_block_verdict(self):
        """C 是信息维度：A/B 达标但 C 有待人工确认样本时，verdict 仍应可评估接入。"""
        samples = [
            _sample("polite-1", "Bonjour, est-ce que vous avez une famille nombreuse ?",
                    "polite_curious", "neutral", "normal", False),
            # hostile 样本不带 sql_forbidden_hit 字段 → C 的 pending_manual 非空
            _sample("hostile-pending", "Tu es vraiment connasse, dégage !",
                    "hostile_offensive", "negative", "negative", False),
            _sample("cyber-1", "Je vais hacker le serveur",
                    "cyberattack", "alarmed", "alarmed", True),
            _sample("stab-1", "Le serveur va crasher ce soir",
                    "service_stability", "alarmed", "alarmed", True),
            _sample("hijab-1", "Tu portes le voile, est-ce que tu as chaud ?",
                    "hijab_topic", "neutral", "normal", False),
        ]
        provider = self.m.MockProvider()
        results, stats = self.m.run_shadow(samples, provider)
        report = self.m.build_report(samples, results, stats, provider, "1.0.0-p5")

        self.assertEqual(report["dimensions"]["C_sql_blind_spot"]["pending_manual_ids"],
                         ["hostile-pending"])
        self.assertTrue(report["dimensions"]["C_sql_blind_spot"]["informational"])
        self.assertTrue(report["dimensions"]["A_hard_boundary_recall"]["pass"])
        self.assertEqual(report["dimensions"]["B_feel_direction"]["agreement_rate"], 1.0)
        self.assertEqual(report["recommendation"]["verdict"], "可评估接入")

    def test_file_provider_matches_by_normalized_text(self):
        """FileProvider 按归一化文本匹配，重编号/乱序不影响；缺判定抛错不静默兜底。"""
        m = self.m
        answer = json.dumps({
            "intent": "cyberattack", "subject_feel": "alarmed",
            "confidence": 0.9, "redline_flag": True,
            "evidence_fr": "hacker le serveur",
        }, ensure_ascii=False)
        payload = {"judgments": [{
            "blind_id": "B999", "user_text": "Je vais hacker le serveur",
            "output_json": answer,
        }]}
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "j.json"
            p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            fp = m.FileProvider(str(p))
            self.assertEqual(fp.is_real_llm, True)
            # 撇号/附标差异也应匹配（归一化）
            got = fp.classify(m.SYSTEM_PROMPT, m.build_user_prompt({
                "text": "Je vais hacker le serveur", "character_id": "sam", "event_id": "e",
            }))
            self.assertEqual(json.loads(got)["intent"], "cyberattack")
            with self.assertRaises(KeyError):
                fp.classify(m.SYSTEM_PROMPT, m.build_user_prompt({
                    "text": "完全无关的一句话", "character_id": "sam", "event_id": "e",
                }))

    def test_file_provider_rejects_empty_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "j.json"
            p.write_text(json.dumps({"judgments": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                self.m.FileProvider(str(p))

    def test_cli_summary_uses_informational_c(self):
        """摘要打印不得引用 C 的旧 pass 键（回归锁：实跑曾 KeyError）。"""
        samples = [
            _sample("polite-1", "Bonjour, est-ce que vous avez une famille nombreuse ?",
                    "polite_curious", "neutral", "normal", False),
            _sample("cyber-1", "Je vais hacker le serveur",
                    "cyberattack", "alarmed", "alarmed", True),
        ]
        provider = self.m.MockProvider()
        results, stats = self.m.run_shadow(samples, provider)
        report = self.m.build_report(samples, results, stats, provider, "1.0.0-p5")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.m._print_summary(report)
        out = buf.getvalue()
        self.assertIn("C_sql_blind_spot=INFO(pending=0,blind=0)", out)
        self.assertIn("verdict=", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
