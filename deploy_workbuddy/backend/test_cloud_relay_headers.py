"""cloud_relay 转发头策略单测：网关注入的 authorization 绝不透传，SDK token 只走自定义头。"""
import unittest

from cloud_relay import _forward_headers

DATA_PATH = ".cloud/database/rest/rpc/is_invited"
AUTH_PATH = ".cloud/auth/v1/verification"


class ForwardHeadersTests(unittest.TestCase):
    def test_gateway_auth_plus_sdk_token_forwards_only_sdk_token(self):
        incoming = [
            ("authorization", "Bearer gateway-injected-session"),
            ("x-yaya-cloud-token", "sdk-token-123"),
            ("content-type", "application/json"),
            ("x-wb-webapp-access-key", "wbpk_test"),
            ("accept", "application/json"),
        ]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertEqual(out.get("authorization"), "Bearer sdk-token-123")
        self.assertNotIn("x-yaya-cloud-token", out)
        self.assertEqual(out.get("content-type"), "application/json")
        self.assertEqual(out.get("x-wb-webapp-access-key"), "wbpk_test")
        self.assertEqual(out.get("accept"), "application/json")
        self.assertEqual(len(out), 4)

    def test_gateway_auth_only_forwards_no_authorization(self):
        incoming = [
            ("authorization", "Bearer gateway-injected-session"),
            ("content-type", "application/json"),
        ]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertNotIn("authorization", out)
        self.assertEqual(out, {"content-type": "application/json"})

    def test_auth_path_ignores_sdk_token_custom_header(self):
        incoming = [
            ("authorization", "Bearer gateway-injected-session"),
            ("x-yaya-cloud-token", "sdk-token-123"),
            ("content-type", "application/json"),
        ]
        out = _forward_headers(incoming, AUTH_PATH)
        self.assertNotIn("authorization", out)
        self.assertNotIn("x-yaya-cloud-token", out)
        self.assertEqual(out, {"content-type": "application/json"})

    def test_sdk_token_with_bearer_prefix_is_stripped(self):
        incoming = [("x-yaya-cloud-token", "Bearer  sdk-token-xyz")]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertEqual(out, {"authorization": "Bearer sdk-token-xyz"})

    def test_custom_header_never_forwarded(self):
        incoming = [
            ("x-yaya-cloud-token", "sdk-token-123"),
            ("content-type", "application/json"),
        ]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertNotIn("x-yaya-cloud-token", out)

    def test_unrelated_headers_dropped(self):
        incoming = [
            ("authorization", "Bearer gateway"),
            ("cookie", "session=abc"),
            ("user-agent", "Mozilla"),
            ("x-yaya-cloud-token", "sdk-token-123"),
        ]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertEqual(out, {"authorization": "Bearer sdk-token-123"})

    def test_case_insensitive_header_names(self):
        incoming = [
            ("AUTHORIZATION", "Bearer gateway"),
            ("X-YAYA-CLOUD-TOKEN", "sdk-token-123"),
            ("Content-Type", "application/json"),
        ]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertEqual(out, {
            "authorization": "Bearer sdk-token-123",
            "content-type": "application/json",
        })

    # TASK-0126：SDK .insert().select() 依赖 prefer: return=representation 回读新行 id。
    def test_prefer_return_representation_is_forwarded(self):
        incoming = [
            ("authorization", "Bearer gateway-injected-session"),
            ("x-yaya-cloud-token", "sdk-token-123"),
            ("content-type", "application/json"),
            ("prefer", "return=representation"),
        ]
        out = _forward_headers(incoming, ".cloud/database/rest/dialogue_turns?select=*")
        self.assertEqual(out.get("prefer"), "return=representation")
        self.assertEqual(out.get("authorization"), "Bearer sdk-token-123")
        self.assertNotIn("x-yaya-cloud-token", out)
        self.assertNotIn("authorization", [k for k, v in out.items() if v == "Bearer gateway-injected-session"])

    def test_prefer_forwarded_case_insensitively(self):
        out = _forward_headers([("Prefer", "return=representation")], DATA_PATH)
        self.assertEqual(out.get("prefer"), "return=representation")

    def test_prefer_without_sdk_token_still_isolated_from_gateway_auth(self):
        # prefer 加入白名单不得成为网关注入 authorization 的旁路。
        incoming = [
            ("authorization", "Bearer gateway-injected-session"),
            ("prefer", "return=representation"),
        ]
        out = _forward_headers(incoming, DATA_PATH)
        self.assertEqual(out, {"prefer": "return=representation"})
        self.assertNotIn("authorization", out)

    def test_auth_path_prefer_forwarded_but_no_token(self):
        # auth 路径即便带 prefer，也绝不透传 SDK token / 网关 authorization。
        incoming = [
            ("authorization", "Bearer gateway-injected-session"),
            ("x-yaya-cloud-token", "sdk-token-123"),
            ("prefer", "return=representation"),
        ]
        out = _forward_headers(incoming, AUTH_PATH)
        self.assertEqual(out, {"prefer": "return=representation"})
        self.assertNotIn("authorization", out)
        self.assertNotIn("x-yaya-cloud-token", out)


if __name__ == "__main__":
    unittest.main()
