"""家庭组 API：创建 / 加入 / 退出 / 信息 / 成员 / 免密互切。

切换成员必须走后端：session cookie 是 HttpOnly，JS 无法自行伪造。
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Request

import auth
import db
import deps
from common import ApiError, json_body, ok

router = APIRouter()

_SESSION_MAX_AGE = 2592000
_COOKIE_PATH = "/"


def _invite_code() -> str:
    return secrets.token_urlsafe(9)


@router.post("/api/families")
async def create_family(request: Request, uid: int = Depends(deps.current_user_id)):
    me = db.get_user_auth(uid)
    if me is None:
        raise ApiError(40103, 401, "账号不存在，请重新登录～")
    if me["family_id"] is not None:
        raise ApiError(40301, 403, "你已经在一个家庭组里啦，先退出再加入～")
    body = await json_body(request)
    name = body.get("name") or "我的家庭"
    if not isinstance(name, str) or not name.strip():
        raise ApiError(40001, 400, "家庭组名字不能为空哦～")
    name = name.strip()
    invite = _invite_code()
    family_id = db.create_family(uid, name, invite)
    return ok({"family_id": family_id, "name": name, "invite_code": invite})


@router.post("/api/families/join")
async def join_family(request: Request, uid: int = Depends(deps.current_user_id)):
    me = db.get_user_auth(uid)
    if me is None:
        raise ApiError(40103, 401, "账号不存在，请重新登录～")
    if me["family_id"] is not None:
        raise ApiError(40301, 403, "你已经在家庭组里啦，先退出再加入～")
    body = await json_body(request)
    invite_code = body.get("invite_code")
    if not isinstance(invite_code, str) or not invite_code.strip():
        raise ApiError(40001, 400, "请填邀请码～")
    if not db.join_family(uid, invite_code.strip()):
        raise ApiError(40001, 400, "邀请码不对或已失效，再确认一下～")
    return ok({"family": db.get_family(uid)})


@router.post("/api/families/leave")
async def leave_family(uid: int = Depends(deps.current_user_id)):
    if not db.leave_family(uid):
        raise ApiError(40301, 403, "你还没加入家庭组哦～")
    return ok({"ok": True})


@router.get("/api/families")
async def get_my_family(uid: int = Depends(deps.current_user_id)):
    return ok({"family": db.get_family(uid)})


@router.get("/api/families/members")
async def family_members(uid: int = Depends(deps.current_user_id)):
    me = db.get_user_auth(uid)
    family_id = (me or {}).get("family_id")
    members = db.list_family_members(family_id)
    return ok({"members": members, "count": len(members)})


@router.post("/api/families/switch")
async def switch_member(request: Request, uid: int = Depends(deps.current_user_id)):
    body = await json_body(request)
    target_id = body.get("user_id")
    if not isinstance(target_id, int) or isinstance(target_id, bool):
        raise ApiError(40001, 400, "请选择要切换的成员～")

    me = db.get_user_auth(uid)
    target = db.get_user_auth(target_id)
    if me is None or target is None:
        raise ApiError(40301, 403, "成员不存在，没法切换哦～")
    # 两人都必须已加入同一个家庭组；family_id=None 不能互切
    family_id = me["family_id"]
    if family_id is None or target["family_id"] != family_id:
        raise ApiError(40301, 403, "只能切换到同一家庭组的成员～")

    old_token = request.cookies.get("yaya_session")
    auth.delete_session(old_token)
    session_token = auth.create_session(target_id)
    csrf_token = auth.make_token()
    response = ok({"user": target, "csrf_token": csrf_token})
    secure = deps.cookie_secure(request)
    response.set_cookie(
        "yaya_session", session_token, httponly=True, secure=secure,
        samesite="lax", max_age=_SESSION_MAX_AGE, path=_COOKIE_PATH,
    )
    response.set_cookie(
        "yaya_csrf", csrf_token, httponly=False, secure=secure,
        samesite="lax", max_age=_SESSION_MAX_AGE, path=_COOKIE_PATH,
    )
    return response
