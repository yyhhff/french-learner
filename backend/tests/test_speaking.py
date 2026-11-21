"""TASK-0080 v4.0 口语四维体检单测：四维纯函数 + report 端点 + 快照往返。

运行：cd backend && python -X utf8 -m unittest tests.test_speaking -v
合并回归：python -X utf8 -m unittest discover -s tests -t . -p "test_*.py" -v

边界说明：
- 纯函数直测：不落库、不触网、零 GLM（体检报告是纯数据聚合）。
- 端点用 TestClient + 临时 SQLite（setUpClass 把 db.DB_PATH 指到 tempfile 目录，
  app 的启动建表/seed 序列全部跑在临时库上）；worktree 无真实 yaya.db，主库零污染。
- 数值断言基于 docs/SPEAKING_B1_CRITERIA.md 的判据口径，阈值改动需连用例一起评审。
"""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import db  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from routers.speaking import (  # noqa: E402
    _classify_sentence,
    accuracy_from_recasts,
    build_report,
    cefr_ref_from_score,
    complexity_from_turns,
    engagement_from_turns,
    fluency_from_timings,
)

PENDING = "数据积累中"


def _turn(fr: str, created_at: str | None = None, scene_id: str = "cafe") -> dict:
    return {"scene_id": scene_id, "fr": fr, "created_at": created_at}


def _w(word: str, start: float, end: float) -> dict:
    return {"word": word, "start": start, "end": end}


def _words_comfortable(n: int = 8) -> list[dict]:
    """舒适语速语流：词距 0.5s、词长 0.4s → wpm≈123、无停顿（gap 0.1 < 0.35）。"""
    return [_w(f"w{i}", i * 0.5, i * 0.5 + 0.4) for i in range(n)]


# ---------------------------------------------------------------- 流利度


class TestFluency(unittest.TestCase):
    """流利度：词级时间戳 → 语速/停顿；无数据诚实降级。"""

    def test_empty_degrades(self):
        dim = fluency_from_timings([])
        self.assertIsNone(dim["score"])
        self.assertEqual(dim["status"], PENDING)
        self.assertEqual(dim["metrics"]["records"], 0)
        self.assertEqual(dim["practice_footprint"], {})

    def test_comfortable_full_score(self):
        dim = fluency_from_timings([_words_comfortable()])
        self.assertEqual(dim["status"], "ok")
        self.assertEqual(dim["score"], 100)
        self.assertEqual(dim["metrics"]["mean_wpm"], 123.1)  # 60*8/3.9s
        self.assertEqual(dim["metrics"]["pause_histogram"]["0"], 1)

    def test_slow_with_pauses_penalised(self):
        # 6 词摊 10.4s（wpm≈34.6 → 语速扣 18）+ 4 次停顿（扣 40 封顶）→ 42
        rec = [_w("a", 0, 0.4), _w("b", 5, 5.4), _w("c", 6, 6.4),
               _w("d", 8, 8.4), _w("e", 9.5, 9.9), _w("f", 10, 10.4)]
        dim = fluency_from_timings([rec])
        self.assertEqual(dim["score"], 42)
        self.assertEqual(dim["metrics"]["pause_histogram"]["3-5"], 1)  # 4 次 → 3-5 桶

    def test_pause_gap_boundary_buckets(self):
        # gap 0.3s（< 0.5）不计停顿、gap 0.4s（< 0.5）也不计、gap 0.55s（> 0.5）计一次
        # TASK-0085 阈值校准：0.35→0.5（容忍 TTS 呼吸间隙），口径与 pron_coach 一致
        rec = [_w("a", 0, 0.4), _w("b", 0.95, 1.3), _w("c", 1.5, 1.9)]
        dim = fluency_from_timings([rec])
        self.assertEqual(dim["metrics"]["pause_histogram"]["1-2"], 1)  # gap=0.55（0.95−0.4）计 1 次；gap=0.2 不计
        self.assertEqual(dim["score"], 88)  # wpm≈94.7 在舒适带（新上界 260），仅扣 1 次停顿

    def test_malformed_rows_tolerated(self):
        dim = fluency_from_timings([[{"word": "a"}], [{"start": "x", "end": 1}],
                                    _words_comfortable(2)])
        self.assertEqual(dim["status"], "ok")
        self.assertEqual(dim["metrics"]["records"], 1)  # 只有合法记录参与

    def test_all_malformed_degrades(self):
        dim = fluency_from_timings([[{"word": "a"}], [{"start": 1, "end": 0.5}]])
        self.assertIsNone(dim["score"])
        self.assertEqual(dim["status"], PENDING)

    def test_multi_record_mean(self):
        slow = [_w("a", 0, 0.4), _w("b", 5, 5.4)]  # wpm≈22 → 语速扣22 + 停顿扣12 → 66
        dim = fluency_from_timings([_words_comfortable(), slow])
        self.assertEqual(dim["score"], 83)  # round(fmean(100, 66))
        self.assertEqual(dim["metrics"]["records"], 2)

    def test_shadow_footprint_passthrough(self):
        # 练习足迹只透传展示，永不出假分
        dim = fluency_from_timings([], {"attempts_by_band": {"good": 3}, "total": 3})
        self.assertIsNone(dim["score"])
        self.assertEqual(dim["practice_footprint"]["total"], 3)


# ---------------------------------------------------------------- 准确度


class TestAccuracy(unittest.TestCase):
    """准确度：recast 触发率 + 7 天窗口趋势。"""

    def test_empty_degrades(self):
        dim = accuracy_from_recasts([], [])
        self.assertIsNone(dim["score"])
        self.assertEqual(dim["status"], PENDING)
        self.assertEqual(dim["metrics"]["windows"], [])
        self.assertEqual(dim["metrics"]["trend"], "insufficient")

    def test_no_recasts_full_score_single_window(self):
        turns = [_turn("bonjour", f"2026-11-21T10:0{i}:00Z") for i in range(6)]
        dim = accuracy_from_recasts(turns, [])
        self.assertEqual(dim["score"], 100)
        self.assertEqual(dim["metrics"]["windows"][0]["label"], "近7天")
        self.assertEqual(dim["metrics"]["trend"], "insufficient")  # 单窗无从比趋势

    def test_improving_trend(self):
        # 近窗 1/4=0.25 vs 前窗 1/3=0.333：降 0.083 > 0.05 → improving；总分 round(71.4)=71
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(4)] + \
                [_turn("b", f"2026-11-10T10:0{i}:00Z") for i in range(3)]
        recasts = [_turn("r1", "2026-11-21T10:05:00Z"), _turn("r2", "2026-11-10T10:05:00Z")]
        dim = accuracy_from_recasts(turns, recasts)
        self.assertEqual(dim["score"], 71)
        self.assertEqual(dim["metrics"]["trend"], "improving")
        self.assertEqual([w["label"] for w in dim["metrics"]["windows"]],
                         ["近7天", "8–14天前"])

    def test_worsening_trend(self):
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(3)] + \
                [_turn("b", f"2026-11-10T10:0{i}:00Z") for i in range(4)]
        recasts = [_turn("r", "2026-11-21T10:05:00Z"), _turn("r", "2026-11-21T10:06:00Z")]
        dim = accuracy_from_recasts(turns, recasts)
        self.assertEqual(dim["metrics"]["trend"], "worsening")  # 近窗 2/3 vs 前窗 0
        self.assertEqual(dim["score"], 71)  # 总率 2/7

    def test_flat_trend(self):
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(2)] + \
                [_turn("b", f"2026-11-10T10:0{i}:00Z") for i in range(4)]
        recasts = [_turn("r1", "2026-11-21T10:05:00Z"),
                   _turn("r2", "2026-11-10T10:05:00Z"), _turn("r3", "2026-11-10T10:06:00Z")]
        dim = accuracy_from_recasts(turns, recasts)
        self.assertEqual(dim["metrics"]["trend"], "flat")  # 0.5 vs 0.5
        self.assertEqual(dim["score"], 50)  # 总率 3/6

    def test_below_min_turns_degrades(self):
        turns = [_turn("a", "2026-11-21T10:00:00Z") for _ in range(4)]
        dim = accuracy_from_recasts(turns, [_turn("r", "2026-11-21T10:01:00Z")])
        self.assertIsNone(dim["score"])  # 4 < ACC_MIN_USER_TURNS
        self.assertEqual(dim["status"], PENDING)
        self.assertEqual(dim["metrics"]["trigger_rate"], 0.25)  # 指标仍如实展示

    def test_unparseable_time_counted_not_windowed(self):
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(5)]
        turns.append(_turn("bad", "not-a-date"))
        dim = accuracy_from_recasts(turns, [])
        self.assertEqual(dim["score"], 100)
        self.assertEqual(dim["metrics"]["unknown_time_turns"], 1)
        self.assertEqual(dim["metrics"]["windows"][0]["user_turns"], 5)


# ---------------------------------------------------------------- 复杂度


class TestComplexity(unittest.TestCase):
    """复杂度：TTR + 句式四类覆盖；小样本诚实降级。"""

    def test_empty_degrades(self):
        dim = complexity_from_turns([])
        self.assertIsNone(dim["score"])
        self.assertEqual(dim["status"], PENDING)

    def test_insufficient_words_degrades(self):
        turns = [_turn("je mange ici"), _turn("tu bois la"), _turn("on va la")]
        dim = complexity_from_turns(turns)
        self.assertIsNone(dim["score"])  # 9 词 < CPX_MIN_WORDS
        self.assertEqual(dim["metrics"]["total_words"], 9)

    DIVERSE = [
        "Je mange une pomme rouge ce matin.",
        "Tu bois du café chaud dans la cuisine.",
        "Nous partons en vacances très bientôt !",
        "Il fait froid mais nous sortons quand même.",
        "Elle écrit une longue lettre chez elle.",
        "Vous écoutez la radio chaque matin ?",
    ]

    def test_diverse_high_score(self):
        dim = complexity_from_turns([_turn(t) for t in self.DIVERSE])
        self.assertEqual(dim["status"], "ok")
        self.assertGreaterEqual(dim["score"], 80)
        self.assertEqual(dim["metrics"]["pattern_types_covered"], 4)
        self.assertGreater(dim["metrics"]["ttr"], 0.5)

    def test_repetitive_low_score(self):
        turns = [_turn("Je mange une pomme rouge demain.") for _ in range(5)]
        dim = complexity_from_turns(turns)
        self.assertEqual(dim["status"], "ok")  # 5×6=30 词恰过样本线
        self.assertEqual(dim["score"], 17)  # TTR=0.2 → 11 分 + 句式覆盖 1/4 → 10 分
        self.assertEqual(dim["metrics"]["pattern_types_covered"], 1)

    def test_sentence_classification(self):
        self.assertEqual(_classify_sentence("Tu vas où ?"), "question")
        self.assertEqual(_classify_sentence("Comment tu t'appelles"), "question")  # 无 ? 靠首词
        self.assertEqual(_classify_sentence("Super !"), "exclamation")
        self.assertEqual(_classify_sentence("Il pleut mais on sort."), "compound")
        self.assertEqual(_classify_sentence("Je reste ici."), "statement")

    def test_accents_normalized(self):
        # 归一化复用 pron_coach.normalize_words：é 与 e 同词（4+4+5=13 词，5 个唯一词形）
        turns = [_turn("école est grande ici"),
                 _turn("ecole est grande ici"),
                 _turn("ecole est grande ici tout")]
        dim = complexity_from_turns(turns)
        self.assertEqual(dim["metrics"]["unique_words"], 5)
        self.assertEqual(dim["metrics"]["total_words"], 13)


# ---------------------------------------------------------------- 互动性


class TestEngagement(unittest.TestCase):
    """互动性：30 分钟间隔聚成会话 → 平均轮数/会话。"""

    def test_empty_degrades(self):
        dim = engagement_from_turns([])
        self.assertIsNone(dim["score"])
        self.assertEqual(dim["metrics"]["sessions"], 0)

    def test_two_sessions_average(self):
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(6)]
        turns += [_turn("b", f"2026-11-21T12:0{i}:00Z") for i in range(2)]
        dim = engagement_from_turns(turns)
        self.assertEqual(dim["metrics"]["sessions"], 2)
        self.assertEqual(dim["metrics"]["avg_turns_per_session"], 4.0)
        self.assertEqual(dim["score"], 50)  # 4/8 目标 → 50

    def test_gap_boundary_exact_30min_same_session(self):
        turns = [_turn("a", "2026-11-21T10:00:00Z"), _turn("a", "2026-11-21T10:30:00Z"),
                 _turn("b", "2026-11-21T11:01:00Z")]  # 30:00 同会话，31:00 切分
        dim = engagement_from_turns(turns)
        self.assertEqual(dim["metrics"]["sessions"], 2)
        self.assertEqual(dim["metrics"]["max_turns_in_session"], 2)

    def test_single_session_degrades(self):
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(3)]
        dim = engagement_from_turns(turns)
        self.assertIsNone(dim["score"])  # 单会话看不出"维持"
        self.assertEqual(dim["metrics"]["avg_turns_per_session"], 3.0)

    def test_scene_change_does_not_split(self):
        turns = [_turn("a", f"2026-11-21T10:0{i}:00Z",
                       scene_id=("cafe" if i % 2 == 0 else "gare")) for i in range(4)]
        dim = engagement_from_turns(turns)
        self.assertEqual(dim["metrics"]["sessions"], 1)  # 只看时间连续性

    def test_unparseable_time_excluded(self):
        turns = [_turn("a", "2026-11-21T10:00:00Z"), _turn("bad", "oops")]
        dim = engagement_from_turns(turns)
        self.assertEqual(dim["metrics"]["total_user_turns"], 1)
        self.assertEqual(dim["metrics"]["unknown_time_turns"], 1)
        self.assertEqual(dim["status"], PENDING)


# ---------------------------------------------------------------- 综合与 CEFR 参考档


class TestCefrAndOverall(unittest.TestCase):
    """CEFR 参考档映射 + 综合分加权（只计有数据维度，<2 有效维不出分）。"""

    def test_cefr_mapping(self):
        self.assertEqual(cefr_ref_from_score(85), "B1")
        self.assertEqual(cefr_ref_from_score(84), "A2+")
        self.assertEqual(cefr_ref_from_score(70), "A2+")
        self.assertEqual(cefr_ref_from_score(69), "A2")
        self.assertEqual(cefr_ref_from_score(55), "A2")
        self.assertEqual(cefr_ref_from_score(54), "A1+")
        self.assertEqual(cefr_ref_from_score(40), "A1+")
        self.assertEqual(cefr_ref_from_score(39), "A1")
        self.assertEqual(cefr_ref_from_score(None), PENDING)

    def _dims(self, fluency=None, accuracy=88, complexity=100, engagement=50):
        empty_turns: list = []
        dims = {
            "fluency": fluency_from_timings([]) if fluency is None else fluency,
            "accuracy": accuracy_from_recasts(
                [_turn("a", "2026-11-21T10:00:00Z")] * 8, [_turn("r", "2026-11-21T10:01:00Z")])
            if accuracy is not None else accuracy_from_recasts(empty_turns, []),
            "complexity": complexity_from_turns([_turn(t) for t in TestComplexity.DIVERSE])
            if complexity is not None else complexity_from_turns(empty_turns),
            "engagement": engagement_from_turns(
                [_turn("a", f"2026-11-21T10:0{i}:00Z") for i in range(6)]
                + [_turn("b", f"2026-11-21T12:0{i}:00Z") for i in range(2)])
            if engagement is not None else engagement_from_turns(empty_turns),
        }
        return dims

    def test_partial_weighting(self):
        # 流利度无数据：0.30*88 + 0.25*100 + 0.20*50 = 61.4 / 0.75 → 82
        report = build_report(1, self._dims())
        self.assertEqual(report["overall"]["score"], 82)
        self.assertEqual(report["overall"]["cefr_ref"], "A2+")
        self.assertEqual(report["overall"]["valid_dimensions"],
                         ["accuracy", "complexity", "engagement"])
        self.assertIn("缺数据的维度未计入", report["overall"]["note"])

    def test_single_valid_dim_no_score(self):
        # 只有互动性有数据：< 2 个有效维 → 不出综合分（诚实降级）
        report = build_report(1, self._dims(accuracy=None, complexity=None))
        self.assertEqual(report["overall"]["valid_dimensions"], ["engagement"])
        self.assertIsNone(report["overall"]["score"])
        self.assertEqual(report["overall"]["cefr_ref"], PENDING)

    def test_full_weighting_note(self):
        fake_fluency = fluency_from_timings([_words_comfortable()])
        report = build_report(1, self._dims(fluency=fake_fluency))
        self.assertEqual(report["overall"]["note"], "四维全量加权平均")
        self.assertEqual(report["honesty"]["b2_boundary"] != "", True)


# ---------------------------------------------------------------- 端点（TestClient + 临时库）


class SpeakingReportEndpointTest(unittest.TestCase):
    """GET /api/speaking/report：全 mock DB 到 tmp，主库零污染。"""

    TURNS = [
        ("Je mange une pomme rouge ce matin.", "2026-11-21T08:00:00Z"),
        ("Tu bois du café chaud dans la cuisine.", "2026-11-21T08:01:00Z"),
        ("Nous partons en vacances très bientôt !", "2026-11-21T09:00:00Z"),
        ("Il fait froid mais nous sortons quand même.", "2026-11-21T09:01:00Z"),
        ("Elle écrit une longue lettre chez elle.", "2026-11-21T09:02:00Z"),
        ("Vous écoutez la radio chaque matin ?", "2026-11-21T09:03:00Z"),
        ("Ils arrivent avec des fleurs jaunes.", "2026-11-21T09:04:00Z"),
        ("On regarde un film vieux au cinéma.", "2026-11-21T09:05:00Z"),
    ]

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="yaya_speaking_ut_")
        cls.addClassCleanup(cls.tmpdir.cleanup)
        cls.db_file = Path(cls.tmpdir.name) / "yaya.db"
        patcher = mock.patch.object(db, "DB_PATH", str(cls.db_file))
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        import app as app_module  # 启动建表/seed 序列跑在临时库上
        cls.client = TestClient(app_module.app)

    def setUp(self):
        self._sql("DELETE FROM dialogue_turns")
        self._sql("DELETE FROM xp_events")
        self._sql("DELETE FROM speaking_reports")
        self._sql("DELETE FROM pron_score_logs")

    # -- helpers

    def _sql(self, sql: str, params: tuple = ()) -> list:
        conn = sqlite3.connect(str(self.db_file))
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.fetchall()
        finally:
            conn.close()

    def _add_turn(self, role: str, fr: str, created_at: str,
                  is_correction: int = 0, scene_id: str = "cafe"):
        self._sql(
            "INSERT INTO dialogue_turns (user_id, scene_id, role, fr, cn, recast_of, "
            "explanation, is_correction, created_at) VALUES (1, ?, ?, ?, '测试', NULL, NULL, ?, ?)",
            (scene_id, role, fr, is_correction, created_at),
        )

    def _seed_conversation(self, with_recast: bool = True):
        for fr, ts in self.TURNS:
            self._add_turn("user", fr, ts)
        if with_recast:
            self._add_turn("assistant", "Je mange une pomme rouge le matin.",
                           "2026-11-21T09:02:30Z", is_correction=1)

    def _get(self) -> dict:
        resp = self.client.get("/api/speaking/report")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["code"], 0)
        return body["data"]

    # -- cases

    def test_all_pending_on_empty_data(self):
        data = self._get()
        self.assertIsNone(data["overall"]["score"])
        self.assertEqual(data["overall"]["cefr_ref"], PENDING)
        for key in ("fluency", "accuracy", "complexity", "engagement"):
            self.assertEqual(data["dimensions"][key]["status"], PENDING, key)
            self.assertTrue(data["dimensions"][key]["source"], key)  # 来源说明必填
        self.assertEqual(data["dimensions"]["fluency"]["practice_footprint"]["total"], 0)
        self.assertIsInstance(data["snapshot_id"], int)

    def test_scores_after_real_turns(self):
        self._seed_conversation()
        data = self._get()
        dims = data["dimensions"]
        self.assertEqual(dims["accuracy"]["status"], "ok")
        self.assertEqual(dims["accuracy"]["score"], 88)  # 1/8 触发率
        self.assertEqual(dims["complexity"]["status"], "ok")
        self.assertGreaterEqual(dims["complexity"]["score"], 80)
        self.assertEqual(dims["engagement"]["status"], "ok")
        self.assertEqual(dims["engagement"]["score"], 50)  # 会话 [2,6] → avg 4
        self.assertEqual(dims["fluency"]["status"], PENDING)  # 时间戳未落库，诚实降级
        self.assertEqual(data["overall"]["score"], 82)
        self.assertEqual(data["overall"]["cefr_ref"], "A2+")

    def test_snapshot_roundtrip(self):
        self._seed_conversation()
        data = self._get()
        rows = self._sql("SELECT user_id, overall_score, cefr_ref, dimensions_json, created_at "
                         "FROM speaking_reports")
        self.assertEqual(len(rows), 1)
        row = dict(rows[0])
        self.assertEqual(row["user_id"], 1)
        self.assertEqual(row["overall_score"], 82)
        self.assertEqual(row["cefr_ref"], "A2+")
        restored = json.loads(row["dimensions_json"])
        self.assertEqual(restored["accuracy"]["score"],
                         data["dimensions"]["accuracy"]["score"])
        self.assertEqual(restored["engagement"]["metrics"]["sessions"],
                         data["dimensions"]["engagement"]["metrics"]["sessions"])

    def test_snapshot_accumulates(self):
        self._seed_conversation()
        first = self._get()
        second = self._get()
        rows = self._sql("SELECT id FROM speaking_reports")
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(first["snapshot_id"], second["snapshot_id"])

    def test_recast_metrics(self):
        for fr, ts in self.TURNS[:5]:
            self._add_turn("user", fr, ts)
        self._add_turn("assistant", "recast", "2026-11-21T09:02:30Z", is_correction=1)
        data = self._get()
        metrics = data["dimensions"]["accuracy"]["metrics"]
        self.assertEqual(metrics["total_user_turns"], 5)
        self.assertEqual(metrics["total_recasts"], 1)
        self.assertEqual(metrics["trigger_rate"], 0.2)
        self.assertEqual(data["dimensions"]["accuracy"]["score"], 80)

    def test_fluency_footprint_only(self):
        for detail in ("good", "good", "mid"):
            self._sql("INSERT INTO xp_events (user_id, day, source, amount, detail, created_at) "
                      "VALUES (1, '2026-11-21', 'shadow', 5, ?, '2026-11-21T09:00:00Z')",
                      (detail,))
        data = self._get()
        flu = data["dimensions"]["fluency"]
        self.assertIsNone(flu["score"])  # 无时间戳 → 不出假分
        self.assertEqual(flu["status"], PENDING)
        self.assertEqual(flu["practice_footprint"],
                         {"attempts_by_band": {"good": 2, "mid": 1}, "total": 3})

    def test_fluency_lit_after_pron_logs(self):
        """TASK-0086：跟读脱敏数值落库（pron_score_logs）→ 体检流利度接线出分。

        落库结构为纯 {start,end} 数值对（无 word 文本字段）；8 词 / 3.9s ≈ 123 wpm
        带内、无停顿 → fluency 100，status='ok'（不再"数据积累中"）。
        """
        timings = json.dumps([{"start": i * 0.5, "end": i * 0.5 + 0.4} for i in range(8)])
        self._sql(
            "INSERT INTO pron_score_logs (user_id, content, fluency, stability, overall, band, "
            "timings_json, target_word_count, created_at) "
            "VALUES (1, 90, 100, 80, 88, 'good', ?, 8, '2026-11-21T09:00:00Z')",
            (timings,),
        )
        data = self._get()
        flu = data["dimensions"]["fluency"]
        self.assertEqual(flu["status"], "ok")
        self.assertEqual(flu["score"], 100)
        self.assertEqual(flu["metrics"]["records"], 1)
        self.assertEqual(flu["metrics"]["mean_wpm"], 123.1)
        self.assertEqual(flu["metrics"]["pause_histogram"]["0"], 1)
        # 报告体任何位置不得回显词级原文（records_detail 只有 wpm/pauses/score 数值）
        self.assertEqual(flu["metrics"]["records_detail"],
                         [{"wpm": 123.1, "pauses": 0, "score": 100}])

    def test_fluency_multi_logs_mean(self):
        """多条跟读记录 → 流利度取均值；坏 timings_json 行按无数据降级不炸报告。"""
        good = json.dumps([{"start": i * 0.5, "end": i * 0.5 + 0.4} for i in range(8)])
        slow = json.dumps([{"start": 0, "end": 0.4}, {"start": 5, "end": 5.4}])  # 66 分
        for tj in (good, slow, "not-json{{{"):
            self._sql(
                "INSERT INTO pron_score_logs (user_id, content, fluency, stability, overall, "
                "band, timings_json, target_word_count, created_at) "
                "VALUES (1, 80, 90, 70, 80, 'mid', ?, 8, '2026-11-21T09:00:00Z')",
                (tj,),
            )
        data = self._get()
        flu = data["dimensions"]["fluency"]
        self.assertEqual(flu["status"], "ok")
        self.assertEqual(flu["score"], 83)  # round(fmean(100, 66))；坏行不参与
        self.assertEqual(flu["metrics"]["records"], 2)

    def test_db_failure_graceful(self):
        with mock.patch.object(db, "get_conn", side_effect=RuntimeError("db down")):
            data = self._get()  # 查询/快照全降级，但绝不 500
        self.assertIsNone(data["overall"]["score"])
        self.assertIsNone(data["snapshot_id"])
        for key in ("fluency", "accuracy", "complexity", "engagement"):
            self.assertEqual(data["dimensions"][key]["status"], PENDING, key)


if __name__ == "__main__":
    unittest.main()
