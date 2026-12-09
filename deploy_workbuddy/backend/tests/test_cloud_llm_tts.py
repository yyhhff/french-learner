"""沙箱云 LLM 文本入口 + 同进程 edge-tts 的最小自检（不联网、不占端口）。"""
import asyncio
import json
import os
import sys
import types
import unittest
from unittest import mock

import ai
from routers import chat as chat_router
from routers import translate as translate_router
from routers import tts as tts_router


class FakeRequest:
    def __init__(self, obj):
        self.obj = obj

    async def json(self):
        return self.obj


class FakeCommunicate:
    def __init__(self, text, voice):
        self.text = text
        self.voice = voice

    async def stream(self):
        yield {"type": "Word", "data": "ignored"}
        yield {"type": "audio", "data": b"ID3\x00"}
        yield {"type": "audio", "data": b"mp3"}


class CloudTextTests(unittest.TestCase):
    def setUp(self):
        self.key_patch = mock.patch.object(ai, "GLM_API_KEY", "")
        self.key_patch.start()
        self.addCleanup(self.key_patch.stop)

    def test_recast_prefers_cloud_text_and_keeps_shape(self):
        with mock.patch.object(ai, "_glm_post", side_effect=AssertionError("不应联网")):
            result = ai.recast(
                "unknown-scene", "Je veux un café.", [],
                llm_text="Bien sûr ! Je vous apporte un café.",
                llm_explanation="更自然地说 'voudrais'。",
                llm_cn="当然，我给您拿杯咖啡。",
            )
        self.assertEqual(result.ai_text, "Bien sûr ! Je vous apporte un café.")
        self.assertEqual(result.explanation, "更自然地说 'voudrais'。")
        self.assertEqual(result.cn, "当然，我给您拿杯咖啡。")
        self.assertEqual(
            set(result.to_dict()), {"ai_text", "recast_of", "explanation", "new_words"}
        )

    def test_recast_of_uses_user_text_as_authority(self):
        result = ai.recast(
            "unknown-scene", "Je veux un café.", [],
            llm_text="Je vous apporte un café.",
            llm_recast_of="Je voudrais un café",
        )
        self.assertEqual(result.recast_of, "Je veux un café.")

    def test_recast_falls_back_without_llm_text(self):
        local = ai.recast("unknown-scene", "Je veux un thé.", [])
        self.assertIn("voudrais", local.ai_text)
        overlaid = ai.recast("unknown-scene", "Bonjour", [], llm_explanation="你好")
        self.assertEqual(overlaid.explanation, "你好")

    def test_chat_cloud_shim_does_no_sqlite_write(self):
        body = {
            "scene_id": "cafe", "user_text": "Je veux un café.",
            "cloud_shim": True, "llm_text": "Bien sûr ! Je vous apporte un café.",
            "llm_explanation": "更自然一点。", "llm_error_tag": "agreement",
            "llm_recast_of": "Je veux un café",
        }
        forbidden = AssertionError("云模式不应写 SQLite")
        with mock.patch.object(chat_router.db, "get_scene", return_value={"id": "cafe"}), \
             mock.patch.object(chat_router.db, "add_dialogue_turn", side_effect=forbidden), \
             mock.patch.object(chat_router.db, "create_card", side_effect=forbidden), \
             mock.patch.object(chat_router.db, "record_skill_events", side_effect=forbidden), \
             mock.patch.object(chat_router.gamify, "award", side_effect=forbidden), \
             mock.patch.object(chat_router.grammar, "on_recast", side_effect=forbidden):
            resp = asyncio.run(chat_router.chat(FakeRequest(body), uid=1))
        payload = json.loads(resp.body)["data"]
        self.assertEqual(payload["error_tag"], "agreement")
        self.assertEqual(set(payload), {
            "ai_text", "recast_of", "explanation", "new_words", "error_tag",
        })
        self.assertEqual(payload["new_words"], [])

    def test_translate_prefers_cloud_translations(self):
        texts = ["Bonjour", "Merci"]
        with mock.patch.object(ai, "translate_to_zh", side_effect=AssertionError("不应联网")):
            self.assertEqual(
                translate_router.resolve_translations(texts, ["你好", "谢谢"]),
                ["你好", "谢谢"],
            )
            self.assertEqual(
                translate_router.resolve_translations(texts, [None, ""]), [None, None]
            )
        with mock.patch.object(ai, "translate_to_zh", return_value=["兜底", None]) as fallback:
            self.assertEqual(
                translate_router.resolve_translations(texts, ["仅一条"]), ["兜底", None]
            )
            fallback.assert_called_once_with(texts)

    def test_translate_parses_llm_text_content(self):
        texts = ["Bonjour", "Merci"]
        with mock.patch.object(ai, "translate_to_zh", side_effect=AssertionError("不应联网")):
            self.assertEqual(
                translate_router.resolve_translations(
                    texts, llm_text='{"translations":["你好","谢谢"]}'
                ),
                ["你好", "谢谢"],
            )
            self.assertEqual(
                translate_router.resolve_translations(texts, llm_text="not-json"),
                [None, None],
            )


class EdgeTtsTests(unittest.TestCase):
    def test_synth_edge_tts_and_endpoint(self):
        fake = types.ModuleType("edge_tts")
        fake.Communicate = FakeCommunicate
        with mock.patch.dict(sys.modules, {"edge_tts": fake}), \
             mock.patch.dict(os.environ, {"YAYA_ASR_INPROCESS": "1"}), \
             mock.patch.dict(os.environ, {"YAYA_TTS_VOICE": "fr-FR-EloiseNeural"}):
            self.assertEqual(
                asyncio.run(tts_router.synth_edge_tts("Bonjour")), b"ID3\x00mp3"
            )
            response = asyncio.run(tts_router.tts("Bonjour"))
            self.assertEqual(response.media_type, "audio/mpeg")
            self.assertEqual(response.body, b"ID3\x00mp3")

    def test_failure_raises_for_browser_fallback(self):
        with mock.patch.object(tts_router, "synth_edge_tts", side_effect=RuntimeError("boom")), \
             mock.patch.dict(os.environ, {"YAYA_ASR_INPROCESS": "1"}):
            with self.assertRaises(Exception):
                asyncio.run(tts_router.tts("Bonjour"))


if __name__ == "__main__":
    unittest.main()
