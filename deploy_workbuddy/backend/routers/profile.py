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
import pronunciation
import srs

from common import *  # noqa: F403 — Wave 0 原样搬运，保持原单文件作用域的名称可见性

router = APIRouter()


@router.get("/api/profile")
async def profile(uid: int = Depends(current_uid)):
    data = db.get_profile(uid)
    if data is None:
        raise ApiError(50001, 500, "用户档案不存在")
    return ok(data)


@router.get("/api/profile/skills")
async def profile_skills(
    uid: int = Depends(current_uid), request: Request = None
):
    """TASK-0055 水平画像（懒计算）：读时全量重放事件流 → EWMA → 快照。

    云 shim 传入 events/event_count 时纯计算、零 SQLite 写；否则旧链路不变。
    §5.4：画像是"练习侧写"非官方 CEFR 判定；不改 cefr_level 本体。
    """
    body = await shim_body(request)
    events = body.get("events")
    if isinstance(events, list):
        count = body.get("event_count", len(events))
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            count = len(events)
        return ok({"items": db.calculate_skill_profile(events), "event_count": count})
    items = db.rebuild_skill_profile(uid)
    return ok({
        "items": items,
        "event_count": db.count_skill_events(uid),
    })


@router.get("/api/achievements")
async def achievements(
    uid: int = Depends(current_uid), request: Request = None
):
    """TASK-0058 成就 v1：云 shim 传统计与已解锁列表时纯判定；否则旧链路落库+加 XP。

    §5.3：服务端常量不下放；未解锁返回灰态给牵引感。
    """
    body = await shim_body(request)
    if isinstance(body.get("stats"), dict) and "earned" in body:
        result = db.calculate_achievements(body["stats"], body.get("earned"))
        return ok({
            "items": result["items"],
            "unlocked_count": result["unlocked_count"],
            "new_codes": result["new_codes"],
            "new_unlocked": result["new_codes"],  # 旧前端别名，保持兼容
        })
    result = db.evaluate_achievements(uid)
    return ok({
        "items": result["items"],
        "unlocked_count": result["unlocked_count"],
        "new_unlocked": result["new_codes"],
    })

@router.get("/api/retention")
async def retention(uid: int = Depends(current_uid)):
    """TASK-0060 留存激励 v1（UX_PROGRESS_PLAN §D）：纯读现有表聚合，零新表。

    接着上次 / 今日小目标 / streak 正向文案 / 微进步；文案禁负面词，失败静默降级。
    """
    data = db.get_retention(uid)
    return ok(data)

