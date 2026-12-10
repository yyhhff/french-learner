"""TASK-0116：/api/chat 成功响应必须带字符串型 user_turn_id（VN step 回表硬前置）。

运行：cd backend && python -X utf8 -m unittest tests.test_chat_user_turn_id -v
零新增依赖；db / ai / gamify / grammar 全 mock，绝不触碰主库或 LLM。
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

import ai  # noqa: E402
import db  # noqa: E402
import gamify  # noqa: E402
import grammar  # noqa: E402
from routers.chat import chat  # noqa: E402


class FakeRequest:
    """json_body 只调 await request.json()——最小桩即可驱动路由协程。"""

    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _data(resp) -> dict:
    return json.loads(resp.body)["data"]


class TestChatUserTurnId(unittest.TestCase):
    PAYLOAD = {"scene_id": "cafe", "user_text": "bonjour", "history": []}

    def _run(self):
        result = ai.ChatResult(ai_text="Bonjour !", recast_of=None, explanation=None)
        with mock.patch.object(db, "get_scene", return_value={"id": "cafe"}), \
                mock.patch.object(ai, "recast", return_value=result), \
                mock.patch.object(db, "add_dialogue_turn", side_effect=[
                    {"id": 42, "role": "user"},
                    {"id": 43, "role": "assistant"},
                ]) as add_turn, \
                mock.patch.object(gamify, "award"), \
                mock.patch.object(db, "record_skill_events"), \
                mock.patch.object(grammar, "on_recast", return_value=None):
            resp = asyncio.run(chat(FakeRequest(dict(self.PAYLOAD)), uid=1))
        return _data(resp), add_turn

    def test_response_has_string_user_turn_id(self):
        data, add_turn = self._run()
        self.assertEqual(add_turn.call_count, 2)
        self.assertEqual(add_turn.call_args_list[0].kwargs["role"], "user")
        self.assertIn("user_turn_id", data)
        self.assertEqual(data["user_turn_id"], "42")
        self.assertIsInstance(data["user_turn_id"], str)

    def test_existing_fields_unchanged(self):
        # 增量字段不得改变既有响应结构
        data, _ = self._run()
        self.assertEqual(data["ai_text"], "Bonjour !")
        self.assertIsNone(data["recast_of"])
        self.assertIsNone(data["explanation"])
        self.assertEqual(data["new_words"], [])
        self.assertNotIn("grammar_card", data)


if __name__ == "__main__":
    unittest.main()
