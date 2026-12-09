"""呀呀法语 API 入口：装配、中间件、异常处理、router 注册、启动初始化、静态托管。

Wave 0（TASK-0064）：原 1137 行单文件按域拆为 backend/routers/<域>.py，
app.py 只保留装配职责；共享件（ApiError/ok/ROADMAP_DEFS 等）在 backend/common.py。
启动流程：建表（若不存在）→ 空库灌入 seed → 提供服务。
注意：必须先 include 全部 /api 路由，最后再 mount 静态目录，避免 /api 被静态接管。
"""
from __future__ import annotations

import hmac
import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import assessment
import db
import exam
import gamify
import pronunciation
import seed
import seed_input
from cloud_relay import router as cloud_relay_router
from common import ApiError, logger

from routers import (
    asr,
    assessment as assessment_router,
    auth as auth_router,
    cards,
    chat,
    content_review,
    exam as exam_router,
    families,
    feedback,
    grammar as grammar_router,
    input as input_router,
    listen,
    pron,
    pron_coach,
    profile,
    roadmap,
    speaking,
    today,
    translate,
    tts,
    vn,  # TASK-0114 P4：VN 存档/atomic step（S9 前端接 api.js）
)

app = FastAPI(title="呀呀法语 YaYa French", version="1.0.0")

# 认证改造：会话 cookie 需要 credentials=True，因此 origins 必须明确列出（禁 *）
_allowed_origins = [
    origin.strip()
    for origin in os.environ.get("YAYA_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if not _allowed_origins:
    _allowed_origins = ["https://192.168.31.49:8443", "http://127.0.0.1:8001"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)

# ---------------------------------------------------------------- 统一异常


@app.exception_handler(ApiError)
async def api_error_handler(_request: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "data": None, "message": exc.message},
    )


@app.exception_handler(Exception)
async def generic_error_handler(_request: Request, exc: Exception):
    # 禁止把 traceback 返回前端；仅在服务端日志记录
    logger.exception("未捕获异常：%s", exc)
    return JSONResponse(
        status_code=500,
        content={"code": 50001, "data": None, "message": "服务内部错误"},
    )


# ---------------------------------------------------------------- 路由装配（56 端点：v3.0 today 1 + v3.1 listen 7 + v3.3 grammar 2 + v4.0 speaking 1 并入）
for _router in (
    auth_router.router,
    families.router,
    chat.router,
    translate.router,
    cards.router,
    profile.router,
    roadmap.router,
    feedback.router,
    asr.router,
    tts.router,
    input_router.router,
    assessment_router.router,
    exam_router.router,
    pron.router,
    pron_coach.router,
    content_review.router,
    today.router,
    listen.router,
    grammar_router.router,
    speaking.router,  # TASK-0080 v4.0：口语四维体检（装配性改动：新端点按 MASTER_PLAN §4 进独立 router，备注见提交信息）
    cloud_relay_router,  # TASK-0108：云 API 同域转发（登录/数据库/LLM 走本站，绕开 Origin 白名单）
    vn.router,  # TASK-0114 P4：VN P4 契约端点（defs/start/step/state/reset/simulate-admin）
):
    app.include_router(_router)

# ---------------------------------------------------------------- 启动初始化

db.init_db()
db.init_auth_schema()  # 账号系统三表 + users 加列（幂等；ARCHITECTURE_AUTH.md §4）
try:  # TASK-0070 v3.0：xp_events 明细表（幂等建表，异常不阻断启动）
    gamify.init_tables()
except Exception as exc:  # noqa: BLE001
    logger.warning("gamify 表初始化异常，XP 明细降级为空：%s", exc)
if db.is_empty():
    logger.info("空库，灌入种子数据…")
    seed.seed_if_empty()
db.ensure_profile_initialized()  # TASK-0040：演示假值清零迁移（幂等）
listen.init_tables()  # TASK-0071：listening_logs 幂等建表（模块自建，失败不阻断启动）
speaking.init_tables()  # TASK-0080：speaking_reports 幂等建表（模块自建，失败不阻断启动）
pron_coach.init_tables()  # TASK-0086：pron_score_logs 幂等建表（模块自建，失败不阻断启动）
seed_input.load_input_corpus()  # 新增：每次启动同步语料（幂等，文件缺失不阻断）
try:  # 定级题库：幂等加载，文件缺失/异常不阻断启动（其余 15 端点正常）
    assessment.load_questions()
except Exception as exc:  # noqa: BLE001
    logger.warning("定级题库加载异常，题库降级为空：%s", exc)
try:  # 考级试卷：幂等加载，文件缺失/异常不阻断启动（其余 18 端点正常）
    exam.load_papers()
except Exception as exc:  # noqa: BLE001
    logger.warning("考级试卷加载异常，试卷降级为空：%s", exc)
try:  # 读音规则：幂等加载，文件缺失/异常不阻断启动（4 端点从缓存降级）
    pronunciation.load_rules()
except Exception as exc:  # noqa: BLE001
    logger.warning("读音规则加载异常，规则降级为空：%s", exc)

# ---------------------------------------------------------------- 静态托管（最后 mount）

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# CSRF 双提交豁免：这些端点是纯工具（ASR/TTS/翻译/内容审核后台），由独立页或
# FormData 直连 fetch 调用、无法带 X-CSRF-Token；它们不写用户的画像/进度数据。
_CSRF_EXEMPT_PREFIXES = (
    "/api/asr/", "/api/tts", "/api/translate", "/api/content/review/",
)


@app.middleware("http")
async def csrf_double_submit(request: Request, call_next):
    """公网账号系统的 CSRF 纵深防御（SameSite=Lax 之外的第二道）。

    仅对「带会话 cookie 的写请求」校验 X-CSRF-Token == yaya_csrf cookie；
    无 cookie 的兼容调用（旧测试/TestClient 直连、回落 uid=1）与工具端点豁免，
    保证「保留默认参数测试零改动」基石不被破坏。
    """
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return await call_next(request)
    if not request.cookies.get("yaya_session"):
        return await call_next(request)
    if request.url.path.startswith(_CSRF_EXEMPT_PREFIXES):
        return await call_next(request)
    cookie_token = request.cookies.get("yaya_csrf", "")
    header_token = request.headers.get("X-CSRF-Token", "")
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        return JSONResponse(
            status_code=403,
            content={"code": 40301, "data": None, "message": "请稍后重试一下～"},
        )
    return await call_next(request)


@app.middleware("http")
async def static_revalidate_cache(request: Request, call_next):
    """前端静态资源一律协商缓存（TASK-0068 缺陷修复）。

    StaticFiles 响应原本无 Cache-Control，浏览器对 ES modules 启发式缓存旧文件，
    改前端代码后用户需手动清缓存才能生效（发音教练重叠缺陷即因此未及时修复）。
    no-cache = 每次协商（etag 命中 304），开发零摩擦且线上性能无损；仅限前端路径。
    """
    response = await call_next(request)
    p = request.url.path
    if p == "/" or p.startswith(("/js/", "/styles.css", "/index.html", "/review.html")):
        response.headers["Cache-Control"] = "no-cache"
    return response


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="static")
else:
    logger.warning(
        "frontend 目录不存在（%s），跳过静态托管；API 仍可正常访问。", FRONTEND_DIR
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("YAYA_BACKEND_PORT", "8000")))
