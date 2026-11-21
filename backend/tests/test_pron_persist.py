"""TASK-0086 跟读评分脱敏落库单测：端点往返 + UNSURE 不落 + 隐私断言 + 建表幂等。

运行：cd backend && python -X utf8 -m unittest tests.test_pron_persist -v
合并回归：python -X utf8 -m unittest discover -s tests -t . -p "test_*.py" -v

边界说明：
- TestClient + 临时 SQLite（test_speaking 先例：db.DB_PATH 指到 tempfile 目录，
  app 启动建表/seed 序列全部跑在临时库上），主库零污染；
- ASR 全 mock（urllib.request.urlopen），零真实网络/音频/GLM；
- 隐私红线断言：timings_json 序列化文本中，字母串只允许出现键名 "start"/"end"
  （纯 ASCII 英文键名，属数值对结构本身），其余任何 a-z 单词或法语重音字母
  （à-ÿ）出现即失败——证明法语词文本绝不入库。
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

import db  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from routers.pron_coach import _numeric_timings, init_tables  # noqa: E402


def _asr_body(words, low_confidence=False):
    """构造 ASR /transcribe 响应字节（urlopen mock 的 read 返回值）。"""
    return json.dumps({
        "ok": True, "elapsed": 1.2, "low_confidence": low_confidence, "words": words,
    }).encode("utf-8")


def _fr_words():
    """带法语词文本与置信度的 ASR 词级数组（模拟真实转写，词文本应被落库侧丢弃）。"""
    return [
        {"word": "Je", "start": 0.0, "end": 0.25, "probability": 0.93},
        {"word": "vais", "start": 0.5, "end": 0.7, "probability": 0.91},
        {"word": "au", "start": 0.95, "end": 1.05, "probability": 0.88},
        {"word": "magasin", "start": 1.3, "end": 1.8, "probability": 0.9},
    ]


class PronPersistEndpointTest(unittest.TestCase):
    """POST /api/pron-coach/evaluate → pron_score_logs 落库往返（全 mock）。

    夹具说明（导入顺序解耦，test_adaptive 先例）：本类不 import 整个 app——app 的
    启动建表/seed 只在本进程首次 import 时执行，import 会与 test_speaking 同模式夹具
    发生模块缓存耦合（谁先 import 谁建表，对方 tmp 库无表）。此处自建最小 FastAPI
    （只挂 pron_coach router + ApiError 处理器），表结构显式建在临时库上。
    """

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="yaya_pron_persist_ut_")
        cls.addClassCleanup(cls.tmpdir.cleanup)
        cls.db_file = Path(cls.tmpdir.name) / "yaya.db"
        patcher = mock.patch.object(db, "DB_PATH", str(cls.db_file))
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        db.init_db()          # 临时库显式建表（幂等，含 users 等基表）
        import gamify
        gamify.init_tables()  # xp_events（award 落点；award 异常自吞，双保险）
        init_tables()         # pron_score_logs（被测表）

        from fastapi import FastAPI
        from fastapi.responses import JSONResponse

        from common import ApiError
        from routers import pron_coach as pron_router

        app = FastAPI()

        @app.exception_handler(ApiError)
        async def _api_error_handler(_request, exc: ApiError):
            return JSONResponse(
                status_code=exc.http_status,
                content={"code": exc.code, "data": None, "message": exc.message},
            )

        app.include_router(pron_router.router)
        cls.client = TestClient(app)

    def setUp(self):
        self._sql("DELETE FROM pron_score_logs")
        self._sql("DELETE FROM xp_events")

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

    def _post(self, target_text: str = "Je vais au magasin", asr_body: bytes | None = None) -> dict:
        body = asr_body if asr_body is not None else _asr_body(_fr_words())
        with mock.patch("urllib.request.urlopen", mock.mock_open(read_data=body)):
            resp = self.client.post(
                "/api/pron-coach/evaluate",
                files={"file": ("a.webm", b"FAKE_AUDIO", "audio/webm")},
                data={"target_text": target_text},
            )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload["code"], 0)
        return payload["data"]

    # -- cases

    def test_roundtrip_success(self):
        """评分成功 → 恰落一条；分数/档位/词数/timings 全部与响应一致。"""
        data = self._post()
        self.assertIsNotNone(data["scores"])
        rows = self._sql("SELECT * FROM pron_score_logs")
        self.assertEqual(len(rows), 1)
        row = dict(rows[0])
        self.assertEqual(row["user_id"], 1)
        self.assertEqual(row["band"], data["band"])
        self.assertEqual(row["content"], data["scores"]["content"])
        self.assertEqual(row["fluency"], data["scores"]["fluency"])
        self.assertEqual(row["stability"], data["scores"]["stability"])
        self.assertEqual(row["overall"], data["overall"])
        self.assertEqual(row["target_word_count"], 4)  # "Je vais au magasin" 归一化 4 词
        self.assertEqual(json.loads(row["timings_json"]), [
            {"start": 0.0, "end": 0.25},
            {"start": 0.5, "end": 0.7},
            {"start": 0.95, "end": 1.05},
            {"start": 1.3, "end": 1.8},
        ])
        self.assertTrue(row["created_at"])  # db.now_iso 口径非空

    def test_timings_privacy_no_text(self):
        """隐私红线：timings_json 除键名 start/end 外不得出现任何字母（含法语重音字母）。"""
        self._post()  # 目标句带法语词、ASR words 带 word 文本——落库必须全部丢弃
        tj = self._sql("SELECT timings_json FROM pron_score_logs")[0][0]
        letter_runs = set(re.findall(r"[a-zà-ÿ]+", tj, flags=re.IGNORECASE))
        self.assertLessEqual(letter_runs, {"start", "end"})  # 只允许两个 ASCII 键名
        self.assertNotRegex(tj, r"[à-ÿ]")  # 法语重音字母绝不出现（连键名都是纯 ASCII）
        for pair in json.loads(tj):  # 结构断言：恰 {start,end} 两键、值均为数值
            self.assertEqual(set(pair), {"start", "end"})
            for v in pair.values():
                self.assertIsInstance(v, (int, float))
                self.assertNotIsInstance(v, bool)

    def test_unsure_not_logged(self):
        """UNSURE（low_confidence / empty_text）→ scores=None → 不落库。"""
        self._post(asr_body=_asr_body(_fr_words(), low_confidence=True))
        self.assertEqual(
            self._sql("SELECT COUNT(*) FROM pron_score_logs")[0][0], 0)
        self._post(asr_body=_asr_body([]))  # 无转写词 → empty_text → UNSURE
        self.assertEqual(
            self._sql("SELECT COUNT(*) FROM pron_score_logs")[0][0], 0)

    def test_accumulates_per_attempt(self):
        """多次跟读各落一条（评分日志是流水，不覆盖）。"""
        self._post()
        self._post(target_text="Je vais au magasin ce matin")
        rows = self._sql("SELECT target_word_count FROM pron_score_logs ORDER BY id ASC")
        self.assertEqual([r[0] for r in rows], [4, 6])

    def test_init_tables_idempotent(self):
        """init_tables 重复执行不抛异常，表结构齐全（返回体不暴露任何文本列）。"""
        init_tables()
        init_tables()
        cols = [r[1] for r in self._sql("PRAGMA table_info(pron_score_logs)")]
        for c in ("id", "user_id", "content", "fluency", "stability", "overall", "band",
                  "timings_json", "target_word_count", "created_at"):
            self.assertIn(c, cols)

    def test_numeric_timings_drops_text_and_bad_rows(self):
        """提取器：丢弃 word/probability 文本字段，跳过坏时间戳行（非数值/nan）。"""
        words = _fr_words() + [
            {"word": "bad", "start": "oops", "end": 2.0},   # 非数值 → 跳过
            {"word": "half", "start": 1.0},                  # 缺 end → 跳过
            {"word": "nan", "start": float("nan"), "end": 2.0},  # nan → 跳过
        ]
        out = _numeric_timings(words)
        self.assertEqual(len(out), 4)
        self.assertTrue(all(set(p) == {"start", "end"} for p in out))
        self.assertEqual(out, [
            {"start": 0.0, "end": 0.25},
            {"start": 0.5, "end": 0.7},
            {"start": 0.95, "end": 1.05},
            {"start": 1.3, "end": 1.8},
        ])
        self.assertEqual(_numeric_timings([]), [])
        self.assertEqual(_numeric_timings(None), [])


if __name__ == "__main__":
    unittest.main()
