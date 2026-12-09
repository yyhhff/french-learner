"""TASK-0120 第二层：429 响应体的 retry_after / window 字段与透传断言。

只验证新增可观测字段；白名单、同构假码、审计、验码锁定等语义由既有测试守护。
"""
import json
import unittest
from unittest.mock import patch

from cloud_relay import _guard_response
from relay_guard import RelayGuard

EMAIL = "retry@example.com"
IP = "203.0.113.7"
SEND_PATH = ".cloud/auth/v1/verification"
VERIFY_PATH = ".cloud/auth/v1/verification/verify"
NOW = 1_700_000_000.0


class SendRetryBodyTests(unittest.TestCase):
    def setUp(self):
        self.guard = RelayGuard()
        self.guard.cooldown = 60
        self.guard.send_short_window = 600
        self.guard.send_max_short = 3
        self.guard.send_long_window = 3600
        self.guard.send_max_long = 5

    def _check_send(self):
        body = json.dumps({"email": EMAIL}).encode("utf-8")
        with patch.object(self.guard, "is_invited", return_value=True), \
                patch("relay_guard.time.time", return_value=NOW):
            return self.guard.check_send(SEND_PATH, "POST", body, IP)

    def test_cooldown_429_reports_remaining_seconds_and_window(self):
        self.guard.send_events[EMAIL] = [NOW - 10]
        decision = self._check_send()
        self.assertEqual(decision["status"], 429)
        self.assertEqual(decision["decision"], "blocked")
        self.assertEqual(decision["block_reason"], "send_cooldown")
        self.assertEqual(decision["body"]["error"], "rate_limited")
        self.assertEqual(decision["body"]["message"], "验证码发送太频繁，请稍后再试")
        self.assertEqual(decision["body"]["window"], "cooldown")
        self.assertEqual(decision["body"]["retry_after"], 50)

    def test_short_window_429_reports_earliest_event_boundary(self):
        self.guard.cooldown = 0
        self.guard.send_short_window = 10
        self.guard.send_max_short = 2
        self.guard.send_events[EMAIL] = [NOW - 8.2, NOW - 8.1]
        decision = self._check_send()
        self.assertEqual(decision["block_reason"], "send_rate_limit")
        self.assertEqual(decision["body"]["window"], "short")
        self.assertEqual(decision["body"]["retry_after"], 2)

    def test_long_window_429_reports_earliest_event_boundary(self):
        self.guard.cooldown = 0
        self.guard.send_short_window = 10
        self.guard.send_max_short = 100
        self.guard.send_long_window = 30
        self.guard.send_max_long = 2
        self.guard.send_events[EMAIL] = [NOW - 20, NOW - 19]
        decision = self._check_send()
        self.assertEqual(decision["block_reason"], "send_rate_limit")
        self.assertEqual(decision["body"]["window"], "long")
        self.assertEqual(decision["body"]["retry_after"], 10)

    def test_verify_locked_429_keeps_original_body_shape(self):
        self.guard.verify_fails[EMAIL] = [NOW - 10] * self.guard.verify_fail_max
        body = json.dumps({"email": EMAIL}).encode("utf-8")
        with patch("relay_guard.time.time", return_value=NOW):
            decision = self.guard.check_verify(VERIFY_PATH, "POST", body, IP)
        self.assertEqual(decision["status"], 429)
        self.assertEqual(decision["block_reason"], "verify_locked")
        self.assertEqual(decision["body"], {
            "error": "rate_limited", "message": "尝试次数过多，请稍后再试"
        })

    def test_guard_response_forwards_new_body_fields(self):
        decision = {
            "status": 429,
            "body": {
                "error": "rate_limited", "message": "验证码发送太频繁，请稍后再试",
                "retry_after": 42, "window": "cooldown"
            },
            "headers": {},
        }
        resp = _guard_response(decision)
        self.assertEqual(resp.status_code, 429)
        payload = json.loads(resp.body)
        self.assertEqual(payload["retry_after"], 42)
        self.assertEqual(payload["window"], "cooldown")


if __name__ == "__main__":
    unittest.main()
