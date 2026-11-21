"""TASK-0090 D2 语音服务懒加载单测：拉起分支 / 空闲退出 / 降级提示 / status 语义 / urlopen 包装。

运行：cd backend && python -X utf8 -m unittest tests.test_asr_lazy -v
合并回归：python -X utf8 -m unittest discover -s tests -t . -p "test_*.py" -v

边界说明：
- 零网络、零真实 spawn：_spawn_and_wait 在 unittest 进程内被守卫拦截（routers/asr.py
  内置），拉起分支全部用 mock 覆盖；urlopen 一律 patch 在 _asr_orig_urlopen（包装前的
  原始函数）上，绝不打真实 8011。
- 端点测试用最小 FastAPI 装配（只挂 asr.router + ApiError 处理器），不 import 整个
  app.py，避开其"首次 import 建库"副作用与 test_speaking 的导入顺序耦合（同 test_adaptive）。
"""
import json
import os
import socket
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import routers.asr as asr_mod  # noqa: E402


def _fake_response(payload: dict):
    """可 with 进入的假 urlopen 响应：read() 返回 JSON 字节，getcode()=200。"""
    resp = mock.MagicMock()
    resp.__enter__.return_value = resp  # with fake as resp: → resp 自身
    resp.getcode.return_value = 200
    resp.read.return_value = json.dumps(payload).encode("utf-8")
    return resp


class AsrLazyTestBase(unittest.TestCase):
    """每例重置模块级状态与环境变量，避免用例串扰。"""

    def setUp(self):
        asr_mod._asr_spawned_pid = None
        asr_mod._asr_last_use = 0.0
        asr_mod._asr_last_spawn_fail = 0.0
        os.environ.pop("YAYA_ASR_ALWAYS", None)
        os.environ.pop("YAYA_ASR_TEST_ALLOW_SPAWN", None)
        os.environ.pop("YAYA_ASR_ROOT", None)

    def tearDown(self):
        self.setUp()


# ---------------------------------------------------------------- 拉起分支


class TestEnsureAsr(AsrLazyTestBase):
    def test_always_mode_short_circuit(self):
        """YAYA_ASR_ALWAYS=1：不探测不拉起直接放行（兼容旧常驻习惯）。"""
        os.environ["YAYA_ASR_ALWAYS"] = "1"
        with mock.patch.object(asr_mod, "_asr_health") as h, \
             mock.patch.object(asr_mod, "_spawn_and_wait") as s:
            ok, msg = asr_mod._ensure_asr()
        self.assertTrue(ok)
        self.assertEqual(msg, "")
        h.assert_not_called()
        s.assert_not_called()

    def test_healthy_no_spawn(self):
        """服务已通：直接复用并刷新使用时间戳，不 spawn。"""
        with mock.patch.object(asr_mod, "_asr_health", return_value=True), \
             mock.patch.object(asr_mod, "_spawn_and_wait") as s:
            ok, msg = asr_mod._ensure_asr()
        self.assertTrue(ok)
        self.assertEqual(msg, "")
        s.assert_not_called()
        self.assertGreater(asr_mod._asr_last_use, 0)

    def test_down_spawn_success(self):
        """服务不通 → 拉起成功。"""
        with mock.patch.object(asr_mod, "_asr_health", return_value=False), \
             mock.patch.object(asr_mod, "_spawn_and_wait", return_value=True) as s:
            ok, _msg = asr_mod._ensure_asr()
        self.assertTrue(ok)
        s.assert_called_once()

    def test_down_spawn_fail_message(self):
        """拉起失败 → 中文提示 + 指向日志路径。"""
        with mock.patch.object(asr_mod, "_asr_health", return_value=False), \
             mock.patch.object(asr_mod, "_spawn_and_wait", return_value=False):
            ok, msg = asr_mod._ensure_asr()
        self.assertFalse(ok)
        self.assertIn("语音服务启动失败", msg)
        self.assertIn("asr_lazy.log", msg)

    def test_cooldown_fail_fast(self):
        """失败后冷却期内不再尝试拉起（坏环境下不每请求白等 45 秒）。"""
        with mock.patch.object(asr_mod, "_asr_health", return_value=False), \
             mock.patch.object(asr_mod, "_spawn_and_wait", return_value=False) as s:
            ok1, _ = asr_mod._ensure_asr()
            ok2, _ = asr_mod._ensure_asr()
        self.assertFalse(ok1)
        self.assertFalse(ok2)
        self.assertEqual(s.call_count, 1)

    def test_concurrent_second_request_reuses(self):
        """并发首请求：等锁期间对方已拉起（锁内二次探测通过）→ 不重复 spawn。"""
        health_results = [False, True]  # 锁前探测失败、锁内探测成功
        with mock.patch.object(asr_mod, "_asr_health",
                               side_effect=lambda *a, **k: health_results.pop(0)), \
             mock.patch.object(asr_mod, "_spawn_and_wait") as s:
            ok, _ = asr_mod._ensure_asr()
        self.assertTrue(ok)
        s.assert_not_called()


# ---------------------------------------------------------------- _spawn_and_wait（全 mock，无真实进程）


class TestSpawnAndWait(AsrLazyTestBase):
    def _run(self, health, poll):
        """全 mock 跑一遍 _spawn_and_wait。health 为 bool 或 callable(now)->bool；
        每次探测推进假时钟 10 秒（模拟轮询耗时）。返回 (ok, popen_mock, 时钟)。"""
        proc = mock.Mock()
        proc.pid = 111
        proc.poll.return_value = poll
        # 放行 unittest 守卫：Popen 本身已被 mock，依旧零真实进程
        os.environ["YAYA_ASR_TEST_ALLOW_SPAWN"] = "1"
        t = {"now": 0.0}

        def clock():
            return t["now"]

        def health_side(*_args, **_kwargs):
            t["now"] += 10.0
            return health(t["now"]) if callable(health) else health

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(asr_mod, "_resolve_asr_runtime",
                                   return_value=(Path(td) / "py.exe", Path(td) / "server.py")), \
                 mock.patch.object(asr_mod, "_asr_health", side_effect=health_side), \
                 mock.patch.object(asr_mod.subprocess, "Popen", return_value=proc) as popen_mock, \
                 mock.patch.object(asr_mod, "_start_watchdog"), \
                 mock.patch.object(asr_mod, "ASR_LOG_PATH", Path(td) / "asr_lazy.log"), \
                 mock.patch.object(asr_mod.time, "sleep"), \
                 mock.patch.object(asr_mod.time, "monotonic", side_effect=clock):
                ok = asr_mod._spawn_and_wait()
        return ok, popen_mock, t

    def test_unittest_guard_blocks_real_spawn(self):
        """测试进程守卫：unittest 内禁止真实 spawn（防未来用例漏 mock 触发真拉起）。"""
        ok = asr_mod._spawn_and_wait()
        self.assertFalse(ok)
        self.assertIsNone(asr_mod._asr_spawned_pid)

    def test_spawn_success_first_poll(self):
        ok, popen_mock, t = self._run(health=True, poll=None)
        self.assertTrue(ok)
        popen_mock.assert_called_once()
        self.assertEqual(asr_mod._asr_spawned_pid, 111)
        self.assertLessEqual(t["now"], 20)  # 首轮探测即就绪

    def test_spawn_timeout_gives_up(self):
        """超时分支：health 始终不通、进程存活 → 超时后一个轮询周期内放弃。"""
        ok, popen_mock, t = self._run(health=False, poll=None)
        self.assertFalse(ok)
        popen_mock.assert_called_once()
        # deadline=45s，下一轮探测（+10s）即退出，绝不无限轮询
        self.assertGreaterEqual(t["now"], 45)
        self.assertLessEqual(t["now"], 60)

    def test_spawn_process_died_early_exit(self):
        """进程秒退（端口冲突/依赖损坏）→ 立即放弃，不干等 45 秒。"""
        ok, popen_mock, t = self._run(health=False, poll=1)
        self.assertFalse(ok)
        popen_mock.assert_called_once()
        self.assertLess(t["now"], 45)

    def test_resolve_missing_fails_fast(self):
        """找不到 .venv-asr → 失败快返回（不 spawn）。"""
        with mock.patch.object(asr_mod, "_resolve_asr_runtime", return_value=(None, None)):
            ok = asr_mod._spawn_and_wait()
        self.assertFalse(ok)


# ---------------------------------------------------------------- 空闲退出（看门狗决策）


class TestIdleKill(AsrLazyTestBase):
    def test_idle_timeout_kills_spawned(self):
        """自拉起进程 + 空闲超 600 秒 → kill 并清空 pid。"""
        asr_mod._asr_spawned_pid = 4321
        asr_mod._asr_last_use = 100.0
        with mock.patch.object(asr_mod, "_kill_pid") as k:
            killed = asr_mod._maybe_kill_idle(now=100.0 + 601)
        self.assertTrue(killed)
        k.assert_called_once_with(4321)
        self.assertIsNone(asr_mod._asr_spawned_pid)

    def test_within_idle_no_kill(self):
        """空闲不足 10 分钟 → 不杀。"""
        asr_mod._asr_spawned_pid = 4321
        asr_mod._asr_last_use = 100.0
        with mock.patch.object(asr_mod, "_kill_pid") as k:
            killed = asr_mod._maybe_kill_idle(now=100.0 + 599)
        self.assertFalse(killed)
        k.assert_not_called()
        self.assertEqual(asr_mod._asr_spawned_pid, 4321)

    def test_external_process_not_killed(self):
        """外部启动的服务（_asr_spawned_pid 为空）→ 看门狗不动它。"""
        asr_mod._asr_spawned_pid = None
        asr_mod._asr_last_use = 100.0
        with mock.patch.object(asr_mod, "_kill_pid") as k:
            self.assertFalse(asr_mod._maybe_kill_idle(now=100.0 + 99999))
        k.assert_not_called()

    def test_always_mode_no_kill(self):
        """常驻模式 → 看门狗永不杀。"""
        os.environ["YAYA_ASR_ALWAYS"] = "1"
        asr_mod._asr_spawned_pid = 4321
        asr_mod._asr_last_use = 0.0
        with mock.patch.object(asr_mod, "_kill_pid") as k:
            self.assertFalse(asr_mod._maybe_kill_idle(now=10**9))
        k.assert_not_called()
        self.assertEqual(asr_mod._asr_spawned_pid, 4321)

    def test_lock_busy_skips_tick(self):
        """拉起持锁中（超过 acquire 超时）→ 本轮巡检跳过，不阻塞。"""
        acquired = []

        class BusyLock:
            def acquire(self, timeout=None):
                acquired.append(timeout)
                return False

            def release(self):
                pass

        with mock.patch.object(asr_mod, "_asr_lock", BusyLock()):
            self.assertFalse(asr_mod._maybe_kill_idle(now=10**9))
        self.assertEqual(acquired, [5])


# ---------------------------------------------------------------- .venv-asr 路径解析


class TestResolveRuntime(AsrLazyTestBase):
    def test_root_order_and_worktree_fallback(self):
        """候选顺序：本地仓库根优先；worktree 场景追加主仓 french-learner。"""
        root = Path(asr_mod.__file__).resolve().parents[2]
        roots = asr_mod._asr_roots()
        self.assertEqual(roots[0], root)
        if root.parent.name == "_worktrees":
            self.assertEqual(roots[1], root.parent.parent / "french-learner")
        else:
            self.assertEqual(len(roots), 1)

    def test_env_root_override_first(self):
        with mock.patch.dict(os.environ, {"YAYA_ASR_ROOT": "D:/mock/asr-root"}):
            roots = asr_mod._asr_roots()
        self.assertEqual(roots[0], Path("D:/mock/asr-root"))

    def test_resolve_pairs_python_and_server_same_root(self):
        """python 与 server.py 必须同根成对取用，避免 worktree 配主仓错配。"""
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            (tdp / ".venv-asr" / "Scripts").mkdir(parents=True)
            (tdp / "asr_service").mkdir(parents=True)
            (tdp / ".venv-asr" / "Scripts" / "python.exe").write_text("", encoding="utf-8")
            (tdp / "asr_service" / "server.py").write_text("", encoding="utf-8")
            with mock.patch.object(asr_mod, "_asr_roots", return_value=[tdp]):
                py, server = asr_mod._resolve_asr_runtime()
            self.assertEqual(py, tdp / ".venv-asr" / "Scripts" / "python.exe")
            self.assertEqual(server, tdp / "asr_service" / "server.py")

    def test_resolve_missing_returns_none(self):
        with mock.patch.object(asr_mod, "_asr_roots", return_value=[Path("D:/definitely-missing")]):
            self.assertEqual(asr_mod._resolve_asr_runtime(), (None, None))

    def test_loopback_default(self):
        self.assertTrue(asr_mod._asr_loopback())


# ---------------------------------------------------------------- urlopen 包装


class TestUrlopenWrapper(AsrLazyTestBase):
    def test_non_asr_url_passthrough(self):
        """非 8011 URL（GLM API 等）原样透传，不记时间戳不拉起。"""
        with mock.patch.object(asr_mod, "_asr_orig_urlopen") as orig, \
             mock.patch.object(asr_mod, "_touch_asr_use") as t, \
             mock.patch.object(asr_mod, "_ensure_asr") as e:
            asr_mod._yaya_urlopen("https://open.bigmodel.cn/api", timeout=5)
        orig.assert_called_once_with("https://open.bigmodel.cn/api", timeout=5)
        t.assert_not_called()
        e.assert_not_called()

    def test_asr_url_touches_timestamp(self):
        """8011 调用成功路径：刷新业务使用时间戳。"""
        with mock.patch.object(asr_mod, "_asr_orig_urlopen", return_value="resp"), \
             mock.patch.object(asr_mod, "_touch_asr_use", wraps=asr_mod._touch_asr_use) as t:
            result = asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/tts?text=bonjour")
        self.assertEqual(result, "resp")
        t.assert_called_once()
        self.assertGreater(asr_mod._asr_last_use, 0)

    def test_request_object_url_detected(self):
        """urllib Request 对象形式的调用同样能按 URL 识别。"""
        req = urllib.request.Request(asr_mod.ASR_SERVICE_URL + "/tts")
        with mock.patch.object(asr_mod, "_asr_orig_urlopen", return_value="resp"), \
             mock.patch.object(asr_mod, "_touch_asr_use", wraps=asr_mod._touch_asr_use) as t:
            asr_mod._yaya_urlopen(req)
        t.assert_called_once()

    def test_conn_refused_triggers_ensure_and_retry(self):
        """连接被拒（URLError 包 ConnectionRefusedError）→ 拉起 → 重试一次。"""
        refused = urllib.error.URLError(ConnectionRefusedError("no service"))
        with mock.patch.object(asr_mod, "_asr_orig_urlopen",
                               side_effect=[refused, "resp"]) as orig, \
             mock.patch.object(asr_mod, "_ensure_asr", return_value=(True, "")) as e:
            result = asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/tts")
        self.assertEqual(result, "resp")
        self.assertEqual(orig.call_count, 2)
        e.assert_called_once()

    def test_raw_conn_refused_also_retries(self):
        """裸 ConnectionError（未被 URLError 包装）同样触发拉起重试。"""
        with mock.patch.object(asr_mod, "_asr_orig_urlopen",
                               side_effect=[ConnectionRefusedError(), "resp"]), \
             mock.patch.object(asr_mod, "_ensure_asr", return_value=(True, "")):
            self.assertEqual(asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/tts"), "resp")

    def test_ensure_fail_reraises_without_retry(self):
        """拉起失败 → 原样抛错不重试（由各调用方的既有降级逻辑接管）。"""
        refused = urllib.error.URLError(ConnectionRefusedError("no service"))
        with mock.patch.object(asr_mod, "_asr_orig_urlopen", side_effect=refused), \
             mock.patch.object(asr_mod, "_ensure_asr", return_value=(False, "失败")):
            with self.assertRaises(urllib.error.URLError):
                asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/tts")

    def test_http_error_no_respawn(self):
        """服务有响应（HTTPError）不触发拉起——拉起解决不了 5xx。"""
        http_err = urllib.error.HTTPError(asr_mod.ASR_SERVICE_URL, 500, "boom", None, None)
        with mock.patch.object(asr_mod, "_asr_orig_urlopen", side_effect=http_err), \
             mock.patch.object(asr_mod, "_ensure_asr") as e:
            with self.assertRaises(urllib.error.HTTPError):
                asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/transcribe")
        e.assert_not_called()

    def test_timeout_no_respawn(self):
        """超时（非连接拒绝）不重试——避免同一音频双份转写。"""
        timeout_err = urllib.error.URLError(socket.timeout("timed out"))
        with mock.patch.object(asr_mod, "_asr_orig_urlopen", side_effect=timeout_err), \
             mock.patch.object(asr_mod, "_ensure_asr") as e:
            with self.assertRaises(urllib.error.URLError):
                asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/transcribe")
        e.assert_not_called()

    def test_always_mode_no_ensure(self):
        """常驻模式：包装只透传，不拉起不重试。"""
        os.environ["YAYA_ASR_ALWAYS"] = "1"
        with mock.patch.object(asr_mod, "_asr_orig_urlopen", return_value="resp") as orig, \
             mock.patch.object(asr_mod, "_ensure_asr") as e:
            asr_mod._yaya_urlopen(asr_mod.ASR_SERVICE_URL + "/tts")
        orig.assert_called_once()
        e.assert_not_called()


# ---------------------------------------------------------------- 端点行为（最小装配，不 import app）


def _make_client():
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
    from common import ApiError

    app = FastAPI()

    @app.exception_handler(ApiError)
    async def _api_error_handler(_request, exc: ApiError):
        # 与 app.py 的统一异常处理器同构
        return JSONResponse(
            status_code=exc.http_status,
            content={"code": exc.code, "data": None, "message": exc.message},
        )

    app.include_router(asr_mod.router)
    return TestClient(app)


class TestEndpoints(AsrLazyTestBase):
    @classmethod
    def setUpClass(cls):
        cls.client = _make_client()

    def test_transcribe_degrades_when_ensure_fails(self):
        """拉起失败 → 40001 + 中文提示（前端降级为打字，不中断主流程）。"""
        with mock.patch.object(asr_mod, "_ensure_asr",
                               return_value=(False, "语音服务启动失败，请查看日志")):
            r = self.client.post(
                "/api/asr/transcribe",
                files={"file": ("a.webm", b"\x00\x01", "audio/webm")},
                data={"language": "fr"},
            )
        self.assertEqual(r.status_code, 400)
        body = r.json()
        self.assertEqual(body["code"], 40001)
        self.assertIn("语音服务启动失败", body["message"])

    def test_transcribe_ensure_called_before_forward(self):
        """拉起成功 → 正常转发返回转写文本（转发经包装后的 urlopen）。"""
        with mock.patch.object(asr_mod, "_ensure_asr", return_value=(True, "")) as e, \
             mock.patch.object(asr_mod, "_asr_orig_urlopen",
                               return_value=_fake_response({
                                   "ok": True, "text": "bonjour", "confidence": 0.9,
                               })):
            r = self.client.post(
                "/api/asr/transcribe",
                files={"file": ("a.webm", b"\x00\x01", "audio/webm")},
                data={"language": "fr"},
            )
        e.assert_called_once()
        body = r.json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["data"]["text"], "bonjour")

    def test_transcribe_empty_audio_fails_before_ensure(self):
        """空音频先快速失败，不触发拉起（不白等 45 秒）。"""
        with mock.patch.object(asr_mod, "_ensure_asr") as e:
            r = self.client.post(
                "/api/asr/transcribe",
                files={"file": ("a.webm", b"", "audio/webm")},
            )
        self.assertEqual(r.json()["code"], 40001)
        e.assert_not_called()

    def test_status_lazy_synthesis(self):
        """服务未起但具备拉起条件 → available=True + lazy 标记。

        否则前端 checkAsr() 缓存 false，语音入口永久降级，lazy 永无触发机会。
        """
        with mock.patch.object(asr_mod, "_asr_health_info", return_value=(False, {})), \
             mock.patch.object(asr_mod, "_resolve_asr_runtime",
                               return_value=(Path("p"), Path("s"))):
            r = self.client.get("/api/asr/status")
        data = r.json()["data"]
        self.assertTrue(data["available"])
        self.assertTrue(data["lazy"])

    def test_status_down_unresolvable(self):
        """服务未起且找不到 .venv-asr → 如实报不可用。"""
        with mock.patch.object(asr_mod, "_asr_health_info", return_value=(False, {})), \
             mock.patch.object(asr_mod, "_resolve_asr_runtime", return_value=(None, None)):
            r = self.client.get("/api/asr/status")
        self.assertFalse(r.json()["data"]["available"])

    def test_status_always_mode_stays_honest(self):
        """常驻模式：服务未起就是未起，不合成 available=True。"""
        os.environ["YAYA_ASR_ALWAYS"] = "1"
        with mock.patch.object(asr_mod, "_asr_health_info", return_value=(False, {})):
            r = self.client.get("/api/asr/status")
        self.assertFalse(r.json()["data"]["available"])

    def test_status_healthy_passthrough(self):
        """服务健康 → available=True + 原样透传健康信息。"""
        info = {"model": "small", "device": "cpu"}
        with mock.patch.object(asr_mod, "_asr_health_info", return_value=(True, info)):
            r = self.client.get("/api/asr/status")
        data = r.json()["data"]
        self.assertTrue(data["available"])
        self.assertEqual(data["model"], "small")


if __name__ == "__main__":
    unittest.main()
