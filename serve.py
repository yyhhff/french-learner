"""容器 / WorkBuddy 沙箱启动入口。

从 PORT 环境变量读取端口，避免不同 shell 对 `$PORT` 的展开差异；
同时开启反向代理头解析，让 HTTPS 反代下的 cookie 与验证链接走公网 origin。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn  # noqa: E402


if __name__ == "__main__":
    port = int(os.environ.get("PORT") or "8000")
    # 模型随应用打包时，自动切到同进程 ASR；没有模型就保持原有本地服务链路。
    if (ROOT / "models" / "faster-whisper-tiny" / "model.bin").is_file():
        os.environ.setdefault("YAYA_ASR_INPROCESS", "1")
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
        log_level="info",
    )
