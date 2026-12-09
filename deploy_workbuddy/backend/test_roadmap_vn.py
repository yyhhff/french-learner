"""TASK-0123 剧情线路线图：面客常量结构与敏感文案检查（纯数据，无网络/DB）。"""
import re
import unittest

from common import VN_ROADMAP_DEFS, ROADMAP_DEFS

TECH_RE = re.compile(
    r"TASK-\d+|SQL|RPC|golden|xp_events|content_version|vn_step_atomic|定稿|判分规则|存档|序章|第[一二三四五六七]章"
)


class VnRoadmapDefsTests(unittest.TestCase):
    def test_node_count_and_status_split(self):
        # 面客化：只展示用户可感知内容（1 个可玩 + 3 个剧情规划），不展示开发地基。
        self.assertEqual(len(VN_ROADMAP_DEFS), 4)
        self.assertEqual(sum(1 for r in VN_ROADMAP_DEFS if r["status"] == "done"), 1)
        self.assertEqual(sum(1 for r in VN_ROADMAP_DEFS if r["status"] == "active"), 0)
        self.assertEqual(sum(1 for r in VN_ROADMAP_DEFS if r["status"] == "planned"), 3)

    def test_required_fields_and_no_tech_words(self):
        for r in VN_ROADMAP_DEFS:
            for key in ("version", "title", "theme", "status", "desc", "features"):
                self.assertIn(key, r, f"{r.get('version')} 缺字段 {key}")
            blob = " ".join([r["desc"], r["theme"], r["title"], " ".join(r["features"])])
            self.assertIsNone(TECH_RE.search(blob), f"{r['version']} 含技术黑话/任务号")

    def test_planned_has_no_date(self):
        for r in VN_ROADMAP_DEFS:
            if r["status"] == "planned":
                self.assertIsNone(r.get("date"), f"{r['version']} planned 不应有日期")

    def test_independent_from_main_line(self):
        main_versions = {r["version"] for r in ROADMAP_DEFS}
        vn_versions = {r["version"] for r in VN_ROADMAP_DEFS}
        self.assertFalse(main_versions & vn_versions, "剧情线与主线版本号不应冲突")

    def test_star_import_exposes_vn_defs(self):
        # 回归：router 用 `from common import *`，__all__ 漏加会让 /api/roadmap 500。
        ns = {}
        exec("from common import *", ns)
        self.assertIn("VN_ROADMAP_DEFS", ns, "common.__all__ 必须导出 VN_ROADMAP_DEFS")

    def test_router_returns_vn_fields(self):
        # 直接调用 router 协程，验证响应体含剧情线数据（无需启动服务）。
        import asyncio
        import importlib.util
        from pathlib import Path

        router_path = Path(__file__).resolve().parent / "routers" / "roadmap.py"
        spec = importlib.util.spec_from_file_location("router_roadmap_test", router_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        resp = asyncio.run(mod.roadmap())
        body = __import__("json").loads(resp.body)
        self.assertEqual(body["code"], 0)
        data = body["data"]
        self.assertEqual(len(data["vn_items"]), 4)
        self.assertEqual(data["vn_done_count"], 1)
        self.assertEqual(data["vn_current_version"], "已上线")


if __name__ == "__main__":
    unittest.main()
