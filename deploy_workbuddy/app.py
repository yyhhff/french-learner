"""沙箱启动兼容层。

沙箱 / serve.py 常以 ``app:app`` 导入；发布根目录与 backend/ 下都有 app.py，
必须显式按文件路径加载真正的 backend/app.py，避免同名模块互相遮蔽。
若后端在沙箱里初始化失败（如只读文件系统导致 SQLite 建表失败），
降级为「云代理 + 静态首页」模式：登录验证码与页面仍可用。
"""
from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
_BACKEND = ROOT / "backend"
# 追加而非前置：防止 backend/app.py 被当成根目录的 app 模块再次导入。
if str(_BACKEND) not in sys.path:
    sys.path.append(str(_BACKEND))

_load_error: str | None = None
try:
    _spec = importlib.util.spec_from_file_location("yaya_backend_app", _BACKEND / "app.py")
    if _spec is None or _spec.loader is None:  # pragma: no cover
        raise RuntimeError("cannot load backend/app.py")
    _module = importlib.util.module_from_spec(_spec)
    sys.modules[_spec.name] = _module
    _spec.loader.exec_module(_module)
    app = _module.app
except Exception:  # noqa: BLE001
    _load_error = traceback.format_exc()
    app = FastAPI(title="呀呀法语 YaYa French", version="relay")

    try:
        _relay_spec = importlib.util.spec_from_file_location(
            "yaya_cloud_relay", _BACKEND / "cloud_relay.py"
        )
        if _relay_spec is None or _relay_spec.loader is None:
            raise RuntimeError("cannot load cloud_relay.py")
        _relay_module = importlib.util.module_from_spec(_relay_spec)
        sys.modules[_relay_spec.name] = _relay_module
        _relay_spec.loader.exec_module(_relay_module)
        app.include_router(_relay_module.router)
    except Exception:  # noqa: BLE001
        pass

    @app.get("/api/health")
    async def _relay_health():
        return {"ok": True, "mode": "relay", "diag": _load_error}

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )
    async def _relay_unavailable(path: str):
        return JSONResponse(
            status_code=503,
            content={"code": 50301, "message": "backend unavailable", "diag": _load_error},
        )

    app.mount("/", StaticFiles(directory=str(ROOT), html=True), name="static")
