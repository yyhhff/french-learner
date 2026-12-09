import json
import logging
import os
import re
import string
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

import ai
import assessment
import db
import exam
import pronunciation
import srs

from common import *  # noqa: F403 — Wave 0 原样搬运，保持原单文件作用域的名称可见性

router = APIRouter()

DEFAULT_TTS_VOICE = "fr-FR-DeniseNeural"


async def synth_edge_tts(text: str, voice: str | None = None) -> bytes:
    """同进程用 edge-tts 合成法语 MP3；按需导入，失败抛异常由调用方降级。"""
    import edge_tts  # 延迟导入：未安装/非沙箱模式下不影响应用启动

    chosen = (voice or os.environ.get("YAYA_TTS_VOICE") or DEFAULT_TTS_VOICE).strip()
    chunks: list[bytes] = []
    async for chunk in edge_tts.Communicate(text, chosen).stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    audio = b"".join(chunks)
    if not audio:
        raise RuntimeError("edge-tts 返回空音频")
    return audio


def _audio_response(audio: bytes) -> Response:
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=604800"},
    )


@router.get("/api/tts")
async def tts(text: str = ""):
    """转发文本到本地语音服务合成高质量法语朗读（mp3 音频流）。

    语音服务不可用/失败时抛 ApiError，前端据此回退浏览器 SpeechSynthesis，
    绝不因为朗读失败中断对话。
    """
    text = (text or "").strip()
    if not text:
        raise ApiError(40001, 400, "空文本")
    # 公网零成本模式：同一 Python 进程内用 edge-tts 合成；失败才让前端走
    # SpeechSynthesis 兜底，避免每次朗读白等 30 秒再降级。
    if os.environ.get("YAYA_ASR_INPROCESS", "") == "1":
        try:
            audio = await synth_edge_tts(text)
        except Exception as exc:  # noqa: BLE001 — 朗读失败绝不中断对话
            logger.warning("edge-tts 同进程合成失败，交浏览器兜底：%s", exc)
            raise ApiError(50001, 500, "浏览器朗读")
        return _audio_response(audio)
    qs = urllib.parse.urlencode({"text": text})
    try:
        with urllib.request.urlopen(
            ASR_SERVICE_URL + "/tts?" + qs, timeout=30
        ) as resp:
            audio = resp.read()
    except urllib.error.HTTPError as exc:
        raise ApiError(50001, 500, f"语音合成失败（语音服务返回 {exc.code}）")
    except Exception as exc:  # noqa: BLE001
        logger.warning("语音合成服务不可用：%s", exc)
        raise ApiError(50001, 500, "语音合成服务暂不可用")
    if not audio:
        raise ApiError(50001, 500, "朗读音频为空")
    return _audio_response(audio)

