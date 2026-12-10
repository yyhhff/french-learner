"""云 API 同域转发：SDK 请求走本站 /api/cloudrelay，服务端转到已开云服务的云应用。

背景：页面发布在旧应用域名（yaya-french），云服务在新应用域名（yaya-french-cloud），
平台按客户端 Origin 白名单拒绝跨域请求。服务端转发不带 Origin，白名单校验即通过。
转发保持透明：方法/查询串/请求头/响应头/SSE 流式均原样透传，仅剥离 hop-by-hop 头。

TASK-0117：仅 auth 路径的 OTP 发码/验码增加 relay_guard 前置闸门与小 JSON 缓冲；
database RPC / LLM / SSE（含 vn_step_atomic 的 Bearer 透传与分块）保持原样。
"""
from __future__ import annotations

import asyncio
import os
import urllib.error
import urllib.request

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from relay_guard import guard

router = APIRouter()

# TASK-0127：云服务已从另一账号的老应用迁到站点应用自身（同域）。
#  relay 保留为同域转发层（SDK 的 createRelayFetch 头搬运依赖它），仅上游改指向新应用。
CLOUD_UPSTREAM = os.environ.get(
    "YAYA_CLOUD_UPSTREAM", "https://yaya-french.app.workbuddy.host"
).rstrip("/")

# 只转发 SDK 必需的头：沙箱分享网关会在入站请求里注入会话头，
# 若一并带到云 API，会被判定为「属于另一个 client 的 session」而 401。
# prefer：SDK 的 .insert().select() / .upsert() 靠 prefer: return=representation 让云 API
# 回传新行 representation（含 id）。TASK-0126：缺此头导致 POST 201 空体、前端拿不到 turn id。
_BASE_FORWARD_HEADERS = {"content-type", "x-wb-webapp-access-key", "accept", "prefer"}
# 前端把 SDK 的 Bearer token 搬到这个自定义头；后端只认它重建 Authorization。
_CLOUD_TOKEN_HEADER = "x-yaya-cloud-token"
_RESPONSE_SKIP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "content-length",
    "content-encoding", "host",
}


def _forward_headers(headers, path):
    """构造转发到云端的请求头；绝不透传入站 authorization。

    分享网关在入站请求里注入的 Authorization 属于另一个 client，带给云 API 会 401。
    非 auth 路径：只从自定义头读取 SDK token（兼容可选 Bearer 前缀），重建 Authorization。
    auth 路径：完全不带 Authorization（发码/验码无需 token；网关注入的 token 必 401）。
    自定义头本身不转发；只保留 content-type / x-wb-webapp-access-key / accept / prefer 白名单。
    """
    is_auth = "/auth/" in path
    out = {}
    for name, value in headers:
        lower = name.lower()
        if lower in _BASE_FORWARD_HEADERS:
            out[lower] = value
        elif not is_auth and lower == _CLOUD_TOKEN_HEADER:
            token = value.strip()
            if token.lower().startswith("bearer "):
                token = token[7:].strip()
            if token:
                out["authorization"] = f"Bearer {token}"
    return out


def _client_ip(request: Request) -> str:
    """IP 只是辅助维度，XFF 可伪造；绝不作为权限依据。"""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    real = request.headers.get("x-real-ip", "")
    if real:
        return real.strip()
    client = getattr(request, "client", None)
    return client.host if client else "unknown"


def _guard_response(decision: dict) -> JSONResponse:
    return JSONResponse(
        status_code=decision["status"],
        content=decision["body"],
        headers=decision.get("headers") or None,
    )


@router.api_route(
    "/api/cloudrelay/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def cloud_relay(path: str, request: Request):
    target = f"{CLOUD_UPSTREAM}/{path}"
    if request.url.query:
        target += "?" + request.url.query

    body = await request.body() if request.method in {"POST", "PUT", "PATCH"} else b""
    ip = _client_ip(request)

    # body 上限在所有路径生效，超限不打上游。
    blocked = guard.check_body_limit(path, len(body), ip)
    if blocked:
        return _guard_response(blocked)

    # 前置闸门只碰 auth 的 OTP 发码/验码；其他路径零改动直通。
    otp_path = guard.is_otp_send(path, request.method) or guard.is_otp_verify(path, request.method)
    if otp_path:
        blocked = guard.check_send(path, request.method, body, ip)
        if blocked:
            return _guard_response(blocked)
        blocked = guard.check_verify(path, request.method, body, ip)
        if blocked:
            return _guard_response(blocked)

    # SDK 拼出的 path 形如 .cloud/auth/v1/verification。
    # 网关注入的 Authorization 绝不透传；SDK token 只走自定义头，由 _forward_headers 重建。
    headers = _forward_headers(request.headers.items(), path)
    upstream_req = urllib.request.Request(
        target, data=body if body else None, headers=headers, method=request.method
    )

    try:
        upstream = await asyncio.to_thread(
            lambda: urllib.request.urlopen(upstream_req, timeout=120)
        )
    except urllib.error.HTTPError as exc:
        upstream = exc  # 4xx/5xx 也要把响应体与头透传给 SDK
    except Exception as exc:  # noqa: BLE001
        return Response(status_code=502, content=f"cloud relay error: {exc}")

    out_headers = {
        k: v for k, v in upstream.headers.items() if k.lower() not in _RESPONSE_SKIP
    }
    if otp_path:
        # OTP 响应是小 JSON（非 SSE），可安全缓冲：统一错误文案、剥离枚举字段、记审计。
        payload, status = guard.observe_upstream(
            path, request.method, upstream.read(), upstream.status, ip,
            guard.request_email(body),
        )
        return Response(
            content=payload,
            status_code=status,
            headers=out_headers,
            media_type=out_headers.get("content-type"),
        )
    # 同步 urlopen 的阻塞被 FastAPI 放进线程池，SSE 用 read1 保持逐块推送。
    return StreamingResponse(
        iter(lambda: upstream.read1(8192), b""),
        status_code=upstream.status,
        headers=out_headers,
        media_type=out_headers.get("content-type"),
    )
