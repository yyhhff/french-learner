"""画像难度自适应推荐自检：听力推荐 / 场景推荐。

运行：cd backend && python -X utf8 -m unittest tests.test_recommend -v
零新增依赖（unittest 标准库）；db 读写全部 mock，绝不触碰主库。
"""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import db  # noqa: E402
from common import ApiError  # noqa: E402
from routers.chat import scene_recommend  # noqa: E402
from routers.listen import listen_recommend  # noqa: E402


def _data(resp) -> dict:
    return json.loads(resp.body)["data"]


def _text(tid: str, level: str, order: int) -> dict:
    return {
        "id": tid, "title": tid, "topic": "测试主题", "cefr_level": level,
        "format": "dialogue", "sort_order": order,
    }


def _scene(sid: str, level: str, order: int) -> dict:
    return {
        "id": sid, "title": sid, "description": "测试场景", "emoji": "X",
        "color": "#000", "cefr_level": level, "sort_order": order,
    }


class TestListenRecommend(unittest.TestCase):
    def test_hits_target_level_and_excludes(self):
        texts = [_text("a1", "A1", 0), _text("a2", "A2", 1),
                 _text("b1a", "B1", 2), _text("b1b", "B1", 3)]
        with mock.patch.object(db, "get_profile", return_value={"cefr_level": "A2"}), \
                mock.patch.object(db, "get_all_input_texts", return_value=texts), \
                mock.patch.object(db, "get_input_words", return_value=[]), \
                mock.patch.object(db, "get_mastered_words", return_value=set()):
            data = _data(asyncio.run(listen_recommend(exclude_ids="b1a", limit="1")))
        self.assertEqual(data["target_level"], "B1")
        self.assertEqual(data["reason"], "level_only_fallback")
        self.assertEqual(data["text"]["id"], "b1b")  # 排除 b1a 后命中下一篇 B1
        self.assertEqual(set(data["text"]), {"id", "title", "topic", "cefr_level", "format"})

    def test_a1_stays_a1(self):
        texts = [_text("a1", "A1", 0), _text("a2", "A2", 1)]
        with mock.patch.object(db, "get_profile", return_value={"cefr_level": "A1"}), \
                mock.patch.object(db, "get_all_input_texts", return_value=texts), \
                mock.patch.object(db, "get_input_words", return_value=[]), \
                mock.patch.object(db, "get_mastered_words", return_value=set()):
            data = _data(asyncio.run(listen_recommend()))
        self.assertEqual(data["target_level"], "A1")
        self.assertEqual(data["text"]["cefr_level"], "A1")

    def test_coverage_path_and_reason(self):
        # 覆盖率同 input.py 口径：0.75 得 3 分，可盖过一级 level 差距
        texts = [_text("b1", "B1", 0), _text("a2", "A2", 1)]
        words = {
            "b1": [{"word": "bonjour"}],
            "a2": [{"word": "bonjour"}, {"word": "merci"},
                   {"word": "chat"}, {"word": "chien"}],
        }
        with mock.patch.object(db, "get_profile", return_value={"cefr_level": "A2"}), \
                mock.patch.object(db, "get_all_input_texts", return_value=texts), \
                mock.patch.object(db, "get_input_words", side_effect=lambda tid: words[tid]), \
                mock.patch.object(db, "get_mastered_words", return_value={"bonjour", "merci", "chat"}):
            data = _data(asyncio.run(listen_recommend()))
        self.assertEqual(data["reason"], "level_and_coverage")
        self.assertEqual(data["text"]["id"], "a2")

    def test_no_candidate(self):
        texts = [_text("b1", "B1", 0)]
        with mock.patch.object(db, "get_profile", return_value={"cefr_level": "A2"}), \
                mock.patch.object(db, "get_all_input_texts", return_value=texts):
            data = _data(asyncio.run(listen_recommend(exclude_ids="b1")))
        self.assertEqual(data, {"text": None, "target_level": "B1", "reason": "no_candidate"})

    def test_bad_limit_returns_40001(self):
        with mock.patch.object(db, "get_profile", return_value={"cefr_level": "A2"}), \
                mock.patch.object(db, "get_all_input_texts", return_value=[]):
            for bad in ("0", "11", "abc", "1.5"):
                with self.subTest(limit=bad), self.assertRaises(ApiError) as cm:
                    asyncio.run(listen_recommend(limit=bad))
                self.assertEqual(cm.exception.code, 40001)
                self.assertEqual(cm.exception.http_status, 400)
            # 合法边界值不抛错
            self.assertEqual(_data(asyncio.run(listen_recommend(limit="10")))["reason"],
                             "no_candidate")


class TestSceneRecommend(unittest.TestCase):
    SCENES = [_scene("cafe", "A2", 0), _scene("street", "A2", 1),
              _scene("office", "B1", 2), _scene("doctor", "B1", 3)]

    def _run(self, scenes=None, level="A2", exclude_id=None):
        with mock.patch.object(db, "get_profile", return_value={"cefr_level": level}), \
                mock.patch.object(db, "list_scenes", return_value=self.SCENES if scenes is None else scenes):
            return _data(asyncio.run(scene_recommend(exclude_id=exclude_id)))

    def test_hits_target_level_and_excludes(self):
        data = self._run(exclude_id="office")
        self.assertEqual(data["target_level"], "B1")
        self.assertEqual(data["reason"], "level_based")
        self.assertEqual(data["scene"]["id"], "doctor")  # 排除 office 后命中下一篇 B1
        self.assertEqual(set(data["scene"]),
                         {"id", "title", "description", "emoji", "color", "cefr_level"})

    def test_exclude_current_scene(self):
        self.assertEqual(self._run(exclude_id="doctor")["scene"]["id"], "office")

    def test_no_candidate(self):
        data = self._run(scenes=[_scene("cafe", "A2", 0)], exclude_id="cafe")
        self.assertEqual(data, {"scene": None, "target_level": "B1", "reason": "no_candidate"})

    def test_a1_profile_no_crash(self):
        # 当前 4 个场景无 A1，全部同分，按 sort_order 取首个，不应 500
        data = self._run(level="A1")
        self.assertEqual(data["target_level"], "A1")
        self.assertEqual(data["reason"], "level_based")
        self.assertEqual(data["scene"]["id"], "cafe")

    def test_missing_profile_fallback(self):
        with mock.patch.object(db, "get_profile", return_value=None), \
                mock.patch.object(db, "list_scenes", return_value=self.SCENES):
            data = _data(asyncio.run(scene_recommend()))
        self.assertEqual(data["target_level"], "A1")


if __name__ == "__main__":
    unittest.main()
