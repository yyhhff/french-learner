"""容器 / WorkBuddy 沙箱启动入口。

从 PORT 环境变量读取端口，绑定 0.0.0.0，并开启反向代理头解析。
显式导入根目录 app.py 兼容层（传应用对象而非 "app:app" 字符串），
避免 backend/ 进入 sys.path 后同名 app 模块互相遮蔽。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402
import app as asgi_app  # noqa: E402


if __name__ == "__main__":
    port = int(os.environ.get("PORT") or "8000")
    # 模型随应用打包时，自动切到同进程 ASR；没有模型就保持原有本地服务链路。
    if (ROOT / "models" / "faster-whisper-tiny" / "model.bin").is_file():
        os.environ.setdefault("YAYA_ASR_INPROCESS", "1")
    uvicorn.run(
        asgi_app.app,
        host="0.0.0.0",
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
        log_level="info",
    )
