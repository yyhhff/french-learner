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


def resolve_translations(texts: list, llm_translations=None, llm_text=None) -> list:
    """云 LLM 译文优先：llm_text 原文走严格 JSON 解析；也可直接传等长数组。

    llm_text 解析失败 → 各位置 null；llm_translations 非法/长度不符 → 回退 ai.translate_to_zh。绝不抛 500。
    """
    if isinstance(llm_text, str) and llm_text.strip():
        try:
            return ai._parse_translation_content(llm_text, len(texts))
        except Exception as exc:  # noqa: BLE001 — 云结果异常不阻断对话，也不再白跑本地 LLM
            logger.warning("云 LLM 译文解析失败，按位置返回 null：%s", exc)
            return [None] * len(texts)
    if isinstance(llm_translations, list) and len(llm_translations) == len(texts):
        out = []
        valid = True
        for item in llm_translations:
            if item is None:
                out.append(None)
            elif isinstance(item, str):
                out.append(item.strip() or None)
            else:
                valid = False
                break
        if valid:
            return out
    return ai.translate_to_zh(texts)


@router.post("/api/translate")
async def translate(request: Request):
    """批量法语→中文，给对话气泡配译文。失败不抛 500，对应位置返回 null。"""
    body = await json_body(request)
    texts = body.get("texts")
    if not isinstance(texts, list) or not texts:
        raise ApiError(40001, 400, "缺少必填字段 texts（非空数组）")
    if len(texts) > 10:
        raise ApiError(40001, 400, "一次最多翻译 10 条")
    for t in texts:
        if not isinstance(t, str) or len(t) > 500:
            raise ApiError(40001, 400, "texts 每项必须是 500 字以内的字符串")
    return ok({
        "translations": resolve_translations(
            texts, body.get("llm_translations"), body.get("llm_text")
        )
    })

