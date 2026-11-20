"""TASK-0083 夜班 OP-08：db.py（数据层）单测（测试批 4）。

运行（单文件）：cd tools/french-learner/backend && python -m unittest tests.test_db -v
合并回归：cd tools/french-learner/backend && python -X utf8 -m unittest discover -s tests -t . -p "test_*.py" -v

硬约束（夜班章程 + TASK-0083 红线）：
- DB 全部 tmp 路径：DbTestBase 把 db.DATA_DIR / db.DB_PATH 重定向到 tempfile 临时目录，
  每用例独立建库、用后即焚；并内置"路径已离开真实库"断言双保险——
  绝不读写真实 backend/data/yaya.db。
- 只新增本测试文件，不改产品代码（db.py 公共区只测不修）；契约偏差只记录不修。
- 零网络、零 GLM、零新增依赖（unittest + sqlite3 标准库）。

覆盖对照（db.py 实际签名 → 用例）：
  init_db 建表幂等 / 15 表齐全 / is_empty        → TestInitDb
  scenes 读取（list 排序 / get 命中与未命中）      → TestScenes
  dialogue_turns CRUD / 预置投影 / 历史过滤清空    → TestDialogueTurns
  word_cards + review_logs 往返 / 查重 / 到期队列  → TestWordCardsReview
  users 活动 streak / cefr / profile_initialized  → TestUser
  attempts 往返 / CHECK 约束                      → TestAttempts
  pronunciation_progress 幂等 upsert / 只增不减    → TestPronProgress
  skill_events 过滤 / EWMA 重放 / 快照幂等         → TestSkillProfile
  achievements 判定 + XP 幂等                     → TestAchievements
  feedback 预设方向 / 汇总聚合                    → TestFeedback
  reading_logs UNIQUE 幂等                        → TestReadingLogs
  collect_input_words 收词 / 回填 / 跳过           → TestCollectInputWords
  UNIQUE 约束行为固化                             → TestConstraints
  NULL/缺省字段双向保真                           → TestNullHandling
  输入流三表读取与排序                            → TestInputTexts
  get_profile / get_retention 聚合口径             → TestProfileRetention
  多线程只读并发（浅）                            → TestConcurrencyRead
"""
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import db  # noqa: E402

# 模块导入时抓取真实路径仅用于"双保险"断言，全程不打开该文件
_REAL_DB_PATH = db.DB_PATH
_REAL_DATA_DIR = db.DATA_DIR

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

ALL_TABLES = {
    "users", "scenes", "dialogue_turns", "word_cards", "review_logs",
    "input_texts", "input_lines", "input_words", "reading_logs",
    "attempts", "pronunciation_progress", "skill_events", "skill_profile",
    "achievements", "feedback",
}

PROFILE_STATS_KEYS = {
    "due_cards_count", "new_words_week", "mastered_count", "accuracy",
    "total_cards", "dialogue_count", "review_count", "read_count", "last_read",
}


class DbTestBase(unittest.TestCase):
    """公共底座：DATA_DIR/DB_PATH → tempfile，每用例独立 init_db。"""

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory(prefix="yaya_db_ut_")
        self.addCleanup(tmpdir.cleanup)
        self.data_dir = Path(tmpdir.name) / "data"
        self.db_path = self.data_dir / "yaya.db"
        for attr, value in (("DATA_DIR", self.data_dir), ("DB_PATH", self.db_path)):
            patcher = mock.patch.object(db, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        # 双保险：确认重定向生效且不在真实库/真实数据目录里
        self.assertEqual(db.DB_PATH, self.db_path)
        self.assertNotEqual(db.DB_PATH, _REAL_DB_PATH)
        self.assertNotEqual(db.DATA_DIR, _REAL_DATA_DIR)
        db.init_db()

    # ------------------------------------------------ 原始插数助手（走同一 tmp 连接）

    def raw_exec(self, sql, params=()):
        conn = db.get_conn()
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur
        finally:
            conn.close()

    def raw_count(self, table, where="1=1", params=()):
        conn = db.get_conn()
        try:
            return conn.execute(
                f"SELECT COUNT(*) AS n FROM {table} WHERE {where}", params
            ).fetchone()["n"]
        finally:
            conn.close()

    def insert_scene(self, sid="cafe", title="咖啡馆", sort_order=0, **extra):
        self.raw_exec(
            "INSERT INTO scenes (id, title, description, emoji, color, cefr_level, sort_order) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sid, title, extra.get("description"), extra.get("emoji"),
             extra.get("color"), extra.get("cefr_level"), sort_order),
        )

    def insert_user(self, uid=1, username="k", xp=0, streak=0,
                    last_active=None, cefr=None, target=None):
        self.raw_exec(
            "INSERT INTO users (id, username, cefr_level, target_level, xp, streak_days, "
            "last_active_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, username, cefr, target, xp, streak, last_active, db.now_iso()),
        )

    def insert_preset_turn(self, scene_id="cafe", role="coach", fr="Bonjour !",
                           cn="你好！", is_correction=0):
        # 种子预置对话以 created_at IS NULL 标识（get_start_dialogue 的识别口径）
        self.raw_exec(
            "INSERT INTO dialogue_turns (user_id, scene_id, role, fr, cn, "
            "recast_of, explanation, is_correction, created_at) "
            "VALUES (1, ?, ?, ?, ?, NULL, NULL, ?, NULL)",
            (scene_id, role, fr, cn, is_correction),
        )

    def insert_card_raw(self, word, created_at, user_id=1, scene_id=None):
        self.raw_exec(
            "INSERT INTO word_cards (user_id, word, meaning, pos, example, pronunciation, "
            "cefr_level, source_scene_id, created_at) VALUES (?, ?, NULL, NULL, NULL, NULL, "
            "NULL, ?, ?)",
            (user_id, word, scene_id, created_at),
        )

    def insert_input_text(self, tid="t1", cefr="A1", sort_order=0, title="短文"):
        self.raw_exec(
            "INSERT INTO input_texts (id, title, format, cefr_level, topic, body_fr, body_cn, "
            "word_count, sort_order, created_at, updated_at) "
            "VALUES (?, ?, 'dialogue', ?, '日常', 'Bonjour.', '你好。', 2, ?, ?, ?)",
            (tid, title, cefr, sort_order, db.now_iso(), db.now_iso()),
        )

    def insert_input_word(self, tid, word, meaning, line_seq=1, **extra):
        self.raw_exec(
            "INSERT INTO input_words (text_id, line_seq, word, meaning, pos, cefr_level, "
            "example, pronunciation) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, line_seq, word, meaning, extra.get("pos"), extra.get("cefr_level"),
             extra.get("example"), extra.get("pronunciation")),
        )


# ---------------------------------------------------------------- 建表 / 连接

class TestInitDb(DbTestBase):
    """init_db 幂等 + 表清单 + is_empty 口径。"""

    def test_init_db_twice_no_error(self):
        # 基座 setUp 已 init 一次；再连跑两次验证 CREATE IF NOT EXISTS 幂等
        db.init_db()
        db.init_db()

    def test_all_tables_created(self):
        conn = db.get_conn()
        try:
            names = {r["name"] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        finally:
            conn.close()
        self.assertTrue(ALL_TABLES.issubset(names))

    def test_is_empty_fresh_true(self):
        self.assertTrue(db.is_empty())

    def test_is_empty_after_user_false(self):
        self.insert_user(1)
        self.assertFalse(db.is_empty())


# ---------------------------------------------------------------- 场景

class TestScenes(DbTestBase):
    """scenes 只读函数：sort_order 升序（同序按 id）、get 命中/未命中。"""

    def test_list_scenes_sorted(self):
        self.insert_scene("cafe", sort_order=1)
        self.insert_scene("park", sort_order=0)
        self.insert_scene("bistro", sort_order=1)
        self.assertEqual([s["id"] for s in db.list_scenes()], ["park", "bistro", "cafe"])

    def test_get_scene_found(self):
        self.insert_scene("cafe", title="咖啡馆", cefr_level="A1", sort_order=3)
        scene = db.get_scene("cafe")
        self.assertEqual(scene["id"], "cafe")
        self.assertEqual(scene["title"], "咖啡馆")
        self.assertEqual(scene["cefr_level"], "A1")
        self.assertEqual(scene["sort_order"], 3)

    def test_get_scene_missing_none(self):
        self.assertIsNone(db.get_scene("nope"))


# ---------------------------------------------------------------- 对话轮

class TestDialogueTurns(DbTestBase):
    """dialogue_turns：写入往返、布尔转换、预置/真实对话的读写分离。"""

    def test_add_dialogue_turn_roundtrip_defaults(self):
        out = db.add_dialogue_turn(1, "cafe", "user", "Bonjour", None)
        self.assertEqual(
            set(out.keys()),
            {"id", "role", "fr", "cn", "recast_of", "explanation",
             "is_correction", "created_at"},
        )
        self.assertIsInstance(out["id"], int)
        self.assertEqual((out["role"], out["fr"], out["cn"]), ("user", "Bonjour", None))
        self.assertIsNone(out["recast_of"])
        self.assertIsNone(out["explanation"])
        self.assertIs(out["is_correction"], False)  # 缺省 False 且是 bool
        self.assertRegex(out["created_at"], ISO_RE)

    def test_add_dialogue_turn_correction_bool_true(self):
        # 布尔入参 → 库内 INTEGER 1 → 出参 Python bool True（双向转换）
        out = db.add_dialogue_turn(1, "cafe", "coach", "Bon jour", "Bonjour",
                                   recast_of="Bonjour", explanation="分写", is_correction=True)
        self.assertIs(out["is_correction"], True)
        self.assertEqual(out["recast_of"], "Bonjour")
        self.assertEqual(out["explanation"], "分写")
        conn = db.get_conn()
        try:
            self.assertEqual(conn.execute(
                "SELECT is_correction FROM dialogue_turns WHERE id = ?",
                (out["id"],)).fetchone()["is_correction"], 1)
        finally:
            conn.close()

    def test_bool_conversion_both_directions(self):
        # 0/1 ↔ False/True：两条真实对话读回后布尔类型与值都正确
        db.add_dialogue_turn(1, "cafe", "user", "A", None, is_correction=False)
        db.add_dialogue_turn(1, "cafe", "user", "B", None, is_correction=True)
        history = db.list_dialogue_history(1)
        self.assertIs(history[0]["is_correction"], False)
        self.assertIs(history[1]["is_correction"], True)

    def test_preset_turn_projection_nulls(self):
        # 契约：preset 出参 id/recast_of/explanation/created_at 均 null，is_correction 恒 False
        self.insert_preset_turn("cafe", is_correction=1)  # 库里 1 也被 preset 投影覆盖
        preset = db.get_start_dialogue("cafe")[0]
        self.assertIsNone(preset["id"])
        self.assertIsNone(preset["recast_of"])
        self.assertIsNone(preset["explanation"])
        self.assertIsNone(preset["created_at"])
        self.assertIs(preset["is_correction"], False)
        self.assertEqual((preset["role"], preset["fr"], preset["cn"]),
                         ("coach", "Bonjour !", "你好！"))

    def test_start_dialogue_only_null_created_at(self):
        # 预置行（created_at NULL）与真实轮（非 NULL）同场景共存时只返回预置行
        self.insert_preset_turn("cafe")
        db.add_dialogue_turn(1, "cafe", "user", "Salut", None)
        self.assertEqual(len(db.get_start_dialogue("cafe")), 1)
        self.assertEqual(db.get_start_dialogue("nope"), [])  # 不存在的场景 → 空

    def test_list_history_excludes_preset_and_ascending(self):
        self.insert_preset_turn("cafe")
        ids = [db.add_dialogue_turn(1, "cafe", "user", f"ligne{i}", None)["id"]
               for i in range(3)]
        history = db.list_dialogue_history(1)
        self.assertEqual([t["id"] for t in history], ids)  # 按 id 正序
        self.assertNotIn(ids[0], [t["id"] for t in db.get_start_dialogue("cafe")])
        # LIMIT 取最近的 N 条，仍按正序返回
        tail = db.list_dialogue_history(1, limit=2)
        self.assertEqual([t["id"] for t in tail], ids[1:])

    def test_list_history_scene_filter(self):
        db.add_dialogue_turn(1, "cafe", "user", "cafe1", None)
        db.add_dialogue_turn(1, "park", "user", "park1", None)
        cafe = db.list_dialogue_history(1, scene_id="cafe")
        self.assertEqual([t["fr"] for t in cafe], ["cafe1"])

    def test_clear_history_keeps_presets_and_returns_count(self):
        self.insert_preset_turn("cafe")
        for i in range(3):
            db.add_dialogue_turn(1, "cafe", "user", f"m{i}", None)
        removed = db.clear_dialogue_history(1)
        self.assertEqual(removed, 3)
        self.assertEqual(db.list_dialogue_history(1), [])
        self.assertEqual(len(db.get_start_dialogue("cafe")), 1)  # 预置行保留
        # 按 scene 过滤只删该场景
        db.add_dialogue_turn(1, "cafe", "user", "c", None)
        db.add_dialogue_turn(1, "park", "user", "p", None)
        self.assertEqual(db.clear_dialogue_history(1, scene_id="park"), 1)
        self.assertEqual(len(db.list_dialogue_history(1)), 1)


# ---------------------------------------------------------------- 生词卡 + 复习

class TestWordCardsReview(DbTestBase):
    """word_cards 查重建卡 + review_logs 初始态/更新/到期队列。"""

    def test_create_card_roundtrip_all_fields(self):
        card = db.create_card(
            1, "chien", "狗", "nom", example="Le chien aboie.",
            pronunciation="/ʃjɛ̃/", cefr_level="A1", source_scene_id="cafe")
        self.assertIsInstance(card["id"], int)
        self.assertEqual(card["word"], "chien")
        self.assertEqual(card["meaning"], "狗")
        self.assertEqual(card["pos"], "nom")
        self.assertEqual(card["example"], "Le chien aboie.")
        self.assertEqual(card["pronunciation"], "/ʃjɛ̃/")
        self.assertEqual(card["cefr_level"], "A1")
        self.assertEqual(card["source_scene_id"], "cafe")
        self.assertRegex(card["created_at"], ISO_RE)

    def test_create_card_duplicate_returns_existing(self):
        # 查重：同 (user, word) 二次建卡返回已有卡，不新增卡也不新增初始复习记录
        first = db.create_card(1, "chien", "狗", None)
        second = db.create_card(1, "chien", "另一个意思", None)
        self.assertEqual(second["id"], first["id"])
        self.assertEqual(second["meaning"], "狗")  # 已有卡原样返回
        self.assertEqual(len(db.list_cards()), 1)  # 缺省 user_id=1
        self.assertEqual(self.raw_count("review_logs"), 1)

    def test_card_exists(self):
        self.assertFalse(db.card_exists(1, "chien"))
        db.create_card(1, "chien", None, None)
        self.assertTrue(db.card_exists(1, "chien"))
        self.assertFalse(db.card_exists(2, "chien"))  # 按 user 隔离

    def test_create_card_syncs_initial_review_log(self):
        # 建卡同步插初始 review_logs：reps 0 / EF 2.5 / interval 0 / next_due=建卡时刻
        card = db.create_card(1, "chien", None, None)
        state = db.get_review_state(card["id"])
        self.assertEqual(state["repetitions"], 0)
        self.assertEqual(state["ease_factor"], 2.5)
        self.assertEqual(state["interval_days"], 0)
        self.assertEqual(state["total_reviews"], 0)
        self.assertRegex(state["next_due"], ISO_RE)

    def test_update_review_updates_state_and_increments_total(self):
        card = db.create_card(1, "chien", None, None)
        db.update_review(card["id"], {"repetitions": 1, "ease_factor": 2.6,
                                      "interval_days": 6}, "2099-01-01T00:00:00Z")
        state = db.get_review_state(card["id"])
        self.assertEqual(state["repetitions"], 1)
        self.assertEqual(state["ease_factor"], 2.6)
        self.assertEqual(state["interval_days"], 6)
        self.assertEqual(state["next_due"], "2099-01-01T00:00:00Z")
        self.assertEqual(state["total_reviews"], 1)  # 服务端累加，非覆写
        self.assertEqual(
            self.raw_count("review_logs", "card_id = ? AND last_reviewed_at IS NOT NULL",
                           (card["id"],)), 1)  # last_reviewed_at 由服务端写入

    def test_count_due_reviews(self):
        card = db.create_card(1, "chien", None, None)
        self.assertEqual(db.count_due_reviews(), 1)  # 初始 next_due=now 即到期
        db.update_review(card["id"], {"repetitions": 1, "ease_factor": 2.5,
                                      "interval_days": 6}, "2099-01-01T00:00:00Z")
        self.assertEqual(db.count_due_reviews(), 0)

    def test_list_due_reviews_orders_and_attaches_state(self):
        c1 = db.create_card(1, "a", None, None)
        c2 = db.create_card(1, "b", None, None)
        db.update_review(c1["id"], {"repetitions": 0, "ease_factor": 2.5,
                                    "interval_days": 1}, "2026-01-01T00:00:00Z")
        db.update_review(c2["id"], {"repetitions": 2, "ease_factor": 2.4,
                                    "interval_days": 3}, "2026-01-02T00:00:00Z")
        due = db.list_due_reviews()
        self.assertEqual([c["word"] for c in due], ["a", "b"])  # next_due 早的在前
        self.assertEqual(due[0]["review_state"]["next_due"], "2026-01-01T00:00:00Z")
        self.assertEqual(due[1]["review_state"]["repetitions"], 2)
        self.assertEqual(due[0]["word"], "a")  # 卡字段完整

    def test_list_due_reviews_pagination(self):
        for word, day in (("a", "1"), ("b", "2"), ("c", "3")):
            card = db.create_card(1, word, None, None)
            db.update_review(card["id"], {"repetitions": 0, "ease_factor": 2.5,
                                          "interval_days": 1},
                             f"2026-01-{day}T00:00:00Z")
        page = db.list_due_reviews(limit=2, offset=1)
        self.assertEqual([c["word"] for c in page], ["b", "c"])

    def test_get_review_state_missing_card_none(self):
        self.assertIsNone(db.get_review_state(999))

    def test_get_mastered_words_threshold(self):
        # 掌握口径：repetitions >= 5 的词集合
        c1 = db.create_card(1, "chien", None, None)
        db.create_card(1, "chat", None, None)
        db.update_review(c1["id"], {"repetitions": 5, "ease_factor": 2.5,
                                    "interval_days": 10}, "2099-01-01T00:00:00Z")
        self.assertEqual(db.get_mastered_words(1), {"chien"})

    def test_list_cards_order_and_filters(self):
        # 排序 created_at DESC, id DESC；scene 过滤；user 隔离
        self.insert_card_raw("a", "2026-01-01T00:00:00Z")
        self.insert_card_raw("b", "2026-01-02T00:00:00Z")
        self.insert_card_raw("c", "2026-01-03T00:00:00Z", scene_id="cafe")
        self.insert_card_raw("d", "2026-01-04T00:00:00Z", user_id=2)
        self.assertEqual([c["word"] for c in db.list_cards()], ["c", "b", "a"])
        self.assertEqual([c["word"] for c in db.list_cards(scene_id="cafe")], ["c"])
        self.assertEqual([c["word"] for c in db.list_cards(user_id=2)], ["d"])


# ---------------------------------------------------------------- 用户

class TestUser(DbTestBase):
    """users：streak 口径、活动更新、cefr 定向更新、profile_initialized 迁移。"""

    def test_get_user_missing_none(self):
        self.assertIsNone(db.get_user(1))

    def test_update_activity_first_time_streak_1(self):
        # 从未活跃 → streak 从 1 起步，XP 累加
        self.insert_user(1, xp=0, streak=0, last_active=None)
        db.update_user_activity(1, xp_delta=10)
        user = db.get_user(1)
        self.assertEqual(user["streak_days"], 1)
        self.assertEqual(user["xp"], 10)
        self.assertEqual(user["last_active_date"], db.today_str())

    def test_update_activity_same_day_streak_unchanged(self):
        self.insert_user(1, xp=5, streak=3, last_active=db.today_str())
        db.update_user_activity(1, xp_delta=10)
        user = db.get_user(1)
        self.assertEqual(user["streak_days"], 3)  # 当日重复活跃不涨不跌
        self.assertEqual(user["xp"], 15)

    def test_update_activity_yesterday_streak_plus1(self):
        yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).strftime("%Y-%m-%d")
        self.insert_user(1, xp=0, streak=2, last_active=yesterday)
        db.update_user_activity(1, xp_delta=0)
        self.assertEqual(db.get_user(1)["streak_days"], 3)

    def test_update_activity_invalid_date_resets_streak(self):
        # 脏 last_active_date 按 None 处理 → streak 重置为 1（不抛异常）
        self.insert_user(1, xp=0, streak=9, last_active="not-a-date")
        db.update_user_activity(1, xp_delta=7)
        user = db.get_user(1)
        self.assertEqual(user["streak_days"], 1)
        self.assertEqual(user["xp"], 7)

    def test_update_activity_missing_user_noop(self):
        db.update_user_activity(42, xp_delta=10)  # 不存在 → 静默返回
        self.assertIsNone(db.get_user(42))

    def test_set_cefr_level_only_touches_cefr(self):
        self.insert_user(1, xp=42, streak=7, cefr="A1", target="B1")
        db.set_user_cefr_level(1, "B2")
        user = db.get_user(1)
        self.assertEqual(user["cefr_level"], "B2")
        self.assertEqual(user["target_level"], "B1")  # target/xp/streak 一律不动
        self.assertEqual(user["xp"], 42)
        self.assertEqual(user["streak_days"], 7)

    def test_ensure_profile_initialized_adds_column(self):
        # 迁移幂等：补列 + 对不存在用户静默（TASK-0040）
        db.ensure_profile_initialized(42)
        conn = db.get_conn()
        try:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        finally:
            conn.close()
        self.assertIn("profile_initialized", cols)

    def test_ensure_profile_initialized_zeroes_demo_values(self):
        # 未初始化行：假值清零（xp/streak/last_active），并打初始化标记
        self.insert_user(1, xp=99, streak=5, last_active="2020-01-01")
        db.ensure_profile_initialized(1)
        user = db.get_user(1)
        self.assertEqual((user["xp"], user["streak_days"], user["last_active_date"]),
                         (0, 0, None))

    def test_ensure_profile_initialized_idempotent(self):
        # 已初始化 → 早退，后续真实 XP 不被误清
        self.insert_user(1, xp=99, streak=5, last_active="2020-01-01")
        db.ensure_profile_initialized(1)
        self.raw_exec("UPDATE users SET xp = 7 WHERE id = 1")
        db.ensure_profile_initialized(1)
        self.assertEqual(db.get_user(1)["xp"], 7)


# ---------------------------------------------------------------- 定级/考级尝试

class TestAttempts(DbTestBase):
    """attempts：原始记录往返 + kind CHECK 约束。"""

    def test_add_attempt_roundtrip(self):
        out = db.add_attempt(1, "placement", 80, {"level": "B1", "weak": ["listening"]})
        self.assertEqual(out["kind"], "placement")
        self.assertEqual(out["score"], 80)
        self.assertEqual(json.loads(out["detail_json"]),
                         {"level": "B1", "weak": ["listening"]})  # detail_json 保 JSON 串
        self.assertRegex(out["created_at"], ISO_RE)

    def test_get_latest_attempt_newest(self):
        db.add_attempt(1, "placement", 60, {})
        latest = db.add_attempt(1, "placement", 85, {"second": True})
        self.assertEqual(db.get_latest_attempt(1, "placement")["id"], latest["id"])
        self.assertEqual(db.get_latest_attempt(1, "exam"), None)  # kind 不匹配 → None
        self.assertEqual(db.get_latest_attempt(2, "placement"), None)  # 用户不匹配 → None

    def test_count_attempts(self):
        db.add_attempt(1, "placement", 60, {})
        db.add_attempt(1, "exam", 70, {})
        self.assertEqual(db.count_attempts(1, "placement"), 1)
        self.assertEqual(db.count_attempts(1, "exam"), 1)
        self.assertEqual(db.count_attempts(2, "placement"), 0)

    def test_attempt_kind_check_constraint(self):
        # CHECK (kind IN ('placement','exam'))：非法 kind 拒绝入库（行为固化）
        with self.assertRaises(sqlite3.IntegrityError):
            db.add_attempt(1, "bogus", 50, {})


# ---------------------------------------------------------------- 读音规则掌握度

class TestPronProgress(DbTestBase):
    """pronunciation_progress：幂等 upsert、practice_count 服务端累加、self_assessed 只增不减。"""

    def test_get_progress_empty(self):
        progress = db.get_progress(1)
        self.assertEqual(progress["user_id"], 1)
        self.assertEqual((progress["seen_count"], progress["learned_count"],
                          progress["confident_count"], progress["learned_total"]),
                         (0, 0, 0, 0))
        self.assertEqual(progress["items"], [])

    def test_upsert_new_defaults(self):
        # 新记录：缺省 stage=seen、practice_count 从 1 起、self_assessed 缺省 0
        item = db.upsert_progress(1, "ph_alpha_01")
        self.assertEqual(item["rule_id"], "ph_alpha_01")
        self.assertEqual(item["stage"], "seen")
        self.assertEqual(item["practice_count"], 1)
        self.assertIs(item["self_assessed"], False)
        self.assertRegex(item["last_practiced_at"], ISO_RE)

    def test_upsert_new_with_stage_and_self(self):
        item = db.upsert_progress(1, "ph_ut", stage="learned", self_assessed=1)
        self.assertEqual(item["stage"], "learned")
        self.assertIs(item["self_assessed"], True)

    def test_upsert_increments_practice_count(self):
        # ★裁决④：practice_count 服务端 +1 累加，不接受客户端目标值
        db.upsert_progress(1, "ph_ut")
        db.upsert_progress(1, "ph_ut")
        item = db.upsert_progress(1, "ph_ut", stage="confident")
        self.assertEqual(item["practice_count"], 3)
        self.assertEqual(item["stage"], "confident")

    def test_upsert_self_assessed_only_increase(self):
        # 只增不减：已有 1 传 0 保留 1；None 缺省保留旧值；0 起步传 0 仍 0
        db.upsert_progress(1, "ph_ut", self_assessed=1)
        self.assertIs(db.upsert_progress(1, "ph_ut", self_assessed=0)["self_assessed"], True)
        self.assertIs(db.upsert_progress(1, "ph_ut", self_assessed=None)["self_assessed"], True)
        db.upsert_progress(1, "ph_ut2")
        self.assertIs(db.upsert_progress(1, "ph_ut2", self_assessed=None)["self_assessed"], False)

    def test_upsert_stage_check_constraint(self):
        # CHECK (stage IN ('seen','learned','confident'))：非法 stage 拒绝（行为固化）
        with self.assertRaises(sqlite3.IntegrityError):
            db.upsert_progress(1, "ph_ut", stage="mastered")

    def test_get_progress_stage_counts(self):
        db.upsert_progress(1, "r_b", stage="seen")
        db.upsert_progress(1, "r_a", stage="learned")
        db.upsert_progress(1, "r_d", stage="confident")
        db.upsert_progress(1, "r_c", stage="seen")
        progress = db.get_progress(1)
        self.assertEqual((progress["seen_count"], progress["learned_count"],
                          progress["confident_count"]), (2, 1, 1))
        self.assertEqual(progress["learned_total"], 2)  # learned + confident
        self.assertEqual([i["rule_id"] for i in progress["items"]],
                         ["r_a", "r_b", "r_c", "r_d"])  # rule_id ASC


# ---------------------------------------------------------------- 水平画像

class TestSkillProfile(DbTestBase):
    """skill_events 提交侧过滤 + rebuild EWMA 重放 + 快照幂等。"""

    def test_record_events_filters_invalid(self):
        events = [
            ("vocabulary", 50, "chat", "s1"),      # 合法
            ("grammar", 75.5, "exam", "s2"),       # 合法（float 分数）
            ("badskill", 50, "chat", None),        # skill 不在 7 维 → 跳过
            ("vocabulary", 50, "badsrc", None),    # source 不在 α 表 → 跳过
            ("vocabulary", "abc", "chat", None),   # 分数不可转 float → 跳过
            ("vocabulary", None, "chat", None),    # None 分数 → 跳过
            ("vocabulary", -1, "chat", None),      # 越界 → 跳过
            ("vocabulary", 101, "chat", None),     # 越界 → 跳过
        ]
        self.assertEqual(db.record_skill_events(1, events), 2)
        self.assertEqual(db.count_skill_events(1), 2)

    def test_record_events_all_invalid_returns_zero(self):
        self.assertEqual(db.record_skill_events(1, [("badskill", 1, "chat", None)]), 0)
        self.assertEqual(db.record_skill_events(1, []), 0)  # 空事件列表
        self.assertEqual(db.count_skill_events(1), 0)

    def test_rebuild_single_event_score_equals_delta(self):
        # 单事件：score=delta，prev=None，trend=flat
        db.record_skill_events(1, [("grammar", 50, "review", None)])
        profile = db.rebuild_skill_profile(1)
        self.assertEqual(len(profile), 1)
        row = profile[0]
        self.assertEqual(row["skill"], "grammar")
        self.assertAlmostEqual(row["score"], 50.0, places=6)
        self.assertIsNone(row["prev_score"])
        self.assertEqual(row["trend"], "flat")
        self.assertEqual(row["level_estimate"], "A2")  # 50 → [40,55) 档为 A2

    def test_rebuild_ewma_trends(self):
        # 三技能并行：down（chat α=0.15）/ up（exam α=0.8）/ flat（等值输入）
        db.record_skill_events(1, [
            ("vocabulary", 100, "exam", "e1"),
            ("vocabulary", 80, "chat", "e2"),    # 0.4*100? 否：(1-.15)*100+.15*80=97
            ("grammar", 50, "review", "g1"),
            ("grammar", 100, "exam", "g2"),      # (1-.6)*50+.6*100=80（exam α=0.6）
            ("reading", 50, "input", "r1"),
            ("reading", 50, "input", "r2"),      # 0.7*50+0.3*50=50
        ])
        profile = {row["skill"]: row for row in db.rebuild_skill_profile(1)}
        self.assertAlmostEqual(profile["vocabulary"]["score"], 97.0, places=6)
        self.assertEqual(profile["vocabulary"]["trend"], "down")
        self.assertAlmostEqual(profile["vocabulary"]["prev_score"], 100.0, places=6)
        self.assertAlmostEqual(profile["grammar"]["score"], 80.0, places=6)
        self.assertEqual(profile["grammar"]["trend"], "up")
        self.assertAlmostEqual(profile["reading"]["score"], 50.0, places=6)
        self.assertEqual(profile["reading"]["trend"], "flat")

    def test_rebuild_idempotent_twice_same(self):
        db.record_skill_events(1, [("grammar", 50, "review", None),
                                   ("grammar", 100, "exam", None)])
        first = db.rebuild_skill_profile(1)
        second = db.rebuild_skill_profile(1)  # 全量重放 → 结果稳定，不因重放累加
        self.assertEqual(first, second)

    def test_rebuild_no_events_returns_empty(self):
        self.assertEqual(db.rebuild_skill_profile(1), [])
        self.assertEqual(db.get_skill_profile(1), [])

    def test_score_to_level_boundaries(self):
        # 40/55/70/85 档位边界（仅画像展示用）
        cases = [(0, "A1"), (39.9, "A1"), (40, "A2"), (54.9, "A2"), (55, "B1"),
                 (69.9, "B1"), (70, "B2"), (84.9, "B2"), (85, "C1"), (100, "C1")]
        for score, expected in cases:
            self.assertEqual(db._score_to_level(score), expected, f"score={score}")


# ---------------------------------------------------------------- 成就

class TestAchievements(DbTestBase):
    """evaluate_achievements：读时判定、UNIQUE 幂等、XP 同事务累加。"""

    def test_evaluate_empty_all_locked(self):
        result = db.evaluate_achievements(1)
        self.assertEqual(len(result["items"]), len(db.ACHIEVEMENT_DEFS))
        self.assertEqual(result["unlocked_count"], 0)
        self.assertEqual(result["new_codes"], [])
        self.assertTrue(all(not item["unlocked"] for item in result["items"]))

    def test_first_chat_unlock_and_xp(self):
        self.insert_user(1, xp=0)
        db.add_dialogue_turn(1, "cafe", "user", "Salut", None)  # 真实对话 1 轮
        result = db.evaluate_achievements(1)
        self.assertEqual(result["new_codes"], ["first_chat"])
        self.assertEqual(result["unlocked_count"], 1)
        item = next(i for i in result["items"] if i["code"] == "first_chat")
        self.assertTrue(item["unlocked"])
        self.assertIsNotNone(item["earned_at"])
        self.assertEqual(db.get_user(1)["xp"], db.XP_PER_ACHIEVEMENT)  # +20

    def test_evaluate_idempotent_no_double_xp(self):
        # 重复判定不重复发 XP（UNIQUE + 早退）
        self.insert_user(1, xp=0)
        db.add_dialogue_turn(1, "cafe", "user", "Salut", None)
        db.evaluate_achievements(1)
        second = db.evaluate_achievements(1)
        self.assertEqual(second["new_codes"], [])
        self.assertEqual(second["unlocked_count"], 1)
        self.assertEqual(db.get_user(1)["xp"], db.XP_PER_ACHIEVEMENT)

    def test_first_card_unlock(self):
        db.create_card(1, "chien", None, None)  # 收词 → first_card 阈值 1
        result = db.evaluate_achievements(1)
        self.assertIn("first_card", result["new_codes"])


# ---------------------------------------------------------------- 使用反馈

class TestFeedback(DbTestBase):
    """feedback：预设方向单一数据源、清洗入库、按方向聚合。"""

    def test_feedback_categories_match_constant(self):
        self.assertEqual(
            {c["code"]: c["label"] for c in db.feedback_categories()},
            db.FEEDBACK_CATEGORIES,
        )

    def test_submit_feedback_strips_and_null_contact(self):
        out = db.submit_feedback("chat", "  很好用  ", "  ")
        self.assertIsInstance(out["id"], int)
        conn = db.get_conn()
        try:
            row = conn.execute("SELECT category, content, contact FROM feedback "
                               "WHERE id = ?", (out["id"],)).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["category"], "chat")
        self.assertEqual(row["content"], "很好用")  # 去首尾空白
        self.assertIsNone(row["contact"])          # 空白联系方式归一为 NULL

    def test_summary_counts_and_zero_categories(self):
        # by_category 全 6 方向列出（含 0），按 count 降序、code 升序
        db.submit_feedback("chat", "a")
        db.submit_feedback("chat", "b")
        db.submit_feedback("read", "c")
        summary = db.get_feedback_summary(1)
        self.assertEqual(summary["total"], 3)
        by_code = {x["category"]: x["count"] for x in summary["by_category"]}
        self.assertEqual(by_code, {"chat": 2, "read": 1, "pron": 0,
                                   "review": 0, "exam": 0, "other": 0})
        order = [x["category"] for x in summary["by_category"]]
        self.assertEqual(order, ["chat", "read", "exam", "other", "pron", "review"])

    def test_summary_recent_desc_and_empty(self):
        self.assertEqual(db.get_feedback_summary(1)["recent"], [])  # 空库
        db.submit_feedback("chat", "第一条")
        db.submit_feedback("read", "第二条")
        recent = db.get_feedback_summary(1)["recent"]
        self.assertEqual([r["content"] for r in recent], ["第二条", "第一条"])  # id 倒序
        self.assertEqual(recent[0]["label"], "分级阅读")


# ---------------------------------------------------------------- 阅读完成

class TestReadingLogs(DbTestBase):
    """reading_logs：INSERT OR IGNORE 幂等 + 最近一篇。"""

    def test_mark_text_read_idempotent_bool(self):
        self.assertIs(db.mark_text_read(1, "t1", cefr_level="A1", title="短文"), True)
        self.assertIs(db.mark_text_read(1, "t1"), False)  # 重复标记幂等，返回 False
        self.assertEqual(db.count_read_texts(1), 1)

    def test_count_read_texts_fresh_zero(self):
        self.assertEqual(db.count_read_texts(1), 0)

    def test_last_read_text(self):
        self.assertIsNone(db.last_read_text(1))
        db.mark_text_read(1, "t1", cefr_level="A1", title="第一篇")
        db.mark_text_read(1, "t2", cefr_level="A2", title="第二篇")
        last = db.last_read_text(1)
        self.assertEqual(last["text_id"], "t2")  # 按插入序取最近一篇
        self.assertEqual(last["title"], "第二篇")
        self.assertEqual(last["cefr_level"], "A2")
        self.assertRegex(last["created_at"], ISO_RE)


# ---------------------------------------------------------------- 收词入库

class TestCollectInputWords(DbTestBase):
    """collect_input_words：收词/过滤/跳过/回填/幂等。"""

    def _seed(self):
        self.insert_input_text("t1")
        self.insert_input_word("t1", "bonjour", "你好", line_seq=1, pos="interj",
                               cefr_level="A1", pronunciation="/bɔ̃ʒuʁ/")
        self.insert_input_word("t1", "merci", "谢谢", line_seq=2)

    def test_collect_nonexistent_text_none(self):
        self.assertIsNone(db.collect_input_words("nope"))

    def test_collect_all_and_backfill_card_id(self):
        self._seed()
        result = db.collect_input_words("t1")
        self.assertEqual(result["text_id"], "t1")
        self.assertEqual([c["word"] for c in result["collected"]], ["bonjour", "merci"])
        self.assertEqual(result["already_existed"], [])
        self.assertEqual(result["skipped"], [])
        # 回填 word_card_id + 卡字段取自 input_words
        conn = db.get_conn()
        try:
            backfilled = {r["word"]: r["word_card_id"] for r in conn.execute(
                "SELECT word, word_card_id FROM input_words WHERE text_id = 't1'").fetchall()}
        finally:
            conn.close()
        cards = {c["word"]: c["id"] for c in db.list_cards()}
        self.assertEqual(backfilled, cards)
        bonjour = next(c for c in db.list_cards() if c["word"] == "bonjour")
        self.assertEqual(bonjour["pronunciation"], "/bɔ̃ʒuʁ/")
        self.assertEqual(bonjour["pos"], "interj")
        self.assertIsNone(bonjour["source_scene_id"])  # 输入流来源不污染场景字段
        self.assertEqual(self.raw_count("review_logs"), 2)  # 每卡带初始复习记录

    def test_collect_filtered_subset(self):
        # 指定 words：只收存在于 input_words 的词；不在词表的名字静默忽略
        self._seed()
        result = db.collect_input_words("t1", words=["bonjour", "absent"])
        self.assertEqual([c["word"] for c in result["collected"]], ["bonjour"])
        self.assertEqual(result["skipped"], [])

    def test_collect_skips_invalid_word_meaning(self):
        # word/meaning 非非空字符串 → 进 skipped，不建卡
        self.insert_input_text("t1")
        self.insert_input_word("t1", "", "含义")     # 空 word
        self.insert_input_word("t1", "ok", "")       # 空 meaning
        result = db.collect_input_words("t1")
        self.assertEqual(result["collected"], [])
        self.assertEqual(sorted(result["skipped"], key=repr), sorted(["", "ok"], key=repr))
        self.assertEqual(db.list_cards(), [])

    def test_collect_idempotent_already_existed(self):
        # 重复收词：不重复建卡，标记 already_existed
        self._seed()
        first = db.collect_input_words("t1")
        second = db.collect_input_words("t1")
        self.assertEqual(second["already_existed"], ["bonjour", "merci"])
        self.assertEqual([c["id"] for c in second["collected"]],
                         [c["id"] for c in first["collected"]])
        self.assertEqual(len(db.list_cards()), 2)
        self.assertEqual(self.raw_count("review_logs"), 2)


# ---------------------------------------------------------------- 约束行为固化

class TestConstraints(DbTestBase):
    """UNIQUE 约束行为固化：冲突抛 IntegrityError（产品以预查或 OR IGNORE 规避）。"""

    def test_word_cards_unique_user_word(self):
        self.insert_card_raw("chien", db.now_iso())
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_card_raw("chien", db.now_iso())

    def test_input_lines_unique_text_seq(self):
        self.raw_exec(
            "INSERT INTO input_lines (text_id, seq, fr, cn) VALUES ('t1', 1, 'a', '甲')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.raw_exec(
                "INSERT INTO input_lines (text_id, seq, fr, cn) VALUES ('t1', 1, 'b', '乙')")

    def test_input_words_unique_text_word(self):
        self.insert_input_word("t1", "bonjour", "你好")
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_input_word("t1", "bonjour", "你好")

    def test_reading_logs_unique_user_text(self):
        db.mark_text_read(1, "t1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.raw_exec(
                "INSERT INTO reading_logs (user_id, text_id, created_at) "
                "VALUES (1, 't1', ?)", (db.now_iso(),))


# ---------------------------------------------------------------- NULL / 缺省字段

class TestNullHandling(DbTestBase):
    """None（JSON null）在库与出参间的双向保真。"""

    def test_card_null_optionals_roundtrip(self):
        card = db.create_card(1, "chien", None, None)
        self.assertIsNone(card["meaning"])
        self.assertIsNone(card["pos"])
        self.assertIsNone(card["example"])
        self.assertIsNone(card["pronunciation"])
        self.assertIsNone(card["cefr_level"])
        self.assertIsNone(card["source_scene_id"])
        # 落库后再读出仍为 None（不是空串/0）
        again = db.list_cards()[0]
        self.assertIsNone(again["meaning"])
        self.assertIsNone(again["pronunciation"])

    def test_scene_null_fields_roundtrip(self):
        self.insert_scene("cafe")  # description/emoji/color/cefr_level 全缺省
        scene = db.get_scene("cafe")
        self.assertIsNone(scene["description"])
        self.assertIsNone(scene["emoji"])
        self.assertIsNone(scene["color"])
        self.assertIsNone(scene["cefr_level"])


# ---------------------------------------------------------------- 输入流三表

class TestInputTexts(DbTestBase):
    """input_texts/lines/words：详情组装、CEFR 排序、分页、等级列表。"""

    def test_get_input_text_detail_missing_none(self):
        self.assertIsNone(db.get_input_text_detail("nope"))

    def test_detail_lines_sorted_and_words_order(self):
        # lines 按 seq 升序；words 按 (line_seq NULL 最后, line_seq, word) 排序
        self.insert_input_text("t1")
        self.raw_exec("INSERT INTO input_lines (text_id, seq, fr, cn) VALUES ('t1', 2, 'b', '乙')")
        self.raw_exec("INSERT INTO input_lines (text_id, seq, fr, cn) VALUES ('t1', 1, 'a', '甲')")
        self.insert_input_word("t1", "w_null", "无行号", line_seq=None)
        self.insert_input_word("t1", "w_b", "乙词", line_seq=1)
        self.insert_input_word("t1", "w_a", "甲词", line_seq=1)
        detail = db.get_input_text_detail("t1")
        self.assertEqual([l["seq"] for l in detail["lines"]], [1, 2])
        self.assertEqual([w["word"] for w in detail["words"]], ["w_a", "w_b", "w_null"])
        self.assertEqual(detail["body_fr"], "Bonjour.")
        self.assertEqual(detail["word_count"], 2)
        # 严格 13 字段 + lines/words 组装
        self.assertEqual(
            set(detail.keys()),
            {"id", "title", "format", "cefr_level", "topic", "body_fr", "body_cn",
             "audio_url", "audio_text", "word_count", "sort_order",
             "created_at", "updated_at", "lines", "words"},
        )

    def test_list_input_texts_sort_filter_pagination(self):
        self.insert_input_text("a2", cefr="A2", sort_order=0)
        self.insert_input_text("a1b", cefr="A1", sort_order=5)
        self.insert_input_text("a1a", cefr="A1", sort_order=1)
        self.insert_input_text("b1", cefr="B1", sort_order=0)
        result = db.list_input_texts()  # CEFR 序 → 层内 sort_order 序
        self.assertEqual([t["id"] for t in result["items"]], ["a1a", "a1b", "a2", "b1"])
        self.assertEqual(result["total"], 4)
        self.assertIsNone(result["level"])
        filtered = db.list_input_texts(level="A1")
        self.assertEqual([t["id"] for t in filtered["items"]], ["a1a", "a1b"])
        self.assertEqual(filtered["total"], 2)
        page = db.list_input_texts(limit=2, offset=1)  # 温和分页
        self.assertEqual([t["id"] for t in page["items"]], ["a1b", "a2"])
        self.assertEqual(len(db.get_all_input_texts()), 4)

    def test_list_input_levels(self):
        self.assertEqual(db.list_input_levels(), [])  # 空库无等级
        self.insert_input_text("a1", cefr="A1")
        self.insert_input_text("b1", cefr="B1")
        self.insert_input_text("c1", cefr="C1")  # INPUT_LEVELS 只放行 A1-B2
        self.assertEqual([x["level"] for x in db.list_input_levels()], ["A1", "B1"])
        self.assertEqual(db.list_input_levels()[0]["count"], 1)

    def test_get_input_text_row(self):
        self.insert_input_text("t1", title="短文")
        row = db.get_input_text_row("t1")
        self.assertEqual(row["title"], "短文")
        self.assertEqual(row["cefr_level"], "A1")
        self.assertIsNone(db.get_input_text_row("nope"))


# ---------------------------------------------------------------- 画像 / 留存聚合

class TestProfileRetention(DbTestBase):
    """get_profile stats 口径 + get_retention 今日目标/微进步。"""

    def test_get_profile_missing_user_none(self):
        self.assertIsNone(db.get_profile(1))

    def test_profile_fresh_stats_zeros(self):
        self.insert_user(1, xp=3, streak=1)
        profile = db.get_profile(1)
        self.assertNotIn("created_at", profile)  # UserProfile 弹掉 created_at
        self.assertEqual(profile["xp"], 3)
        self.assertEqual(set(profile["stats"].keys()), PROFILE_STATS_KEYS)
        self.assertEqual(profile["stats"]["accuracy"], 0.0)
        self.assertEqual(profile["stats"]["due_cards_count"], 0)
        self.assertIsNone(profile["stats"]["last_read"])

    def test_profile_after_review(self):
        # 建卡→到期 1；复习一次→accuracy 1.0 / review_count 1；reps>=5 → mastered 1
        self.insert_user(1)
        card = db.create_card(1, "chien", None, None)
        profile = db.get_profile(1)
        self.assertEqual(profile["stats"]["total_cards"], 1)
        self.assertEqual(profile["stats"]["due_cards_count"], 1)  # 初始 next_due=now
        self.assertEqual(profile["stats"]["new_words_week"], 1)   # 本周新建
        db.update_review(card["id"], {"repetitions": 1, "ease_factor": 2.5,
                                      "interval_days": 1}, "2099-01-01T00:00:00Z")
        stats = db.get_profile(1)["stats"]
        self.assertEqual(stats["accuracy"], 1.0)   # reps_sum/total_reviews = 1/1
        self.assertEqual(stats["review_count"], 1)
        self.assertEqual(stats["mastered_count"], 0)
        db.update_review(card["id"], {"repetitions": 5, "ease_factor": 2.5,
                                      "interval_days": 9}, "2099-01-01T00:00:00Z")
        self.assertEqual(db.get_profile(1)["stats"]["mastered_count"], 1)

    def test_retention_fresh_structure(self):
        # 空数据：目标全部未完成、streak 0、微进步归零、level_trend 兜底 flat
        retention = db.get_retention(1)
        self.assertEqual(set(retention.keys()),
                         {"continue_last", "daily_goals", "streak", "micro_progress"})
        self.assertIsNone(retention["continue_last"])
        for goal in retention["daily_goals"].values():
            self.assertFalse(goal["done"])
            self.assertEqual(goal["count"], 0)
        self.assertEqual(retention["streak"]["days"], 0)
        self.assertIsInstance(retention["streak"]["tone"], str)
        micro = retention["micro_progress"]
        self.assertEqual((micro["words_this_week"], micro["reads_this_week"],
                          micro["words_last_week"], micro["reads_last_week"]), (0, 0, 0, 0))
        self.assertEqual(micro["level_trend"], "flat")

    def test_retention_after_read_today(self):
        # 今日已读 → read 目标达成；continue_last 指向最近一篇
        db.mark_text_read(1, "t1", cefr_level="A1", title="短文")
        retention = db.get_retention(1)
        self.assertTrue(retention["daily_goals"]["read"]["done"])
        self.assertEqual(retention["daily_goals"]["read"]["count"], 1)
        self.assertEqual(retention["continue_last"]["text_id"], "t1")
        self.assertEqual(retention["micro_progress"]["reads_this_week"], 1)

    def test_retention_streak_tone_today(self):
        # last_active = 今天 → 正向文案 + 天数取 streak_days
        self.insert_user(1, streak=3, last_active=db.today_str())
        streak = db.get_retention(1)["streak"]
        self.assertEqual(streak["days"], 3)
        self.assertIn("今天", streak["tone"])


# ---------------------------------------------------------------- 并发（浅）

class TestConcurrencyRead(DbTestBase):
    """多线程只读并发：每操作独立开连接/用完即关，读锁共享不互斥。"""

    def test_parallel_read_only_threads(self):
        self.insert_scene("cafe")
        self.insert_card_raw("chien", db.now_iso())

        def read_once(_):
            return (len(db.list_scenes()), len(db.list_cards()), db.count_due_reviews())

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(read_once, range(8)))
        # 原始插卡不带 review_logs，故到期数为 0
        self.assertEqual(results, [(1, 1, 0)] * 8)


if __name__ == "__main__":
    unittest.main()
