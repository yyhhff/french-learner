"""TASK-0097 卡片复习端点单测（POST /api/cards/{id}/review rating 入口校验）。

背景（TASK-0075 缺陷清单第 4 项 / TASK-0097 修复批）：
- srs.schedule 为纯函数，rating ∈ {1,2,3,4} 契约按 TASK-0097 定稿由 API 层校验落地
  （routers/cards.py：rating 非 1/2/3/4 整数 → ApiError 40001 中文提示）。
  本文件把该入口校验固化为端点用例：0/负数/≥5/非整数/bool → 40001，且绝不写库。
- 纯函数侧越界行为（0 走忘记 / ≥5 走记得）保持现状，由 tests/test_srs.py 固化；
  TASK-0097 明确不改 srs.py（接口隔离，便于后续替换 FSRS）。

夹具：TestClient + 临时 SQLite（test_adaptive.py 同款最小装配——不 import 整个
app，自建最小 FastAPI 只挂 cards router + ApiError 处理器，db.init_db() 显式建表，
与任何模块的导入顺序无关）。
"""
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
import gamify  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


class CardsReviewEndpointTest(unittest.TestCase):
    """POST /api/cards/{id}/review：rating ∉ {1,2,3,4} 一律 40001，越界绝不写库。"""

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="yaya_cards_ut_")
        cls.addClassCleanup(cls.tmpdir.cleanup)
        cls.db_file = Path(cls.tmpdir.name) / "yaya.db"
        patcher = mock.patch.object(db, "DB_PATH", str(cls.db_file))
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        db.init_db()  # 临时库显式建表（幂等）
        gamify.init_tables()  # xp_events 由 gamify 自建（app.py 启动钩子同款），setUp 清表依赖它

        from fastapi import FastAPI
        from fastapi.responses import JSONResponse

        from common import ApiError
        from routers import cards as cards_router

        app = FastAPI()

        @app.exception_handler(ApiError)
        async def _api_error_handler(_request, exc: ApiError):
            return JSONResponse(
                status_code=exc.http_status,
                content={"code": exc.code, "data": None, "message": exc.message},
            )

        app.include_router(cards_router.router)
        cls.client = TestClient(app)

    def setUp(self):
        self._sql("DELETE FROM xp_events")
        self._sql("DELETE FROM skill_events")
        self._sql("DELETE FROM review_logs")
        self._sql("DELETE FROM word_cards")
        self._sql(
            "INSERT OR IGNORE INTO users (id, username, cefr_level) VALUES (?, ?, ?)",
            (db.DEFAULT_USER_ID, "ut_cards", "A1"),
        )
        card = db.create_card(db.DEFAULT_USER_ID, "bonjour", "你好", "interj.")
        self.card_id = card["id"]

    # -- helpers

    def _sql(self, sql: str, params: tuple = ()) -> list:
        conn = sqlite3.connect(str(self.db_file))
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(sql, params).fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def _review_rows(self) -> list:
        return self._sql("SELECT * FROM review_logs WHERE card_id = ?", (self.card_id,))

    def _assert_initial_state(self, msg: str) -> None:
        """建卡自带初始 review_logs 行（create_card 同步插入）；断言它未被复习更新。"""
        rows = self._review_rows()
        self.assertEqual(len(rows), 1, msg + "（仅建卡初始行）")
        self.assertEqual(rows[0]["total_reviews"], 0, msg)
        self.assertEqual(rows[0]["repetitions"], 0, msg)

    # -- TASK-0097：rating 入口校验（缺陷清单第 4 项的验证用例）

    def test_rating_out_of_range_rejected_40001(self):
        # 越界 rating（0/负数/≥5）→ 40001 中文提示，不进入判分、不写库。
        for bad in (0, -1, 5, 99):
            with self.subTest(rating=bad):
                resp = self.client.post(
                    f"/api/cards/{self.card_id}/review", json={"rating": bad})
                self.assertEqual(resp.status_code, 400)
                payload = resp.json()
                self.assertEqual(payload["code"], 40001)
                self.assertIn("rating", payload["message"])
        self._assert_initial_state("越界请求绝不更新复习状态")

    def test_rating_non_integer_rejected_40001(self):
        # 非整数（字符串/浮点/bool/缺字段）→ 40001；bool 是 int 子类必须显式拒绝。
        for bad in ("3", 3.0, True, None):
            with self.subTest(rating=bad):
                resp = self.client.post(
                    f"/api/cards/{self.card_id}/review", json={"rating": bad})
                self.assertEqual(resp.status_code, 400)
                self.assertEqual(resp.json()["code"], 40001)
        self._assert_initial_state("非整数 rating 绝不更新复习状态")

    def test_rating_valid_accepted_and_persisted(self):
        # 正向对照：合法 rating 3 → 200/code 0，next_due/interval_days 返回且落库。
        resp = self.client.post(
            f"/api/cards/{self.card_id}/review", json={"rating": 3})
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload["code"], 0)
        self.assertEqual(payload["data"]["interval_days"], 1)  # 首次记得 → interval 1
        self.assertRegex(payload["data"]["next_due"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        rows = self._review_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total_reviews"], 1, "合法 rating 恰好写库一次")
        self.assertEqual(rows[0]["repetitions"], 1)


if __name__ == "__main__":
    unittest.main()
