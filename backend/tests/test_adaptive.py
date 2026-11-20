"""TASK-0080 v4.0 CAT 自适应定级单测：题库 60 题口径 + CAT 引擎路径 + 对照解释 + 重测提醒 + 步进端点。

运行：cd backend && python -X utf8 -m unittest tests.test_adaptive -v
合并回归：python -X utf8 -m unittest discover -s tests -t . -p "test_*.py" -v

边界说明：
- 题库断言只读真实 assessment_questions.json（TASK-0080 起 v3 口径：60 题四档各 15，
  词汇/语法/理解各 5）；测试绝不修改题库。
- CAT 引擎（assessment.cat_evaluate）为纯函数：真实题库上按确定性出题规则模拟作答循环，
  不落库、不触网、零 GLM。
- 端点用 TestClient + 临时 SQLite：setUpClass 把 db.DB_PATH 指到 tempfile 目录并
  db.init_db() 显式建表；不 import 整个 app（其启动初始化是"首次 import"副作用，
  会与 test_speaking 的同模式夹具发生导入顺序耦合，见类内夹具说明）；attempts/
  skill_events 每例清空，主库零污染。
"""
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import assessment  # noqa: E402
import db  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ISO_Z_RE = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
CAT_SCHEMA = {"seq", "id", "level", "skill", "answer_idx", "correct"}


def _run_plan(bank, plan):
    """按 plan（True=答对 / False=答错）在真实出题顺序上模拟完整 CAT 流程。

    引擎出题完全确定性（无随机），故逐步喂答案即可精确重放；plan 必须覆盖到
    定档为止，否则 IndexError 让用例直接失败。
    """
    answers = []
    state = assessment.cat_evaluate(bank, answers)
    i = 0
    while not state["finished"]:
        q = state["next_question"]
        idx = q["answer_idx"] if plan[i] else (q["answer_idx"] + 1) % 4
        answers.append({"id": q["id"], "answer_idx": idx})
        i += 1
        state = assessment.cat_evaluate(bank, answers)
    return state


def _step_to_finish(client, bank, plan):
    """端点级模拟：按 plan 走完整个自适应流程，返回每步响应 data 的列表。"""
    answers = []
    steps = []
    i = 0
    while True:
        resp = client.post("/api/assessment/adaptive/step", json={"answers": answers})
        steps.append(resp)
        data = resp.json()["data"]
        if data["finished"]:
            return steps
        q = data["next_question"]
        real = next(x for x in bank if x["id"] == q["id"])
        answers.append({"id": q["id"], "answer_idx": real["answer_idx"] if plan[i] else (real["answer_idx"] + 1) % 4})
        i += 1


# ---------------------------------------------------------------- 题库结构（真实题库，只读）


class TestAdaptiveBank(unittest.TestCase):
    """TASK-0080 题库口径：60 题、四档各 15、每档词汇/语法/理解各 5、id 与 schema 规则。"""

    @classmethod
    def setUpClass(cls):
        cls.bank = assessment.load_questions()

    def test_bank_60_per_level_15(self):
        self.assertEqual(len(self.bank), 60)
        per_level = {lv: sum(1 for q in self.bank if q["level"] == lv) for lv in assessment.LEVELS}
        self.assertEqual(per_level, {"A1": 15, "A2": 15, "B1": 15, "B2": 15})

    def test_bank_skill_distribution_5_each(self):
        per_ls = {}
        for q in self.bank:
            per_ls[(q["level"], q["skill"])] = per_ls.get((q["level"], q["skill"]), 0) + 1
        self.assertEqual(len(per_ls), 12)  # 4 档 × 3 技能
        self.assertTrue(all(v == 5 for v in per_ls.values()))  # 每格各 5 题

    def test_bank_ids_unique_contiguous_format(self):
        ids = [q["id"] for q in self.bank]
        self.assertEqual(len(set(ids)), len(ids), "id 必须唯一")
        numbers = {}
        for q in self.bank:
            m = re.fullmatch(r"asm_(a1|a2|b1|b2)_(\d{3})", q["id"])
            self.assertIsNotNone(m, f"id 格式不延续既有规则：{q['id']}")
            self.assertEqual(f"asm_{q['level'].lower()}", f"asm_{m.group(1)}", q["id"])
            numbers.setdefault(m.group(1), []).append(int(m.group(2)))
        for lv, ns in numbers.items():
            self.assertEqual(sorted(ns), list(range(1, 16)), f"{lv} 编号须 001-015 连续")

    def test_bank_schema_keys_exact(self):
        for q in self.bank:
            self.assertEqual(
                set(q), {"id", "level", "skill", "question", "options", "answer_idx", "explanation_zh"},
                q["id"])

    def test_bank_options_and_answer_valid(self):
        for q in self.bank:
            self.assertEqual(len(q["options"]), 4, q["id"])
            self.assertTrue(all(isinstance(o, str) and o.strip() for o in q["options"]), q["id"])
            self.assertEqual(len({o.strip() for o in q["options"]}), 4, f"选项须互斥：{q['id']}")
            self.assertIsInstance(q["answer_idx"], int)
            self.assertFalse(isinstance(q["answer_idx"], bool), q["id"])
            self.assertTrue(0 <= q["answer_idx"] <= 3, q["id"])

    def test_bank_explanations_nonempty(self):
        # 解析须讲清"为什么"（含错误选项为何错），以长度做最低口径护栏。
        for q in self.bank:
            self.assertTrue(q["explanation_zh"].strip(), q["id"])
            self.assertGreaterEqual(len(q["explanation_zh"].strip()), 20, q["id"])


# ---------------------------------------------------------------- CAT 引擎


class TestCatEngine(unittest.TestCase):
    """CAT 跳题路径：全对升 B2 / 全错保底 A1 / 混合定档 / 降档回爬 / 每档 2 题封顶 / 轨迹摘要。"""

    @classmethod
    def setUpClass(cls):
        cls.bank = assessment.load_questions()

    def test_all_correct_reaches_b2_ceiling(self):
        state = _run_plan(self.bank, [True] * 6)
        self.assertTrue(state["finished"])
        self.assertEqual(state["level"], "B2")
        self.assertEqual(state["asked"], 6)
        self.assertEqual(state["level_counts"], {"A1": 0, "A2": 2, "B1": 2, "B2": 2})
        self.assertEqual([d["rule"] for d in state["decisions"]],
                         ["连对升档", "连对升档", "顶格定档"])
        # 升档记录须带 from/to，说明命中规则
        ups = [d for d in state["decisions"] if d["rule"] == "连对升档"]
        self.assertEqual([(d["from"], d["to"]) for d in ups], [("A2", "B1"), ("B1", "B2")])

    def test_all_wrong_falls_to_a1_floor(self):
        state = _run_plan(self.bank, [False] * 4)
        self.assertTrue(state["finished"])
        self.assertEqual(state["level"], "A1")  # 保底
        self.assertEqual(state["asked"], 4)
        self.assertEqual(state["level_counts"], {"A1": 2, "A2": 2, "B1": 0, "B2": 0})
        self.assertEqual([d["rule"] for d in state["decisions"]], ["连错降档", "保底定档"])

    def test_mixed_settles_at_start_level(self):
        # 1 对 1 错（作答满 2 题）→ 起点档 A2 定档，先后顺序不影响结论
        for plan in ([True, False], [False, True]):
            with self.subTest(plan=plan):
                state = _run_plan(self.bank, plan)
                self.assertTrue(state["finished"])
                self.assertEqual(state["level"], "A2")
                self.assertEqual(state["asked"], 2)
                self.assertEqual([d["rule"] for d in state["decisions"]], ["混合定档"])

    def test_down_then_up_revisit_settles(self):
        # 中途降档回爬：A2 对对升 B1 → B1 错错降回 A2（已答满 2 题）→ 立即重访定档 A2
        state = _run_plan(self.bank, [True, True, False, False])
        self.assertTrue(state["finished"])
        self.assertEqual(state["level"], "A2")
        self.assertEqual(state["asked"], 4)
        self.assertEqual([d["rule"] for d in state["decisions"]],
                         ["连对升档", "连错降档", "重访定档"])
        self.assertEqual(state["level_counts"], {"A1": 0, "A2": 2, "B1": 2, "B2": 0})

    def test_up_top_then_down_revisit_settles(self):
        # 冲顶失败回落：A2 对对 → B1 对对 → B2 错错 → 降回 B1（已答满 2 题）→ 重访定档 B1
        state = _run_plan(self.bank, [True, True, True, True, False, False])
        self.assertTrue(state["finished"])
        self.assertEqual(state["level"], "B1")
        self.assertEqual(state["asked"], 6)
        self.assertEqual([d["rule"] for d in state["decisions"]],
                         ["连对升档", "连对升档", "连错降档", "重访定档"])

    def test_down_then_up_from_a1_revisit_settles(self):
        # 先降后升：A2 错错 → A1 对对 → 回到 A2（已答满 2 题）→ 重访定档 A2
        state = _run_plan(self.bank, [False, False, True, True])
        self.assertTrue(state["finished"])
        self.assertEqual(state["level"], "A2")
        self.assertEqual([d["rule"] for d in state["decisions"]],
                         ["连错降档", "连对升档", "重访定档"])

    def test_start_level_a2_and_skill_rotation(self):
        state = assessment.cat_evaluate(self.bank, [])
        self.assertFalse(state["finished"])
        self.assertEqual(state["level"], "A2")  # 起点四档中间档
        self.assertEqual(state["next_question"]["level"], "A2")
        self.assertEqual(state["asked"], 0)
        # 全局技能轮转：全对路径覆盖 词汇→语法→理解 两轮
        state = _run_plan(self.bank, [True] * 6)
        self.assertEqual([t["skill"] for t in state["trail"]],
                         ["词汇", "语法", "理解", "词汇", "语法", "理解"])

    def test_cap_two_per_level_and_min_two_at_final(self):
        # 封顶性质：任意合法路径每档至多作答 2 题；定档档位至少有 2 题作答证据。
        plans = ([True] * 6, [False] * 4, [True, False], [False, True],
                 [True, True, False, False], [False, False, True, True],
                 [True] * 4 + [False] * 2)
        for plan in plans:
            with self.subTest(plan=plan):
                state = _run_plan(self.bank, plan)
                self.assertLessEqual(max(state["level_counts"].values()), assessment.CAT_MAX_PER_LEVEL)
                self.assertGreaterEqual(state["level_counts"][state["level"]], assessment.CAT_MAX_PER_LEVEL)

    def test_trail_summary_complete(self):
        state = _run_plan(self.bank, [True, True, False, False])
        for seq, t in enumerate(state["trail"], start=1):
            self.assertEqual(set(t), CAT_SCHEMA, t)
            self.assertEqual(t["seq"], seq)
            self.assertIn(t["correct"], (True, False))
            real = next(q for q in self.bank if q["id"] == t["id"])
            self.assertEqual(t["level"], real["level"])
            self.assertEqual(t["skill"], real["skill"])
        for d in state["decisions"]:
            self.assertIn("rule", d)
            self.assertTrue(d["detail_zh"].strip())
        self.assertTrue(state["rules_zh"].strip())  # 规则说明文本
        self.assertEqual(sum(state["level_counts"].values()), state["asked"])
        self.assertEqual(state["start_level"], "A2")
        self.assertIn(state["weak_skill"], ("词汇", "语法", "理解"))

    def test_deterministic_serving_same_plan_same_path(self):
        a = _run_plan(self.bank, [True] * 6)
        b = _run_plan(self.bank, [True] * 6)
        self.assertEqual([t["id"] for t in a["trail"]], [t["id"] for t in b["trail"]])

    def test_trajectory_mismatch_rejected(self):
        # 服务的题不答、答没出的题：轨迹与服务端出题不一致 → ValueError（API 层转 400）
        with self.assertRaises(ValueError):
            assessment.cat_evaluate(self.bank, [{"id": "asm_a1_001", "answer_idx": 0}])
        with self.assertRaises(ValueError):
            assessment.cat_evaluate(self.bank, [{"id": "asm_a2_003", "answer_idx": 0}])

    def test_extra_answers_after_settle_rejected(self):
        # 混合定档（2 题）后轨迹再补作答 → ValueError
        state = assessment.cat_evaluate(self.bank, [])
        q1 = state["next_question"]
        a1 = {"id": q1["id"], "answer_idx": q1["answer_idx"]}
        state2 = assessment.cat_evaluate(self.bank, [a1])
        q2 = state2["next_question"]
        a2 = {"id": q2["id"], "answer_idx": (q2["answer_idx"] + 1) % 4}
        state3 = assessment.cat_evaluate(self.bank, [a1, a2])
        self.assertTrue(state3["finished"])
        with self.assertRaises(ValueError):
            assessment.cat_evaluate(self.bank, [a1, a2, {"id": "asm_a2_003", "answer_idx": 0}])

    def test_empty_bank_raises(self):
        with self.assertRaises(ValueError):
            assessment.cat_evaluate([], [])


# ---------------------------------------------------------------- 对照解释 explain_adaptive_vs_full


class TestExplainAdaptiveVsFull(unittest.TestCase):
    """两次定级结果对照：一致互相印证；不一致属预期抽样误差，写明规则。"""

    def test_same_level_consistent(self):
        text = assessment.explain_adaptive_vs_full({"level": "B2", "asked": 6}, {"level": "B2"})
        self.assertIn("一致（B2）", text)
        self.assertIn("抽样 6 题", text)
        self.assertIn("互相印证", text)

    def test_cat_higher_than_full(self):
        text = assessment.explain_adaptive_vs_full({"level": "B2", "asked": 6}, {"level": "A1"})
        self.assertIn("不一致属预期", text)
        self.assertIn("抽样误差", text)
        self.assertIn("B2", text)
        self.assertIn("A1", text)
        self.assertIn("强项", text)  # CAT 偏高 → 抽样未覆盖短板
        self.assertIn("全量测试（A1）", text)  # 写明规则：以全量测试为定档依据

    def test_cat_lower_than_full(self):
        text = assessment.explain_adaptive_vs_full({"level": "A1", "asked": 4}, {"level": "B2"})
        self.assertIn("不一致属预期", text)
        self.assertIn("薄弱点", text)  # CAT 偏低 → 抽样命中薄弱点
        self.assertIn("全量测试（B2）", text)

    def test_missing_level_degrades(self):
        text = assessment.explain_adaptive_vs_full({}, {"level": "A1"})
        self.assertIn("无法对照", text)


# ---------------------------------------------------------------- 重测提醒 next_retest_at


class TestNextRetestAt(unittest.TestCase):
    """3 个月定期重测：last_taken_at（缺省当前时刻）+ 90 天，UTC ISO8601 + Z。"""

    def test_plus_90_days_fixed_base(self):
        # 2026 非闰年：1/1 + 31 + 28 + 31 = 4/1
        self.assertEqual(assessment.next_retest_at("2026-01-01T00:00:00Z"), "2026-04-01T00:00:00Z")

    def test_default_now_iso_format(self):
        self.assertRegex(assessment.next_retest_at(), ISO_Z_RE)

    def test_custom_days(self):
        self.assertEqual(assessment.next_retest_at("2026-01-01T00:00:00Z", days=7),
                         "2026-01-08T00:00:00Z")

    def test_invalid_last_taken_falls_back_to_now(self):
        out = assessment.next_retest_at("not-a-date")
        self.assertRegex(out, ISO_Z_RE)

    def test_last_taken_at_takes_precedence_over_now(self):
        out = assessment.next_retest_at("2026-01-01T00:00:00Z", now="2026-06-01T00:00:00Z")
        self.assertEqual(out, "2026-04-01T00:00:00Z")


# ---------------------------------------------------------------- 步进端点（TestClient + 临时库）


class AdaptiveStepEndpointTest(unittest.TestCase):
    """POST /api/assessment/adaptive/step：全 mock DB 到 tmp，主库零污染。

    夹具说明（导入顺序解耦）：本类不 import 整个 app——app 的启动建表/seed 只在
    本进程首次 import 时执行，若在此 import 会让同模式的 test_speaking 夹具失去
    建表副作用（模块缓存 + 导入顺序耦合，已记入产品缺陷清单）。此处自建最小
    FastAPI（只挂 assessment router + ApiError 处理器），表结构用 db.init_db()
    显式建在临时库上，与任何模块的导入顺序无关。
    """

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="yaya_adaptive_ut_")
        cls.addClassCleanup(cls.tmpdir.cleanup)
        cls.db_file = Path(cls.tmpdir.name) / "yaya.db"
        patcher = mock.patch.object(db, "DB_PATH", str(cls.db_file))
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        db.init_db()  # 临时库显式建表（幂等）

        from fastapi import FastAPI
        from fastapi.responses import JSONResponse

        from common import ApiError
        from routers import assessment as assessment_router

        app = FastAPI()

        @app.exception_handler(ApiError)
        async def _api_error_handler(_request, exc: ApiError):
            return JSONResponse(
                status_code=exc.http_status,
                content={"code": exc.code, "data": None, "message": exc.message},
            )

        app.include_router(assessment_router.router)
        cls.client = TestClient(app)
        cls.bank = assessment.load_questions()

    def setUp(self):
        self._sql("DELETE FROM attempts")
        self._sql("DELETE FROM skill_events")
        self._sql(
            "INSERT OR IGNORE INTO users (id, username, cefr_level) VALUES (?, ?, ?)",
            (db.DEFAULT_USER_ID, "ut_adaptive", "A1"),
        )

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

    def _step(self, answers: list) -> dict:
        resp = self.client.post("/api/assessment/adaptive/step", json={"answers": answers})
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["code"], 0)
        return body["data"]

    # -- 正常流程

    def test_first_step_serves_a2_public_question(self):
        data = self._step([])
        self.assertFalse(data["finished"])
        self.assertEqual(data["progress"], {"asked": 0, "current_level": "A2"})
        q = data["next_question"]
        self.assertEqual(set(q), set(assessment.PUBLIC_FIELDS))  # 公开 5 字段白名单
        self.assertEqual(q["level"], "A2")
        self.assertNotIn("answer_idx", json.dumps(q))
        self.assertNotIn("explanation_zh", json.dumps(q))  # 绝不下发答案与解析

    def test_full_flow_all_correct_persists_b2(self):
        steps = _step_to_finish(self.client, self.bank, [True] * 6)
        # 前 5 步未定档、逐步出题；末步定档
        for resp in steps[:-1]:
            self.assertFalse(resp.json()["data"]["finished"])
        result = steps[-1].json()["data"]["result"]
        self.assertEqual(result["level"], "B2")
        self.assertEqual(result["asked"], 6)
        self.assertTrue(result["persisted"])
        self.assertIsNone(result["last_taken_at"])
        self.assertRegex(result["next_retest_at"], ISO_Z_RE)
        self.assertIn("本次定级共 6 题", result["interpretation_zh"])
        self.assertTrue(result["trail"])
        self.assertTrue(result["decisions"])
        self.assertIn("A2", result["rules_zh"])  # 规则说明随结果返回
        # 落库：attempts 一条（mode=adaptive）、cefr_level 更新
        rows = self._sql("SELECT kind, score, detail_json FROM attempts")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "placement")
        self.assertEqual(rows[0]["score"], 6)
        detail = json.loads(rows[0]["detail_json"])
        self.assertEqual(detail["mode"], "adaptive")
        self.assertEqual(detail["level"], "B2")
        self.assertEqual(detail["total"], 6)
        user = self._sql("SELECT cefr_level FROM users WHERE id = ?", (db.DEFAULT_USER_ID,))
        self.assertEqual(user[0]["cefr_level"], "B2")

    def test_persisted_false_when_already_placed(self):
        # 已有定级记录：CAT 结果照常返回，但不写库、不更新 cefr_level（幂等）
        self._sql("UPDATE users SET cefr_level = 'B1' WHERE id = ?", (db.DEFAULT_USER_ID,))
        db.add_attempt(db.DEFAULT_USER_ID, "placement", 30, {"mode": "full", "level": "B1"})
        last = db.get_latest_attempt(db.DEFAULT_USER_ID, "placement")
        steps = _step_to_finish(self.client, self.bank, [True] * 6)
        result = steps[-1].json()["data"]["result"]
        self.assertEqual(result["level"], "B2")
        self.assertFalse(result["persisted"])
        self.assertEqual(result["last_taken_at"], last["created_at"])
        # 重测提醒锚定上次定级时间（+90 天）
        self.assertEqual(result["next_retest_at"], assessment.next_retest_at(last["created_at"]))
        rows = self._sql("SELECT id FROM attempts")
        self.assertEqual(len(rows), 1)  # 未新增
        user = self._sql("SELECT cefr_level FROM users WHERE id = ?", (db.DEFAULT_USER_ID,))
        self.assertEqual(user[0]["cefr_level"], "B1")  # 未被覆盖

    # -- 校验与降级

    def test_answers_must_be_array(self):
        resp = self.client.post("/api/assessment/adaptive/step", json={"answers": "oops"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["code"], 40001)

    def test_answer_idx_range_validated(self):
        data = self._step([])
        q = data["next_question"]
        for bad in (9, -1, "1", True):
            with self.subTest(answer_idx=bad):
                resp = self.client.post("/api/assessment/adaptive/step",
                                        json={"answers": [{"id": q["id"], "answer_idx": bad}]})
                self.assertEqual(resp.status_code, 400)

    def test_off_script_trajectory_rejected(self):
        # 不答服务端出的题、答别的档的题 → 400（防跳题/挑题）
        resp = self.client.post("/api/assessment/adaptive/step",
                                json={"answers": [{"id": "asm_b2_001", "answer_idx": 0}]})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("出题不一致", resp.json()["message"])

    def test_empty_bank_degrades_50001(self):
        tmpdir = tempfile.TemporaryDirectory(prefix="yaya_adaptive_empty_")
        self.addCleanup(tmpdir.cleanup)
        path = Path(tmpdir.name) / "bank.json"  # 文件不存在 → 题库降级为空
        with mock.patch.object(assessment, "INPUT_FILE", path), \
                mock.patch.object(assessment, "_QUESTIONS_CACHE", None):
            resp = self.client.post("/api/assessment/adaptive/step", json={"answers": []})
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.json()["code"], 50001)


if __name__ == "__main__":
    unittest.main()
