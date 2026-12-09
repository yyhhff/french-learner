"""FastAPI 身份依赖：cookie 会话 → user_id。

第三个角色做全站数据隔离时，端点签名加 `uid: int = Depends(current_user_id)`，
拿到的就是当前登录用户；不再用 X-User-Id 头。
"""
from __future__ import annotations

from fastapi import Request

import auth
from common import ApiError

SESSION_COOKIE = "yaya_session"


def current_user_id(request: Request) -> int:
    """未登录/会话过期一律 ApiError(40103, 401, "先登录一下哦～")。"""
    token = request.cookies.get(SESSION_COOKIE)
    uid = auth.get_session_user(token)
    if uid is None:
        raise ApiError(40103, 401, "先登录一下哦～")
    return uid


def optional_user_id(request: Request) -> int | None:
    """公开端点（health 等）用：没登录返回 None，不抛。"""
    return auth.get_session_user(request.cookies.get(SESSION_COOKIE))


def cookie_secure(request: Request) -> bool:
    """HTTPS 才给 cookie 加 Secure；本地 HTTP 预览（8001）必须放行，
    否则浏览器不回传 cookie，登录完立刻变回未登录。兼容反代 X-Forwarded-Proto。"""
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if forwarded == "https":
        return True
    return request.url.scheme == "https"


__all__ = ["current_user_id", "optional_user_id", "cookie_secure", "SESSION_COOKIE"]
