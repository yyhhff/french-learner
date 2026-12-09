import asyncio
import json
import logging
import os
import re
import string
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

import ai
import assessment
import db
import exam
import pronunciation
import srs

from common import *  # noqa: F403 — Wave 0 原样搬运，保持原单文件作用域的名称可见性

router = APIRouter()


# ---------------------------------------------------------------- 本地 ASR 代理

ASR_SERVICE_URL = os.environ.get(
    "YAYA_ASR_URL", "http://127.0.0.1:8011"
).rstrip("/")

# ---------------------------------------------------------------- 公网零成本 ASR
# 沙箱只有一个端口，跑不了独立 ASR 服务；把 tiny 模型随应用打包，在 FastAPI
# 同进程 CPU int8 推理。YAYA_ASR_INPROCESS=1 由 serve.py 在模型存在时自动打开。

ASR_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "faster-whisper-tiny"
_inprocess_model = None
_inprocess_lock = threading.Lock()


def _inprocess_ready() -> bool:
    return (
        os.environ.get("YAYA_ASR_INPROCESS", "") == "1"
        and (ASR_MODEL_DIR / "model.bin").is_file()
    )


def _load_inprocess_model():
    global _inprocess_model
    if _inprocess_model is None:
        with _inprocess_lock:
            if _inprocess_model is None:
                from faster_whisper import WhisperModel  # 延迟导入：本地/测试零依赖

                logger.info("加载内置 Whisper tiny 模型（CPU int8）：%s", ASR_MODEL_DIR)
                _inprocess_model = WhisperModel(
                    str(ASR_MODEL_DIR), device="cpu", compute_type="int8", cpu_threads=2
                )
    return _inprocess_model


def _transcribe_inprocess(
    audio: bytes, filename: str, content_type: str, language: str,
    hints: str, context: str,
) -> dict:
    """同进程转写；返回与本地 ASR 服务一致的 data 契约，前端零改动消费。"""
    suffix = Path(filename or "").suffix
    if not suffix:
        if "mp4" in content_type:
            suffix = ".m4a"
        elif "ogg" in content_type:
            suffix = ".ogg"
        elif "wav" in content_type:
            suffix = ".wav"
        else:
            suffix = ".webm"
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fh:
            fh.write(audio)
            tmp_path = fh.name
        model = _load_inprocess_model()
        prompt = " ".join(x for x in (hints[:500], context[:200]) if x).strip()[:700] or None
        segments, _info = model.transcribe(
            tmp_path,
            language=(language or "fr"),
            initial_prompt=prompt,
            beam_size=1,
            condition_on_previous_text=False,
            vad_filter=False,
        )
        parts, logprobs, no_speech = [], [], []
        for seg in segments:
            text = (getattr(seg, "text", "") or "").strip()
            if text:
                parts.append(text)
            logprobs.append(float(getattr(seg, "avg_logprob", -1.0)))
            no_speech.append(float(getattr(seg, "no_speech_prob", 0.0)))
        text = " ".join(parts).strip()
        avg_logprob = sum(logprobs) / len(logprobs) if logprobs else -1.0
        avg_no_speech = sum(no_speech) / len(no_speech) if no_speech else 0.0
        confidence = max(0.0, min(1.0, 1.0 + avg_logprob / 2.0))
        low = (not text) or avg_logprob < -0.9 or avg_no_speech > 0.6
        return {
            "text": text,
            "raw_text": text,
            "corrected": False,
            "language": language or "fr",
            "confidence": round(confidence, 3),
            "low_confidence": low,
            "engine": "inprocess-whisper-tiny",
        }
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)


# ---------------------------------------------------------------- 语音服务懒加载（TASK-0090 D2）
# 默认语音服务（.venv-asr，端口 8011）不常驻：首次转发请求前自动拉起，
# 空闲 10 分钟自动退出。YAYA_ASR_ALWAYS=1 恢复旧常驻习惯（不自动拉起也不自动杀）。

ASR_SPAWN_WAIT_SEC = 45      # 拉起后轮询 /health 的最长等待
ASR_IDLE_KILL_SEC = 600      # 空闲 10 分钟自动退出
ASR_IDLE_CHECK_SEC = 60      # 看门狗巡检间隔
ASR_SPAWN_COOLDOWN_SEC = 60  # 拉起失败后的冷却期（坏环境下不每请求白等 45 秒）
_CREATE_NO_WINDOW = 0x08000000  # Windows 进程创建标志：后台静默拉起不弹黑窗

ASR_LOG_PATH = Path(__file__).resolve().parents[2] / "data" / "cache" / "logs" / "asr_lazy.log"

_asr_lock = threading.Lock()     # 串行化拉起：并发首请求只 spawn 一次
_asr_last_use = 0.0              # 最后一次对 8011 的业务调用时刻（monotonic）
_asr_spawned_pid = None          # 后端自己拉起的进程；外部启动的服务不归看门狗管
_asr_last_spawn_fail = 0.0
_asr_watchdog_started = False
_asr_orig_urlopen = urllib.request.urlopen  # 包装前的原始 urlopen


def _asr_always() -> bool:
    """YAYA_ASR_ALWAYS=1 → 常驻模式：不自动拉起、不自动杀。
    非 Windows 部署环境没有本地 .venv-asr 可拉起，默认按常驻处理，避免首请求白等。"""
    if os.name != "nt":
        return True
    return os.environ.get("YAYA_ASR_ALWAYS", "") == "1"


def _asr_loopback() -> bool:
    """ASR 地址是否指向本机（非本机地址无从拉起）。"""
    try:
        host = urllib.parse.urlsplit(ASR_SERVICE_URL).hostname or ""
    except Exception:  # noqa: BLE001 — 解析失败按不可拉起处理
        return False
    return host in ("127.0.0.1", "localhost", "::1")


def _asr_roots() -> list:
    """.venv-asr 候选根目录（优先级从高到低）。

    worktree（tools/_worktrees/<名>）没有实体 .venv-asr（gitignore 目录不随
    worktree 复制），自动回退主仓 tools/french-learner；YAYA_ASR_ROOT 可显式指定。
    """
    root = Path(__file__).resolve().parents[2]  # backend/routers/asr.py → 仓库根
    roots = [root]
    if root.parent.name == "_worktrees":
        roots.append(root.parent.parent / "french-learner")
    env_root = os.environ.get("YAYA_ASR_ROOT")
    if env_root:
        roots.insert(0, Path(env_root))
    return roots


def _resolve_asr_runtime():
    """返回 (python.exe, server.py) 或 (None, None)。两者必须同一仓库根成对取用，
    避免 worktree 代码配主仓 venv 的错配。"""
    for r in _asr_roots():
        py = r / ".venv-asr" / "Scripts" / "python.exe"
        server = r / "asr_service" / "server.py"
        if py.exists() and server.exists():
            return py, server
    return None, None


def _asr_health(timeout: float = 1.0) -> bool:
    """快速探测本地 ASR 服务是否健康。"""
    healthy, _info = _asr_health_info(timeout)
    return healthy


def _asr_health_info(timeout: float = 2.0):
    """探测 /health，返回 (是否健康, 健康检查 JSON)。用包装前的原始 urlopen。"""
    try:
        with _asr_orig_urlopen(ASR_SERVICE_URL + "/health", timeout=timeout) as resp:
            return resp.getcode() == 200, json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - 服务未起是正常状态
        return False, {}


def _touch_asr_use() -> None:
    """记录最后业务使用时刻（float 赋值在 GIL 下原子，无需加锁）。"""
    global _asr_last_use
    _asr_last_use = time.monotonic()


def _kill_pid(pid: int) -> None:
    """结束 ASR 进程：psutil 可用则优先，否则 taskkill /F /PID。"""
    try:
        import psutil

        psutil.Process(pid).kill()
        return
    except ImportError:
        pass
    except Exception:  # noqa: BLE001 — 进程可能已自行退出
        pass
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)


def _start_watchdog() -> None:
    global _asr_watchdog_started
    if _asr_watchdog_started:
        return
    _asr_watchdog_started = True
    threading.Thread(target=_watchdog_loop, name="yaya-asr-watchdog", daemon=True).start()


def _watchdog_loop() -> None:
    """后台巡检线程：空闲超时即回收自拉起的 ASR 进程（常驻模式不回收）。"""
    while True:
        time.sleep(ASR_IDLE_CHECK_SEC)
        try:
            _maybe_kill_idle()
        except Exception:  # noqa: BLE001 — 巡检异常不致命，下轮继续
            logger.exception("ASR watchdog 巡检异常")


def _maybe_kill_idle(now=None) -> bool:
    """空闲超 ASR_IDLE_KILL_SEC 则退出语音服务。只杀后端自己拉起的进程
    （用户/旧脚本常驻启动的不动，由 stop.bat 或用户自己管理）。返回是否执行了 kill。"""
    global _asr_spawned_pid
    if _asr_always():
        return False
    if now is None:
        now = time.monotonic()
    if not _asr_lock.acquire(timeout=5):  # 拉起进行中（持锁可达 45 秒），本轮跳过
        return False
    try:
        pid, last = _asr_spawned_pid, _asr_last_use
    finally:
        _asr_lock.release()
    if not pid or now - last < ASR_IDLE_KILL_SEC:
        return False
    _kill_pid(pid)
    with _asr_lock:
        if _asr_spawned_pid == pid:
            _asr_spawned_pid = None
    logger.info("ASR lazy：空闲 %s 秒，已自动退出语音服务（PID %s）", ASR_IDLE_KILL_SEC, pid)
    return True


def _spawn_and_wait() -> bool:
    """拉起 .venv-asr 语音服务并轮询 /health 至就绪。应在 _asr_lock 内调用。"""
    global _asr_spawned_pid, _asr_last_spawn_fail
    if "unittest" in sys.modules and not os.environ.get("YAYA_ASR_TEST_ALLOW_SPAWN"):
        # 测试进程守卫：禁止真实 spawn（拉起分支由 mock 覆盖；失败快返回）
        _asr_last_spawn_fail = time.monotonic()
        return False
    py, server = _resolve_asr_runtime()
    if not py:
        logger.warning("ASR lazy：未找到 .venv-asr，已探测目录：%s", [str(r) for r in _asr_roots()])
        _asr_last_spawn_fail = time.monotonic()
        return False
    try:
        ASR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        # 父进程句柄随 with 关闭；子进程持有继承句柄继续写日志（Windows 标准做法）
        with open(ASR_LOG_PATH, "ab") as log_fh:
            proc = subprocess.Popen(
                [str(py), str(server)],
                cwd=str(server.parent.parent),
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                creationflags=_CREATE_NO_WINDOW,
            )
    except Exception as exc:  # noqa: BLE001 — 拉起失败要给明确中文提示
        logger.warning("ASR lazy：拉起失败：%s", exc)
        _asr_last_spawn_fail = time.monotonic()
        return False
    _asr_spawned_pid = proc.pid
    _touch_asr_use()
    _start_watchdog()
    deadline = time.monotonic() + ASR_SPAWN_WAIT_SEC
    while time.monotonic() < deadline:
        if _asr_health():
            logger.info("ASR lazy：语音服务已就绪（PID %s）", proc.pid)
            return True
        if proc.poll() is not None:
            break  # 进程秒退（端口冲突/依赖损坏），不干等 45 秒
        time.sleep(1.0)
    logger.warning(
        "ASR lazy：语音服务 %s 秒内未就绪，请查看日志 %s", ASR_SPAWN_WAIT_SEC, ASR_LOG_PATH
    )
    _asr_last_spawn_fail = time.monotonic()
    return False


def _ensure_asr():
    """确保本地语音服务可用；不通则拉起并等待就绪。返回 (ok, 失败中文提示)。

    常驻模式（YAYA_ASR_ALWAYS=1）直接放行：不探测不拉起，转发失败走原有降级。
    """
    global _asr_last_spawn_fail
    if _asr_always():
        return True, ""
    if _asr_health():
        _touch_asr_use()
        return True, ""
    if time.monotonic() - _asr_last_spawn_fail < ASR_SPAWN_COOLDOWN_SEC:
        return False, "语音服务启动失败，请查看日志"
    with _asr_lock:
        if _asr_health():  # 等锁期间其他请求已拉起，直接复用
            _touch_asr_use()
            return True, ""
        if _spawn_and_wait():
            return True, ""
    _asr_last_spawn_fail = time.monotonic()
    return False, "语音服务启动失败，请查看日志（data/cache/logs/asr_lazy.log）"


def _yaya_urlopen(url, *args, **kwargs):
    """urllib.request.urlopen 包装：只对本地 ASR 服务的调用叠加懒加载行为——

    - 记录业务使用时间戳（空闲回收的依据）；
    - 连接被拒（服务未起 / 刚被空闲回收）时自动拉起并重试一次；
    - HTTPError（服务有响应）与超时不重试，避免同一音频双份转写；
    - 其余 URL（GLM API 等）原样透传，零感知。
    """
    target = getattr(url, "full_url", None) or url
    if not str(target).startswith(ASR_SERVICE_URL) or _asr_always() or not _asr_loopback():
        return _asr_orig_urlopen(url, *args, **kwargs)
    _touch_asr_use()
    try:
        return _asr_orig_urlopen(url, *args, **kwargs)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, ConnectionError) as exc:
        reason = getattr(exc, "reason", exc)
        if not isinstance(reason, ConnectionError):
            raise
        spawned, _msg = _ensure_asr()
        if not spawned:
            raise
        return _asr_orig_urlopen(url, *args, **kwargs)


if getattr(_asr_orig_urlopen, "_yaya_wrapped", None) is None:
    # 幂等安装；测试 patch("urllib.request.urlopen") 会整体替换本包装，退出后恢复。
    _yaya_urlopen._yaya_wrapped = True
    urllib.request.urlopen = _yaya_urlopen


@router.get("/api/asr/status")
async def asr_status():
    """前端启动时探测本地 ASR 服务是否可用，决定是否显示麦克风。

    D2 lazy：服务未常驻 ≠ 不可用。只要具备拉起条件就报 available=True 并附
    lazy 标记——否则前端 checkAsr() 缓存 false 后语音入口永久降级为打字，
    懒加载永远没有触发机会（audio.js/shadow.js/pron_coach.js 均以本端点为准）。
    真正的拉起发生在首次转写/合成转发时；本端点只探测，不触发 spawn。
    """
    if _inprocess_ready():
        return ok({"available": True, "engine": "inprocess-whisper-tiny", "model": "tiny"})
    healthy, info = _asr_health_info(timeout=2)
    if healthy:
        return ok({"available": True, **info})
    if _asr_always() or not _asr_loopback():
        return ok({"available": False, **info})
    py, _server = _resolve_asr_runtime()
    if not py:
        return ok({"available": False, **info})
    return ok({"available": True, "lazy": True})

@router.post("/api/asr/transcribe")
async def asr_transcribe(request: Request):
    """转发音频到本地 ASR 服务，返回转写文本。

    ASR 服务未启动或失败时返回 40001 + 明确提示，前端据此降级为打字，
    绝不因为语音不可用而中断对话主流程。
    """
    content_type = request.headers.get("content-type", "")
    body = await request.body()
    audio, filename, audio_ct = _parse_multipart(body, content_type)
    language = "fr"
    lang_m = re.search(r'name="language"\r\n\r\n([^\r\n]+)', body.decode("latin-1", "ignore"))
    if lang_m:
        language = lang_m.group(1).strip() or "fr"
    # 上下文热词：前端收集的法语词，含重音字母，须按 UTF-8 解码
    hints = ""
    hints_m = re.search(r'name="hints"\r\n\r\n([^\r\n]*)', body.decode("utf-8", "ignore"))
    if hints_m:
        hints = hints_m.group(1).strip()[:1000]
    # 前一句对话整句作为 initial_prompt 上下文（UTF-8，含法语重音）
    context = ""
    ctx_m = re.search(r'name="context"\r\n\r\n([^\r\n]*)', body.decode("utf-8", "ignore"))
    if ctx_m:
        context = ctx_m.group(1).strip()[:200]
    if not audio:
        raise ApiError(40001, 400, "空音频文件")

    # 公网零成本模式：同进程 tiny 模型直接转写，不经过 8011 也不拉起本地服务。
    if _inprocess_ready():
        data = await asyncio.to_thread(
            _transcribe_inprocess, audio, filename, audio_ct, language, hints, context
        )
        return ok(data)

    # D2 lazy：转发前确保本地语音服务可用（未起则自动拉起，最长等 45 秒）。
    # 同步轮询放进线程池，避免阻塞事件循环；失败给明确中文提示，前端降级为打字。
    ensure_ok, ensure_msg = await asyncio.to_thread(_ensure_asr)
    if not ensure_ok:
        logger.warning("ASR lazy：语音服务拉起失败，转写请求降级为打字提示")
        raise ApiError(40001, 400, ensure_msg)

    boundary = "----yayaAsrBoundary"

    def part(name: str, value: str) -> bytes:
        return (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode("utf-8")

    body = b"".join(
        [
            part("language", language),
            part("hints", hints),
            part("context", context),
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {audio_ct or 'application/octet-stream'}\r\n\r\n".encode(
                "utf-8"
            ),
            audio,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
    )
    req = urllib.request.Request(
        ASR_SERVICE_URL + "/transcribe",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            import json

            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(50001, 500, f"语音转写失败（ASR 服务返回 {exc.code}）")
    except Exception as exc:  # noqa: BLE001
        logger.warning("ASR 服务不可用：%s", exc)
        raise ApiError(
            40001,
            400,
            "本地语音服务未启动，请改用打字，或启动 ASR 服务后再试。",
        )

    if not result.get("ok"):
        raise ApiError(50001, 500, result.get("error", "语音转写失败"))
    text = (result.get("text") or "").strip()
    if not text:
        raise ApiError(40001, 400, "没听清，请再说一次或直接打字")
    # 置信度字段由 ASR 服务提供：默认 0.0 / False，容错外部字段类型
    try:
        confidence = float(result.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    return ok({
        "text": text,
        "language": result.get("language"),
        "raw_text": result.get("raw_text"),
        "corrected": bool(result.get("corrected")),
        "confidence": confidence,
        "low_confidence": bool(result.get("low_confidence", False)),
    })

