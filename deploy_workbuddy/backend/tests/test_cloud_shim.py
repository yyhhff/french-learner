"""云 shim 无状态 B 端点的最小自检：不联网、不占端口、不写 SQLite。"""
import asyncio
import json
import unittest
from contextlib import ExitStack
from unittest import mock

import ai
import db
import gamify
from routers import cards as cards_router
from routers import chat as chat_router
from routers import profile as profile_router
from routers import today as today_router


class FakeRequest:
    def __init__(self, body=None, query=None):
        self.obj = body if body is not None else {}
        self.raw = json.dumps(self.obj).encode("utf-8")
        self.query_params = query or {}

    async def body(self):
        return self.raw

    async def json(self):
        return self.obj


def data_of(resp):
    return json.loads(resp.body)["data"]


class StatelessEndpointsTests(unittest.TestCase):
    def test_review_with_state_is_pure_and_returns_new_state(self):
        state = {
            "repetitions": 1, "ease_factor": 2.5, "interval_days": 1,
            "next_due": "2026-12-01T00:00:00Z", "total_reviews": 3,
        }
        req = FakeRequest({"rating": 3, "state": state})
        with mock.patch.object(cards_router.db, "get_review_state", side_effect=AssertionError("不应读库")), \
             mock.patch.object(cards_router.db, "update_review", side_effect=AssertionError("不应写库")), \
             mock.patch.object(cards_router.gamify, "award", side_effect=AssertionError("不应写库")), \
             mock.patch.object(cards_router, "_record_skill_events", side_effect=AssertionError("不应写库")):
            out = data_of(asyncio.run(cards_router.review("7", req, uid=1)))
        self.assertEqual(out["state"]["repetitions"], 2)
        self.assertEqual(out["state"]["interval_days"], 6)
        self.assertEqual(out["state"]["total_reviews"], 4)
        self.assertEqual(out["interval_days"], 6)
        self.assertTrue(out["next_due"].endswith("Z"))

    def test_review_without_state_keeps_legacy_shape(self):
        state = {"repetitions": 0, "ease_factor": 2.5, "interval_days": 0}
        with mock.patch.object(cards_router.db, "get_review_state", return_value=state), \
             mock.patch.object(cards_router.db, "update_review"), \
             mock.patch.object(cards_router.gamify, "award"), \
             mock.patch.object(cards_router, "_record_skill_events"):
            out = data_of(asyncio.run(
                cards_router.review("7", FakeRequest({"rating": 4}), uid=1)
            ))
        self.assertEqual(set(out), {"next_due", "interval_days"})

    def test_profile_skills_with_events_is_pure(self):
        events = [
            {"skill": "vocabulary", "delta": 60, "source": "review"},
            {"skill": "vocabulary", "delta": 80, "source": "review"},
        ]
        with mock.patch.object(profile_router.db, "rebuild_skill_profile", side_effect=AssertionError("不应读库")), \
             mock.patch.object(profile_router.db, "count_skill_events", side_effect=AssertionError("不应读库")):
            out = data_of(asyncio.run(
                profile_router.profile_skills(uid=1, request=FakeRequest({
                    "events": events, "event_count": 9,
                }))
            ))
        self.assertEqual(out["event_count"], 9)
        self.assertEqual(out["items"][0]["skill"], "vocabulary")
        self.assertEqual(out["items"][0]["score"], 65.0)

    def test_achievements_with_stats_is_pure(self):
        req = FakeRequest({
            "stats": {"dialogue_count": 1, "total_cards": 0, "mastered_count": 0,
                      "review_count": 0, "read_count": 0, "streak_days": 0},
            "earned": [],
        })
        with mock.patch.object(profile_router.db, "evaluate_achievements", side_effect=AssertionError("不应写库")):
            out = data_of(asyncio.run(profile_router.achievements(uid=1, request=req)))
        self.assertEqual(out["new_codes"], ["first_chat"])
        self.assertEqual(out["new_unlocked"], ["first_chat"])
        self.assertEqual(out["unlocked_count"], 1)

    def test_today_with_shim_data_is_pure(self):
        payload = {
            "user": {"xp": 12, "streak_days": 3, "last_active_date": "", "cefr_level": "A1"},
            "due_count": 4, "reviewed_today": 1, "read_today": 0, "chat_today": 1,
            "xp_events_today": [{"source": "chat", "amount": 6}, {"source": "review", "amount": 6}],
            "xp_total": 12,
        }
        with mock.patch.object(today_router.gamify, "today_summary", side_effect=AssertionError("不应读库")):
            out = data_of(asyncio.run(today_router.today(uid=1, request=FakeRequest(payload))))
        self.assertEqual(out["xp"]["today"], 12)
        self.assertEqual(out["xp"]["total"], 12)
        self.assertEqual([t["key"] for t in out["tasks"]], ["review", "read", "chat"])
        self.assertEqual(out["tasks"][2]["target"], 3)
        # 纯函数与旧聚合共用 level_for_xp / _yaya_message，输出形状一致
        self.assertEqual(set(out), {"tasks", "xp", "streak", "yaya"})

    def test_today_supports_query_json_values(self):
        query = {
            "user": json.dumps({"xp": 0, "streak_days": 0,
                                "last_active_date": "", "cefr_level": "A2"}),
            "due_count": "0", "reviewed_today": "0", "read_today": "0",
            "chat_today": "0", "xp_events_today": "[]", "xp_total": "0",
        }
        with mock.patch.object(today_router.gamify, "today_summary", side_effect=AssertionError("不应读库")):
            out = data_of(asyncio.run(today_router.today(uid=1, request=FakeRequest(query=query))))
        self.assertEqual(out["xp"]["today"], 0)
        self.assertEqual(out["tasks"][2]["target"], 5)


class ChatCloudShimTests(unittest.TestCase):
    def setUp(self):
        self.key_patch = mock.patch.object(ai, "GLM_API_KEY", "")
        self.key_patch.start()
        self.addCleanup(self.key_patch.stop)

    @staticmethod
    def _body(cloud_shim: bool) -> dict:
        return {
            "scene_id": "cafe", "user_text": "Je veux un café.",
            "llm_text": "Bien sûr ! Je vous apporte un café.",
            "llm_explanation": "更自然一点。", "llm_error_tag": "agreement",
            "llm_recast_of": "Je veux un café", "cloud_shim": cloud_shim,
        }

    def _patched_writes(self, stack: ExitStack) -> dict:
        return {
            "add": stack.enter_context(mock.patch.object(chat_router.db, "add_dialogue_turn")),
            "award": stack.enter_context(mock.patch.object(chat_router.gamify, "award")),
            "skill": stack.enter_context(mock.patch.object(chat_router, "_record_skill_events")),
            "recast": stack.enter_context(mock.patch.object(
                chat_router.grammar, "on_recast", return_value=None
            )),
            "card": stack.enter_context(mock.patch.object(
                chat_router.db, "create_card", return_value={}
            )),
        }

    def test_cloud_shim_skips_all_sqlite_writes(self):
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(
                chat_router.db, "get_scene", return_value={"id": "cafe"}
            ))
            writes = self._patched_writes(stack)
            data = data_of(asyncio.run(chat_router.chat(
                FakeRequest(self._body(True)), uid=1
            )))
        for name, fn in writes.items():
            fn.assert_not_called()
        self.assertEqual(data["error_tag"], "agreement")
        self.assertTrue({
            "ai_text", "recast_of", "explanation", "new_words"
        }.issubset(data))

    def test_legacy_chat_still_calls_writes(self):
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(
                chat_router.db, "get_scene", return_value={"id": "cafe"}
            ))
            writes = self._patched_writes(stack)
            data = data_of(asyncio.run(chat_router.chat(
                FakeRequest(self._body(False)), uid=1
            )))
        self.assertEqual(writes["add"].call_count, 2)
        writes["award"].assert_called_once()
        writes["skill"].assert_called_once()
        writes["recast"].assert_called_once()
        self.assertTrue({
            "ai_text", "recast_of", "explanation", "new_words"
        }.issubset(data))


if __name__ == "__main__":
    unittest.main()
