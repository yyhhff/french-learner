"""认证 API：注册 / 登录 / 会话 / 邮箱验证 / 找回与修改密码。

错误码沿用 common.py 的内联数字风格（项目未定义错误码常量）：
40101 凭证错误、40103 会话失效、40301 无权限/未验证、40901 邮箱已注册、42901 限流。
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

import auth
import db
import deps
from common import ApiError, json_body, ok

router = APIRouter()

_SESSION_MAX_AGE = 2592000  # 30 天
_COOKIE_PATH = "/"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _request_base(request: Request) -> str:
    """反代下生成外链用真实公网 origin，避免 verification/reset 链接变成 http 或内网地址。"""
    proto = (
        request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        or request.url.scheme
    )
    host = (
        request.headers.get("x-forwarded-host", "").split(",")[0].strip()
        or request.headers.get("host", "")
        or request.url.netloc
    )
    return f"{proto}://{host}".rstrip("/")


def _set_session_cookies(response, session_token: str, csrf_token: str, secure: bool = True) -> None:
    """session 为 HttpOnly；csrf 非 HttpOnly 供前端读取后塞进 X-CSRF-Token。
    secure 按请求协议自适应：HTTPS 加 Secure，本地 HTTP 预览放行（否则 cookie 不被回传）。"""
    response.set_cookie(
        "yaya_session", session_token, httponly=True, secure=secure,
        samesite="lax", max_age=_SESSION_MAX_AGE, path=_COOKIE_PATH,
    )
    response.set_cookie(
        "yaya_csrf", csrf_token, httponly=False, secure=secure,
        samesite="lax", max_age=_SESSION_MAX_AGE, path=_COOKIE_PATH,
    )


@router.post("/api/auth/register")
async def register(request: Request):
    body = await json_body(request)
    email = auth.normalize_email(body.get("email"))
    password = body.get("password")
    auth.validate_password(password)
    username = body.get("username") or None
    cefr = body.get("cefr_level") or None
    target = body.get("target_level") or None

    if db.get_user_by_email(email) is not None:
        raise ApiError(40901, 409, "这个邮箱已经注册过啦～")
    password_hash = auth.hash_password(password)
    try:
        uid = db.create_user(email, password_hash, username, cefr, target)
    except sqlite3.IntegrityError:
        raise ApiError(40901, 409, "这个邮箱已经注册过啦～")

    # 邮箱未配置 SMTP 时静默跳过（注册/登录照常可用，只是发不出验证信）
    verify_token = auth.create_auth_token(uid, "email_verify")
    link = f"{_request_base(request)}/api/auth/verify?token={verify_token}"
    auth.send_mail(
        email,
        "呀呀法语 · 验证邮箱",
        f"点这里验证邮箱（30 分钟内有效，一次性）：\n{link}\n\n—— 呀呀法语 YaYa",
    )
    return ok({"user_id": uid, "email": email, "email_verified": False})


@router.post("/api/auth/login")
async def login(request: Request):
    body = await json_body(request)
    email = auth.normalize_email(body.get("email"))
    password = body.get("password")
    ip = _client_ip(request)

    auth.check_login_limit(email, ip)
    row = db.get_user_by_email(email)
    if row is None or not auth.verify_password(password, row.get("password_hash")):
        auth.note_login_failure(email, ip)
        raise ApiError(40101, 401, "邮箱或密码不对哦～")
    auth.clear_login_failures(email, ip)

    uid = int(row["id"])
    session_token = auth.create_session(uid)
    csrf_token = auth.make_token()
    user = db.get_user_auth(uid)
    response = ok({
        "user": user,
        "csrf_token": csrf_token,
        "must_change_password": bool(row["must_change_password"]),
    })
    _set_session_cookies(response, session_token, csrf_token, deps.cookie_secure(request))
    return response


@router.post("/api/auth/logout")
async def logout(request: Request):
    token = request.cookies.get("yaya_session")
    if not token:
        raise ApiError(40103, 401, "先登录一下哦～")
    auth.delete_session(token)
    response = ok({"ok": True})
    response.delete_cookie("yaya_session", path=_COOKIE_PATH)
    response.delete_cookie("yaya_csrf", path=_COOKIE_PATH)
    return response


@router.get("/api/auth/me")
async def me(uid: int = Depends(deps.current_user_id)):
    user = db.get_user_auth(uid)
    if user is None:
        raise ApiError(40103, 401, "账号不存在，请重新登录～")
    return ok(user)


@router.get("/api/auth/verify")
async def verify(token: str = ""):
    uid = auth.consume_auth_token(token, "email_verify")
    if uid is None:
        raise ApiError(40001, 400, "验证链接无效或已过期，请重新发送～")
    db.set_email_verified(uid)
    # 邮箱里点开是网页而非 API 调用：给一页温柔提示并跳回首页（§7「网页跳转」）
    return HTMLResponse(
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta http-equiv=\"refresh\" content=\"2;url=/?verified=1\">"
        "<title>验证成功 · 呀呀法语</title></head>"
        "<body style=\"font-family:system-ui;text-align:center;padding:4rem\">"
        "<h2>邮箱验证好啦 🌱</h2><p>马上回到呀呀……</p>"
        "<a href=\"/?verified=1\">点这里继续</a></body></html>"
    )


@router.post("/api/auth/email/resend")
async def resend_email(request: Request, uid: int = Depends(deps.current_user_id)):
    user = db.get_user_auth(uid)
    email = (user or {}).get("email")
    if not email:
        raise ApiError(40301, 403, "还没绑定邮箱，没法发验证信哦～")
    auth.check_login_limit("resend:" + email, _client_ip(request))
    token = auth.create_auth_token(uid, "email_verify")
    link = f"{_request_base(request)}/api/auth/verify?token={token}"
    sent = auth.send_mail(
        email,
        "呀呀法语 · 重新验证邮箱",
        f"点这里验证邮箱（30 分钟内有效，一次性）：\n{link}\n\n—— 呀呀法语 YaYa",
    )
    if not sent:
        # 未配置 SMTP 不算失败：保证本地/家庭局域网部署不卡住用户
        return ok({"ok": True, "delivered": False})
    auth.note_login_failure("resend:" + email, _client_ip(request))
    return ok({"ok": True, "delivered": True})


@router.post("/api/auth/password/forgot")
async def forgot_password(request: Request):
    body = await json_body(request)
    email = auth.normalize_email(body.get("email"))
    row = db.get_user_by_email(email)
    if row is not None:
        token = auth.create_auth_token(int(row["id"]), "password_reset")
        link = f"{_request_base(request)}/reset.html?token={token}"
        auth.send_mail(
            email,
            "呀呀法语 · 重置密码",
            f"点这里重置密码（30 分钟内有效，一次性）：\n{link}\n\n"
            "如果不是你本人操作，忽略这封邮件就好～\n\n—— 呀呀法语 YaYa",
        )
    # 恒定响应，防账号枚举：邮箱是否存在都返回 ok
    return ok({"ok": True})


@router.post("/api/auth/password/reset")
async def reset_password(request: Request):
    body = await json_body(request)
    token = body.get("token")
    new_password = body.get("new_password")
    auth.validate_password(new_password)
    uid = auth.consume_auth_token(token, "password_reset")
    if uid is None:
        raise ApiError(40103, 401, "重置链接无效或已过期，请重新申请～")
    db.set_user_password(uid, auth.hash_password(new_password))
    auth.delete_user_sessions(uid)  # 踢掉所有设备
    return ok({"ok": True})


@router.post("/api/auth/password/change")
async def change_password(request: Request, uid: int = Depends(deps.current_user_id)):
    body = await json_body(request)
    old_password = body.get("old_password")
    new_password = body.get("new_password")

    user = db.get_user_auth(uid)
    if user is None:
        raise ApiError(40103, 401, "账号不存在，请重新登录～")
    if not user["email"]:
        raise ApiError(40301, 403, "还没绑定邮箱，暂时不能改密码哦～")
    row = db.get_user_by_email(user["email"])
    if row is None or not auth.verify_password(old_password, row.get("password_hash")):
        raise ApiError(40101, 401, "旧密码不对哦～")
    # 迁移账号 must_change_password=true 时豁免邮箱验证，避免死锁（§8.4）
    if not user["email_verified"] and not user["must_change_password"]:
        raise ApiError(40301, 403, "先验证邮箱，再来改密码吧～")
    auth.validate_password(new_password)

    db.set_user_password(uid, auth.hash_password(new_password))
    auth.delete_user_sessions(uid)  # 改密后所有设备重新登录
    return ok({"ok": True})
