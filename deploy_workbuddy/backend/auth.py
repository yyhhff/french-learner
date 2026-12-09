"""账号认证纯逻辑：密码哈希、会话、令牌、邮件、限流。

硬约束：零新依赖（hashlib / hmac / secrets / os / smtplib / sqlite3 via db）。
不直接碰 HTTP 层；错误统一抛 common.ApiError。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import db
from common import ApiError

logger = logging.getLogger("yaya.auth")

_ALG = "pbkdf2_sha256"
_ROUNDS = 600000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_WEAK_PASSWORDS = {
    "123456", "1234567", "12345678", "123456789", "1234567890",
    "password", "password1", "passw0rd", "qwerty", "abc123",
    "111111", "000000", "admin", "admin123", "letmein", "iloveyou",
    "monkey", "654321", "a123456", "password123",
}

_SESSION_TTL_DAYS = 30
_SLIDING_DAYS = 7
_TOKEN_TTL_MINUTES = 30

# 登录限流：key=(email, ip) → (失败次数, 窗口起点 monotonic)
_login_attempts: dict[tuple[str, str], tuple[int, float]] = {}
_login_lock = threading.Lock()
_MAX_FAILS = 5
_LOCK_SECONDS = 15 * 60


# ---------------------------------------------------------------- 密码

def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(pwd: str) -> str:
    """pbkdf2_sha256$600000$<b64url salt>$<b64url digest>。"""
    if not isinstance(pwd, str):
        raise ApiError(40001, 400, "密码格式不对哦～")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", pwd.encode("utf-8"), salt, _ROUNDS, dklen=32
    )
    return f"{_ALG}${_ROUNDS}${_b64url(salt)}${_b64url(digest)}"


def verify_password(pwd: str, stored: str | None) -> bool:
    """常量时间比较；格式损坏/类型异常一律 False，绝不抛。"""
    if not isinstance(pwd, str) or not isinstance(stored, str):
        return False
    try:
        alg, rounds_s, salt_s, digest_s = stored.split("$")
        if alg != _ALG:
            return False
        rounds = int(rounds_s)
        if rounds <= 0 or rounds > 10_000_000:
            return False
        salt = _b64url_decode(salt_s)
        expected = _b64url_decode(digest_s)
        if not expected:
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", pwd.encode("utf-8"), salt, rounds, dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except Exception:  # noqa: BLE001 — 损坏存储不可让登录 500
        return False


def validate_password(pwd) -> None:
    """≥8 位且含字母+数字，拒绝常见弱密码；失败抛 ApiError(40001)。"""
    if not isinstance(pwd, str) or len(pwd) < 8:
        raise ApiError(40001, 400, "密码至少 8 位，而且要同时有字母和数字哦～")
    if not re.search(r"[A-Za-z]", pwd) or not re.search(r"\d", pwd):
        raise ApiError(40001, 400, "密码至少 8 位，而且要同时有字母和数字哦～")
    if pwd.strip().lower() in _WEAK_PASSWORDS:
        raise ApiError(40001, 400, "这个密码太常见啦，换一个吧～")


def normalize_email(raw) -> str:
    """入库/登录统一 strip().lower()；格式不对抛 ApiError(40001)。"""
    if not isinstance(raw, str):
        raise ApiError(40001, 400, "邮箱格式不对哦～")
    email = raw.strip().lower()
    if not email or not _EMAIL_RE.fullmatch(email):
        raise ApiError(40001, 400, "邮箱格式不对哦～")
    return email


# ---------------------------------------------------------------- 令牌工具

def make_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- 会话

def create_session(user_id: int) -> str:
    """建会话并返回明文 token；库中只存 sha256(token)。"""
    token = make_token()
    now = db.now_iso()
    conn = db.get_conn()
    try:
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (hash_token(token), user_id, now, db.iso_days_from_now(_SESSION_TTL_DAYS), now),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def get_session_user(token: str | None) -> int | None:
    """查会话 + 过期判断；距过期 <7 天则滑动续期到 30 天。无会话返回 None。"""
    if not token or not isinstance(token, str):
        return None
    token_hash = hash_token(token)
    now = db.now_iso()
    conn = db.get_conn()
    try:
        row = conn.execute(
            "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if row is None:
            return None
        if row["expires_at"] <= now:  # ISO8601 UTC 同格式，字典序即时间序
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            conn.commit()
            return None
        try:
            expires = datetime.strptime(
                row["expires_at"], "%Y-%m-%dT%H:%M:%SZ"
            ).replace(tzinfo=timezone.utc)
            if expires - datetime.now(timezone.utc) < timedelta(days=_SLIDING_DAYS):
                conn.execute(
                    "UPDATE sessions SET expires_at = ?, last_seen_at = ? WHERE token_hash = ?",
                    (db.iso_days_from_now(_SESSION_TTL_DAYS), now, token_hash),
                )
                conn.commit()
        except (ValueError, TypeError):
            pass  # 历史脏数据不影响身份判定
        return int(row["user_id"])
    finally:
        conn.close()


def delete_session(token: str | None) -> None:
    if not token:
        return
    conn = db.get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
        conn.commit()
    finally:
        conn.close()


def delete_user_sessions(user_id: int) -> None:
    conn = db.get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- 验证 / 找回令牌

def create_auth_token(user_id: int, token_type: str) -> str:
    """30 分钟有效、一次性；库中只存哈希。"""
    token = make_token()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=_TOKEN_TTL_MINUTES)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = db.get_conn()
    try:
        conn.execute(
            "INSERT INTO auth_tokens (token_hash, user_id, type, expires_at, used_at, created_at) "
            "VALUES (?, ?, ?, ?, NULL, ?)",
            (hash_token(token), user_id, token_type, expires_at, db.now_iso()),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def consume_auth_token(token: str | None, token_type: str) -> int | None:
    """校验并原子地标记已使用；无效/过期/已用一律 None。"""
    if not token or not isinstance(token, str):
        return None
    now = db.now_iso()
    conn = db.get_conn()
    try:
        cur = conn.execute(
            "UPDATE auth_tokens SET used_at = ? "
            "WHERE token_hash = ? AND type = ? AND used_at IS NULL AND expires_at > ?",
            (now, hash_token(token), token_type, now),
        )
        if cur.rowcount != 1:
            return None
        row = conn.execute(
            "SELECT user_id FROM auth_tokens WHERE token_hash = ?", (hash_token(token),)
        ).fetchone()
        conn.commit()
        return int(row["user_id"]) if row else None
    finally:
        conn.close()


# ---------------------------------------------------------------- 邮件

def send_mail(to: str, subject: str, body: str) -> bool:
    """未配置 SMTP 时静默跳过返回 False；配置后失败也不抛，只记服务端日志。"""
    host = os.environ.get("YAYA_SMTP_HOST", "").strip()
    port = os.environ.get("YAYA_SMTP_PORT", "").strip()
    user = os.environ.get("YAYA_SMTP_USER", "").strip()
    password = os.environ.get("YAYA_SMTP_PASS", "")
    sender = os.environ.get("YAYA_SMTP_FROM", "").strip()
    if not (host and port and user and password and sender):
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = to
        msg.set_content(body)
        with smtplib.SMTP_SSL(host, int(port), timeout=10) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001 — 邮件是增益功能，绝不阻塞注册/找回
        logger.warning("发送邮件失败（%s）：%s", to, exc)
        return False


# ---------------------------------------------------------------- 登录限流

def _limit_key(email: str, ip: str) -> tuple[str, str]:
    return (email.strip().lower(), ip or "")


def check_login_limit(email: str, ip: str) -> None:
    """超限抛 ApiError(42901)；15 分钟窗口到期自动清。"""
    key = _limit_key(email, ip)
    now = time.monotonic()
    with _login_lock:
        state = _login_attempts.get(key)
        if not state:
            return
        count, started = state
        if now - started >= _LOCK_SECONDS:
            _login_attempts.pop(key, None)
            return
        if count >= _MAX_FAILS:
            raise ApiError(42901, 429, "尝试太多次啦，15 分钟后再试一次吧～")


def note_login_failure(email: str, ip: str) -> None:
    key = _limit_key(email, ip)
    now = time.monotonic()
    with _login_lock:
        count, started = _login_attempts.get(key, (0, now))
        if now - started >= _LOCK_SECONDS:
            count, started = 0, now
        _login_attempts[key] = (count + 1, started)


def clear_login_failures(email: str, ip: str) -> None:
    with _login_lock:
        _login_attempts.pop(_limit_key(email, ip), None)


__all__ = [
    "hash_password", "verify_password", "validate_password", "normalize_email",
    "make_token", "hash_token", "create_session", "get_session_user",
    "delete_session", "delete_user_sessions", "create_auth_token",
    "consume_auth_token", "send_mail", "check_login_limit",
    "note_login_failure", "clear_login_failures",
]
