"""cloud_relay 的 auth 路径前置闸门：纯标准库，降级模式可单独加载。

禁止 import fastapi / db / auth / gamify：根目录 app.py 在降级模式下只加载
cloud_relay.py，依赖本地模块会直接崩。本模块只用 time/threading/hashlib/json/os。

职责边界：
- 只作用于 /auth/ 路径的 OTP 发码/验码；database RPC / LLM / SSE 完全不经过这里；
- 本地邀请快照只是降流量闸门，权限真相源仍是云端 invited_emails + is_invited()；
- 计数进程内保存，重启清零，多实例不共享（当前单实例可接受）。
"""
import hashlib
import json
import math
import os
import threading
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_INVITE_FILE = os.path.join(_ROOT, "data", "invited_emails.txt")


def _env_int(name, default, minimum=0):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return value if value >= minimum else default


class RelayGuard:
    """进程内限流 + 邀请快照 + 统一错误文案 + 结构化审计。"""

    def __init__(self):
        self.lock = threading.RLock()
        self.send_events = {}        # email -> [ts]
        self.send_ip_events = {}     # email|ip -> [ts]（IP 仅辅助维度）
        self.verify_fails = {}       # email -> [ts]
        self.verify_ip_fails = {}    # email|ip -> [ts]
        self._invite_cache = None    # (mtime, loaded_at, frozenset)

        key = os.environ.get("YAYA_RELAY_HMAC_KEY", "")
        self._hmac_key = key.encode("utf-8") if key else os.urandom(32)

        self.cooldown = _env_int("YAYA_RELAY_SEND_COOLDOWN_SECONDS", 60)
        self.send_short_window = _env_int("YAYA_RELAY_SEND_WINDOW_SHORT_SECONDS", 600)
        self.send_max_short = _env_int("YAYA_RELAY_SEND_MAX_PER_10MIN", 3)
        self.send_long_window = _env_int("YAYA_RELAY_SEND_WINDOW_LONG_SECONDS", 3600)
        self.send_max_long = _env_int("YAYA_RELAY_SEND_MAX_PER_HOUR", 5)
        self.verify_window = _env_int("YAYA_RELAY_VERIFY_WINDOW_SECONDS", 900)
        self.verify_fail_max = _env_int("YAYA_RELAY_VERIFY_FAIL_MAX", 5)
        self.auth_body_limit = _env_int("YAYA_RELAY_AUTH_BODY_LIMIT", 4096)
        self.body_limit = _env_int("YAYA_RELAY_BODY_LIMIT", 262144)
        self.invite_file = os.environ.get("YAYA_RELAY_INVITE_FILE", _DEFAULT_INVITE_FILE)

    # ---------- 基础工具 ----------

    @staticmethod
    def normalize_email(value):
        if not isinstance(value, str):
            return ""
        email = value.strip().lower()
        return email if email else ""

    @staticmethod
    def is_auth_path(path):
        return "/auth/" in ("/" + str(path).lstrip("/"))

    @staticmethod
    def is_otp_send(path, method="POST"):
        return method == "POST" and str(path).endswith("/v1/verification") \
            and "/auth/" in str(path)

    @staticmethod
    def is_otp_verify(path, method="POST"):
        return method == "POST" and str(path).endswith("/v1/verification/verify") \
            and "/auth/" in str(path)

    def hmac(self, value):
        """不可逆假名：审计里只能出现这个，不能出现明文邮箱/验证码。"""
        data = str(value or "").encode("utf-8")
        return hashlib.blake2b(data, key=self._hmac_key, digest_size=16).hexdigest()

    def request_email(self, body):
        """从请求体取规范化邮箱；上游响应通常不回显邮箱，验码失败计数要用它。"""
        try:
            payload = json.loads(body.decode("utf-8")) if body else None
        except (ValueError, UnicodeDecodeError):
            return ""
        if not isinstance(payload, dict):
            return ""
        return self.normalize_email(payload.get("email"))

    def audit(self, event, *, email="", ip="", verification_id="", status=None,
              decision="", reason=""):
        record = {
            "ts": int(time.time()),
            "event": event,
            "email_hmac": self.hmac(self.normalize_email(email)),
            "ip": ip or "unknown",
            "verification_id_hmac": self.hmac(verification_id),
            "upstream_status": status,
            "decision": decision,
            "block_reason": reason or None,
        }
        line = json.dumps(record, separators=(",", ":"), ensure_ascii=False)
        with self.lock:
            try:
                os.write(2, (line + "\n").encode("utf-8"))
            except OSError:
                pass

    def _blocked(self, status, decision_name, reason, message, error_code):
        return {
            "status": status,
            "body": {"error": error_code, "message": message},
            "decision": decision_name,
            "block_reason": reason,
            "headers": {},
        }

    # ---------- 邀请快照 ----------

    def _load_invites(self):
        try:
            mtime = os.stat(self.invite_file).st_mtime
        except OSError:
            return None
        now = time.time()
        cached = self._invite_cache
        if cached and cached[0] == mtime and now - cached[1] < 60:
            return cached[2]
        emails = set()
        try:
            with open(self.invite_file, "r", encoding="utf-8") as fh:
                for line in fh:
                    email = self.normalize_email(line.split("#", 1)[0])
                    if email:
                        emails.add(email)
        except OSError:
            return None
        self._invite_cache = (mtime, now, frozenset(emails))
        return self._invite_cache[2]

    def is_invited(self, email):
        email = self.normalize_email(email)
        if not email:
            return False
        emails = self._load_invites()
        # 快照缺失/不可读时 fail-open：绝不因运维问题锁死全部用户；云端仍是权限真相源。
        return True if emails is None else email in emails

    def _dummy_body(self, email):
        seed = email + "|" + str(int(time.time() // 60))
        h = self.hmac(seed)
        # UUID 形状：xxxxxxxx-xxxx-4xxx-8xxx-xxxxxxxxxxxx
        vid = "%s-%s-4%s-8%s-%s" % (h[0:8], h[8:12], h[13:16], h[17:20], h[20:32])
        # is_user 是 SDK 内部 signIn/signUp 路由位；错误响应一律不带该字段。
        return {"verification_id": vid, "is_user": False}

    # ---------- 前置闸门 ----------

    def check_body_limit(self, path, size, ip=""):
        limit = self.auth_body_limit if self.is_auth_path(path) else self.body_limit
        if size <= limit:
            return None
        decision = self._blocked(413, "blocked", "body_too_large",
                                 "请求内容过大，请重试", "payload_too_large")
        self.audit("body_too_large", ip=ip, decision="blocked", reason="body_too_large")
        return decision

    def check_send(self, path, method, body, ip=""):
        if not self.is_otp_send(path, method):
            return None
        email = self.request_email(body)
        if not email:
            return None  # 邮箱缺失/非法交给上游校验，不猜键
        composite = email + "|" + (ip or "unknown")
        if not self.is_invited(email):
            body_out = self._dummy_body(email)
            self.audit("invite_gate_dummy", email=email, ip=ip,
                       verification_id=body_out["verification_id"],
                       decision="dummy", reason="not-invited")
            return {
                "status": 200, "body": body_out, "decision": "dummy",
                "block_reason": "not-invited", "headers": {},
            }

        now = time.time()
        with self.lock:
            buckets = [(self.send_events, email), (self.send_ip_events, composite)]
            for store, key in buckets:
                store[key] = [t for t in store.get(key, []) if now - t < self.send_long_window]
            reason = ""
            retry_after = 0
            window = ""
            for store, key in buckets:
                events = store[key]
                if events and now - events[-1] < self.cooldown:
                    reason = "send_cooldown"
                    # 距最后一次发码满 cooldown 的剩余秒数（向上取整，最少 1 秒）。
                    retry_after = int(math.ceil(self.cooldown - (now - events[-1])))
                    window = "cooldown"
                    break
                short = [t for t in events if now - t < self.send_short_window]
                if len(short) >= self.send_max_short or len(events) >= self.send_max_long:
                    reason = "send_rate_limit"
                    # 取触发阈值的那个 key 的最早事件到窗口边界；短窗优先（先解封者为准）。
                    if short and len(short) >= self.send_max_short:
                        retry_after = int(math.ceil(short[0] + self.send_short_window - now))
                        window = "short"
                    elif events:
                        retry_after = int(math.ceil(events[0] + self.send_long_window - now))
                        window = "long"
                    else:
                        retry_after = 1
                        window = "long"
                    break
            if reason:
                decision = self._blocked(429, "blocked", reason,
                                         "验证码发送太频繁，请稍后再试", "rate_limited")
                # 可观测性：只给前端重试提示用；错误码/文案/审计/头映射语义不变。
                decision["body"]["retry_after"] = max(1, retry_after)
                decision["body"]["window"] = window
                self.audit("send_blocked", email=email, ip=ip,
                           decision="blocked", reason=reason)
                return decision
            for store, key in buckets:
                store[key].append(now)
        self.audit("send_allowed", email=email, ip=ip, decision="allow")
        return None

    def check_verify(self, path, method, body, ip=""):
        if not self.is_otp_verify(path, method):
            return None
        email = self.request_email(body)
        if not email:
            return None
        composite = email + "|" + (ip or "unknown")
        now = time.time()
        with self.lock:
            buckets = [(self.verify_fails, email), (self.verify_ip_fails, composite)]
            for store, key in buckets:
                store[key] = [t for t in store.get(key, []) if now - t < self.verify_window]
            if any(len(store[key]) >= self.verify_fail_max for store, key in buckets):
                decision = self._blocked(429, "blocked", "verify_locked",
                                         "尝试次数过多，请稍后再试", "rate_limited")
                self.audit("verify_locked", email=email, ip=ip,
                           decision="blocked", reason="verify_locked")
                return decision
        return None

    # ---------- 上游响应后处理（仅 OTP 小 JSON，非 SSE） ----------

    def observe_upstream(self, path, method, raw, status, ip="", email=""):
        """返回 (bytes, int)。审计只记 HMAC，不记明文邮箱/OTP/token。"""
        raw = raw or b""
        payload = None
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            pass
        if not isinstance(payload, dict):
            payload = None
        if payload is not None:
            if not email:
                email = str(payload.get("email") or "")
            vid = str(payload.get("verification_id") or payload.get("verificationId") or "")
        else:
            vid = ""
        email = self.normalize_email(email)
        composite = email + "|" + (ip or "unknown")
        success = 200 <= status < 300
        is_verify = self.is_otp_verify(path, method)
        is_send = self.is_otp_send(path, method)

        if is_verify:
            if success:
                with self.lock:
                    for store, key in ((self.verify_fails, email), (self.verify_ip_fails, composite)):
                        store.pop(key, None)
                self.audit("verify_success", email=email, ip=ip, verification_id=vid,
                           status=status, decision="allow")
            else:
                with self.lock:
                    for store, key in ((self.verify_fails, email), (self.verify_ip_fails, composite)):
                        if not email:
                            continue
                        store.setdefault(key, []).append(time.time())
                self.audit("verify_failed", email=email, ip=ip, verification_id=vid,
                           status=status, decision="allow")

        out_status = status
        if (is_send or is_verify) and not success:
            # 码错/过期/verification_id 失效：同一状态码与同一文案，不泄露差异。
            out_status = 400
            raw = json.dumps(
                {"error": "invalid_request", "message": "验证码不正确或已过期，请重新获取"},
                ensure_ascii=False,
            ).encode("utf-8")
            self.audit("otp_error_normalized", email=email, ip=ip, verification_id=vid,
                       status=status, decision="normalize", reason="otp_error")
        elif isinstance(payload, dict):
            # 错误响应不回传任何账号存在性字段；成功发码保留 is_user 供 SDK
            # 选择 signIn/signUp（拆掉会让既有账号走 signUp 而登录失败）。
            for field in ("isExistingUser", "is_user"):
                if not (is_send and success and field == "is_user"):
                    payload.pop(field, None)
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return raw, out_status


guard = RelayGuard()
