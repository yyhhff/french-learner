"""v3.0 今日路由（TASK-0070）：GET /api/today 聚合今日三件事 + XP/等级 + streak + 呀呀态。

新端点一律写独立 router（MASTER_PLAN §4 文件边界）。只读聚合 + gamify 明细，
不新增写路径。
"""
from fastapi import APIRouter, Depends, Request

import gamify
from common import current_uid, ok, shim_body

router = APIRouter()


@router.get("/api/today")
async def today(uid: int = Depends(current_uid), request: Request = None):
    """今日首页数据体：任务三件事（复习/阅读/对话）+ XP/等级 + streak + 呀呀陪伴态。

    云 shim 传入聚合数据时纯计算、零 SQLite 读；否则走旧实时聚合链路。
    """
    body = await shim_body(request)
    shim_keys = (
        "user", "due_count", "reviewed_today", "read_today", "chat_today",
        "xp_events_today", "xp_total",
    )
    if any(k in body for k in shim_keys):
        return ok(gamify.today_summary_from_data(body))
    return ok(gamify.today_summary(uid))
