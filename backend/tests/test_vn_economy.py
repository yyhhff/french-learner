"""TASK-0114 · VN XP 经济断言（方案 A，quality-lead 所有）。

运行（一律 venv python，cwd = backend）：
    D:/code/tool_box/data/cache/toolbox-venv/Scripts/python.exe -X utf8 \
        -m unittest tests.test_vn_economy -v

冻结口径（VN_P4_CONTRACT.md §2.5 + 方案 A 裁定）：
    xp_granted = min(本步通过 speech_act_match 的 dialogue_turn_ids 数 × 3, 12)
    - 只读：vn_step_atomic 零 xp_events 写入；VN 归因写 vn_trace。
    - 无 vn_choice/vn_event 新 source；chat 车道照发（detail=scene，日封顶 30）。
    - 第 5 轮照常判定/推进，只封顶 12；不得断言第 5 轮无效。
    - 成就 20XP 走 db.evaluate_achievements 独立事务、INSERT OR IGNORE 幂等。
复用 test_vn_step_atomic 的 World / make_payload / call_step 适配层。
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parents[1]
_ROOT = _BACKEND.parent
for _p in (str(_BACKEND), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import db  # noqa: E402
import gamify  # noqa: E402

from tests.test_vn_step_atomic import (  # noqa: E402
    BREAD_TEXT, CHOICE_BREAD, STEP_AVAILABLE, World, call_step, make_payload,
)

PER_TURN_XP = 3
STEP_CAP = 12
CHAT_CAP = 30
BAD_SOURCES = {"vn_choice", "vn_event"}
AWARD_CALL = re.compile(r"\baward\(\s*['\"]([a-z_]+)['\"]")


def _python_sources() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for path in sorted(_BACKEND.rglob("*.py")):
        if "tests" in path.parts:
            continue
        out.append((str(path.relative_to(_BACKEND)),
                    path.read_text(encoding="utf-8", errors="ignore")))
    return out


# ================================================================ A. 静态经济契约（无需 ENG 落盘）
class TestEconomyStatic(unittest.TestCase):
    def test_daily_caps_keys_are_closed_set(self):
        self.assertEqual(gamify.DAILY_CAPS["chat"], CHAT_CAP)
        self.assertEqual(set(gamify.DAILY_CAPS), {"chat", "shadow", "review", "read"})
        for banned in BAD_SOURCES:
            self.assertNotIn(banned, gamify.DAILY_CAPS, f"方案 A 禁止新增 {banned} source")

    def test_award_call_sources_subset_of_daily_caps(self):
        seen: set[str] = set()
        for name, text in _python_sources():
            for source in AWARD_CALL.findall(text):
                seen.add(source)
                with self.subTest(file=name, source=source):
                    self.assertIn(source, gamify.DAILY_CAPS,
                                  f"{name} 用了非白名单 XP source: {source}")
        self.assertTrue(seen, "未扫描到任何 award() 调用，静态扫描失效")

    def test_no_vn_choice_or_vn_event_literal_in_award_calls(self):
        for name, text in _python_sources():
            for source in AWARD_CALL.findall(text):
                with self.subTest(file=name, source=source):
                    self.assertNotIn(source, BAD_SOURCES,
                                     f"{name} 出现方案 A 禁止的 {source} 字面量")

    def test_contract_declares_formula_and_no_xp_events_write(self):
        text = (_ROOT / "docs" / "VN_P4_CONTRACT.md").read_text(encoding="utf-8")
        self.assertIn("xp_granted = min(", text)
        self.assertIn("不写 `xp_events`", text)
        self.assertIn("第 5 轮", text)

    def test_achievement_xp_is_20_and_idempotent_by_unique(self):
        self.assertEqual(db.XP_PER_ACHIEVEMENT, 20)
        schema = (_BACKEND / "db.py").read_text(encoding="utf-8")
        self.assertRegex(schema, r"UNIQUE\s*\(\s*user_id\s*,\s*code\s*\)")
        self.assertIn("INSERT OR IGNORE INTO achievements", schema)


# ================================================================ B. XP 运行时（ENG 落盘后运行）
@unittest.skipUnless(STEP_AVAILABLE, "ENG 实现未落盘：vn_step 服务函数/路由均未探测到")
class TestEconomyRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.run_id = self.world.create_run()

    def tearDown(self) -> None:
        self.world.close()

    def _turns(self, n: int) -> list[int]:
        return [self.world.add_turn(1, BREAD_TEXT) for _ in range(n)]

    def test_xp_granted_formula_per_turn_capped(self):
        """min(passed ×3, 12)：1/2/4 轮线性，5 轮封顶 12。"""
        for n, expected in ((1, 3), (2, 6), (4, 12), (5, 12)):
            rid = self.world.create_run()
            result = call_step(make_payload(rid, turn_ids=self._turns(n)))
            self.assertEqual(result["code"], 0, f"{n} 轮本应成功: {result}")
            self.assertEqual(result["xp_granted"], expected,
                             f"{n} 轮 xp_granted 应为 {expected}")

    def test_fifth_round_still_passes_and_advances(self):
        result = call_step(make_payload(self.run_id, turn_ids=self._turns(5)))
        self.assertEqual(result["code"], 0, "第 5 轮不得判失败")
        self.assertEqual(result["xp_granted"], STEP_CAP)
        self.assertGreater(result["state_json"]["tick"], 0, "第 5 轮剧情须照常推进")

    def test_vn_step_writes_zero_xp_events(self):
        result = call_step(make_payload(self.run_id, turn_ids=self._turns(3)))
        self.assertEqual(result["code"], 0)
        self.assertEqual(self.world.xp_rows(1), [], "vn_step_atomic 零 xp_events 写入")
        self.assertGreaterEqual(self.world.trace_count(self.run_id), 1, "VN 归因写 vn_trace")

    def test_xp_granted_ignores_unrelated_daily_chat_xp(self):
        """xp_granted 不随本任务外当日 chat XP 变化（不读当日汇总）。"""
        baseline = call_step(make_payload(self.world.create_run(), turn_ids=self._turns(2)))["xp_granted"]
        for _ in range(12):  # 造当日 chat XP，按函数实际 source 名称
            gamify.award("chat", 3, detail="unrelated_scene", user_id=1)
        after = call_step(make_payload(self.world.create_run(), turn_ids=self._turns(2)))["xp_granted"]
        self.assertEqual(after, baseline)

    def test_consumed_or_foreign_turn_not_counted(self):
        """混入未通过/已消费/不属本 run 的 turn_id → 该轮不计入且返回 41009。"""
        good = self._turns(2)
        foreign = self.world.add_turn(2, BREAD_TEXT)  # 属主 uid=2，不属本 run
        self.assertEqual(call_step(make_payload(self.run_id, turn_ids=good))["code"], 0)
        mixed = make_payload(self.world.create_run(), turn_ids=[good[0], foreign])
        result = call_step(mixed)
        self.assertEqual(result["code"], 41009)
        self.assertNotEqual(result.get("xp_granted"), 2 * 3 + 3)

    def test_chat_lane_accumulates_with_scene_detail_and_daily_cap(self):
        """①chat 累进(detail=scene)≤12；日累计≤30，detail 不被 VN 覆写。"""
        call_step(make_payload(self.run_id, turn_ids=self._turns(5)))
        for _ in range(5):
            gamify.award("chat", 3, detail=CHOICE_BREAD, user_id=1)
        rows = [r for r in self.world.xp_rows(1, "chat") if r["detail"] == CHOICE_BREAD]
        self.assertTrue(rows, "chat XP detail 必须是 scene_id")
        self.assertLessEqual(sum(r["amount"] for r in rows), CHAT_CAP)
        self.assertLessEqual(sum(r["amount"] for r in self.world.xp_rows(1, "chat")), CHAT_CAP)

    def test_effects_xp_creates_no_second_credit(self):
        before_rows = self.world.xp_rows(1)
        result = call_step(make_payload(self.run_id, turn_ids=self._turns(3)))
        self.assertEqual(result["code"], 0)
        self.assertEqual(len(self.world.xp_rows(1)), len(before_rows),
                         "effects.xp 不得产生第二笔 xp_events 写入")

    def test_achievement_20xp_independent_and_idempotent(self):
        """③成就 20XP 独立事务、UNIQUE 幂等：重复 evaluate 不二次发放。"""
        for _ in range(2):
            self.world.add_turn(1, BREAD_TEXT)
        conn = self.world._connect()
        conn.execute("UPDATE users SET xp=0 WHERE id=1")
        conn.commit()
        conn.close()
        db.evaluate_achievements(1)
        conn = self.world._connect()
        xp_after_first = conn.execute("SELECT xp FROM users WHERE id=1").fetchone()[0]
        conn.close()
        self.assertGreaterEqual(xp_after_first, 20)
        db.evaluate_achievements(1)
        conn = self.world._connect()
        xp_after_second = conn.execute("SELECT xp FROM users WHERE id=1").fetchone()[0]
        conn.close()
        self.assertEqual(xp_after_second, xp_after_first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
