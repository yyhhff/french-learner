import json
import logging
import os
import re
import string
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse, Response

import ai
import assessment
import db
import exam
import gamify
import grammar
import pronunciation
import srs

from common import *  # noqa: F403 — Wave 0 原样搬运，保持原单文件作用域的名称可见性

router = APIRouter()


@router.get("/api/health")
async def health():
    return ok({"status": "ok", "version": "1.0.0", "time": db.now_iso()})


@router.get("/api/scenes")
async def scenes():
    return ok(db.list_scenes())


# ---- 画像难度自适应场景推荐（场景无覆盖率概念，只按 CEFR level 打分）

def _scene_level_score(level, current: str, target: str) -> int:
    """target 级 3 / current 级 1 / 超纲 -2 / 低于 current -1（与 input.py 同口径）。"""
    if level == target:
        return 3
    if level == current:
        return 1
    li = db.CEFR_ORDER.index(level) if level in db.CEFR_ORDER else 0
    ti = db.CEFR_ORDER.index(target) if target in db.CEFR_ORDER else 0
    ci = db.CEFR_ORDER.index(current) if current in db.CEFR_ORDER else 0
    if li > ti:
        return -2
    if li < ci:
        return -1
    return 0


def _scene_current_and_target(user_id: int = db.DEFAULT_USER_ID) -> tuple[str, str]:
    """画像等级 → (current, target)；A1 留 A1，其余升一级。"""
    profile = db.get_profile(user_id) or {}
    current = profile.get("cefr_level")
    if current not in db.CEFR_ORDER:
        current = "A1"
    idx = max(0, db.CEFR_ORDER.index(current))
    target = "A1" if current == "A1" else db.CEFR_ORDER[min(idx + 1, len(db.CEFR_ORDER) - 1)]
    return current, target


# 注意：必须声明在 /api/scenes/{scene_id} 之前，否则 "recommend" 会被动态段吞掉
@router.get("/api/scenes/recommend")
async def scene_recommend(
    exclude_id: str | None = None, uid: int = Depends(current_uid)
):
    """对话推荐卡：按画像 CEFR 挑下一级场景直接开聊；无覆盖率概念，reason 如实写 level_based。"""
    uid = resolve_uid(uid)
    excluded = (exclude_id or "").strip()
    current, target = _scene_current_and_target(uid)

    scenes = [s for s in db.list_scenes() if s["id"] != excluded]
    if not scenes:
        return ok({"scene": None, "target_level": target, "reason": "no_candidate"})

    scenes.sort(key=lambda s: (
        -_scene_level_score(s["cefr_level"], current, target),
        s["sort_order"], s["id"],
    ))
    s = scenes[0]
    scene = {
        "id": s["id"], "title": s["title"], "description": s["description"],
        "emoji": s["emoji"], "color": s["color"], "cefr_level": s["cefr_level"],
    }
    return ok({"scene": scene, "target_level": target, "reason": "level_based"})


@router.get("/api/scenes/{scene_id}")
async def scene_detail(scene_id: str):
    scene = db.get_scene(scene_id)
    if scene is None:
        raise ApiError(40401, 404, f"场景不存在：{scene_id}")
    data = dict(scene)
    data["start_dialogue"] = db.get_start_dialogue(scene_id)
    return ok(data)

def _record_skill_events(events: list, user_id: int | None = None) -> None:
    """TASK-0055：画像事件只写流水不更新画像（懒计算）；失败不阻塞主流程。"""
    try:
        db.record_skill_events(user_id or db.DEFAULT_USER_ID, events)
    except Exception:  # noqa: BLE001 — 画像是增益功能，任何异常都不影响提交本身
        pass


@router.post("/api/chat")
async def chat(request: Request, uid: int = Depends(current_uid)):
    body = await json_body(request)

    scene_id = body.get("scene_id")
    if not isinstance(scene_id, str) or not scene_id.strip():
        raise ApiError(40001, 400, "缺少必填字段 scene_id")
    scene_id = scene_id.strip()
    if db.get_scene(scene_id) is None:
        raise ApiError(40401, 404, f"场景不存在：{scene_id}")

    raw_text = body.get("user_text")
    if not isinstance(raw_text, str):
        raise ApiError(40001, 400, "缺少必填字段 user_text")
    user_text = normalize_user_text(raw_text)
    if not user_text:
        raise ApiError(40001, 400, "user_text 不能为空")
    if len(user_text) > 500:
        raise ApiError(40001, 400, "user_text 长度不能超过 500")

    history = body.get("history", [])
    if history is None:
        history = []
    if not isinstance(history, list):
        raise ApiError(40001, 400, "history 必须是数组")
    history = history[-10:]

    # 重述（纠错永远不是错误；recast 内部已对 LLM 失败做降级）
    result = ai.recast(scene_id, user_text, history, uid)

    user_id = uid
    user_turn = db.add_dialogue_turn(
        user_id=user_id,
        scene_id=scene_id,
        role="user",
        fr=user_text,
        cn="（你刚说的）",
    )
    is_correction = bool(result.recast_of)
    db.add_dialogue_turn(
        user_id=user_id,
        scene_id=scene_id,
        role="assistant",
        fr=result.ai_text,
        cn="（呀呀的自然重述）" if is_correction else "（呀呀的回应）",
        recast_of=result.recast_of,
        explanation=result.explanation,
        is_correction=is_correction,
    )
    # TASK-0070 v3.0：XP 统一走 gamify.award（对话 3xp/轮、日封顶 30，内含 streak 更新）
    gamify.award("chat", 3, detail=scene_id, user_id=user_id)

    # TASK-0055 口语信号（弱信号 α=0.15）：流利度按"开口即练习"，语法按是否被重述纠错
    _record_skill_events([
        ("speaking", 70 if not is_correction else 55, "chat", scene_id),
        ("fluency", 65, "chat", scene_id),
        ("grammar", 65 if not is_correction else 45, "chat", scene_id),
    ], uid)

    # TASK-0078 v3.3：recast 纠错轮落语法错误画像；同类第 3 次 → 响应附 grammar_card
    # （on_recast 内部吞异常永不抛，画像失败不影响对话主流程）
    payload = result.to_dict()
    grammar_card = grammar.on_recast(user_id, scene_id, user_text, result)
    if grammar_card:
        payload["grammar_card"] = grammar_card
    # TASK-0116：回传 user turn id，供 VN step 按 dialogue_turn_ids 回表取权威文本
    payload["user_turn_id"] = str(user_turn["id"])

    return ok(payload)


@router.get("/api/chat/history")
async def chat_history(
    scene_id: str | None = None,
    limit: str | None = None,
    uid: int = Depends(current_uid),
):
    """TASK-0040：读回真实对话历史（排除种子预置行），供前端进入场景时恢复。"""
    scene_id = (scene_id or "").strip() or None
    if scene_id and db.get_scene(scene_id) is None:
        raise ApiError(40401, 404, f"场景不存在：{scene_id}")
    n = _parse_int_param(limit, "limit", 50, 1, 200)
    items = db.list_dialogue_history(user_id=uid, scene_id=scene_id, limit=n)
    return ok({"items": items, "has_more": len(items) == n})


@router.delete("/api/chat/history")
async def chat_history_clear(
    scene_id: str | None = None, uid: int = Depends(current_uid)
):
    """重置对话：清除该场景的持久化对话轮（保留种子开场白）。scene_id 缺省时清全部场景。"""
    scene_id = (scene_id or "").strip() or None
    if scene_id and db.get_scene(scene_id) is None:
        raise ApiError(40401, 404, f"场景不存在：{scene_id}")
    deleted = db.clear_dialogue_history(user_id=uid, scene_id=scene_id)
    return ok({"deleted": deleted})

