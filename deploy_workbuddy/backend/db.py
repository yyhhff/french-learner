"""数据层：sqlite3 连接、建表、CRUD、连接管理与出参转换。

约定（ARCHITECTURE.md 0/3）：
- 日期时间 ISO8601 `YYYY-MM-DDTHH:MM:SSZ`（UTC），纯日期 `YYYY-MM-DD`；
- 布尔在库里存 INTEGER 0/1，出参统一转 bool；
- 空值用 None（JSON null）。
每个操作开连接、用完关闭；row_factory=sqlite3.Row。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------- 路径 / 时间

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "yaya.db"

DEFAULT_USER_ID = 1

# TASK-0062 反馈预设方向：key=code（入库/前端传值），value=展示名（汇总/前端展示）
FEEDBACK_CATEGORIES = {
    "chat": "口语陪练",
    "read": "分级阅读",
    "pron": "读音规则",
    "review": "复习调度",
    "exam": "考级冲刺",
    "other": "其他想说的",
}


def now_iso() -> str:
    """当前 UTC 时间，ISO8601 秒精度 + Z。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def iso_days_from_now(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


# ---------------------------------------------------------------- 连接管理

def get_conn() -> sqlite3.Connection:
    """打开一个新连接（调用方负责关闭）。data/ 目录运行时创建。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ---------------------------------------------------------------- 建表

DDL = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    username        TEXT,
    cefr_level      TEXT,
    target_level    TEXT,
    xp              INTEGER DEFAULT 0,
    streak_days     INTEGER DEFAULT 0,
    last_active_date TEXT,
    created_at      TEXT
);

CREATE TABLE IF NOT EXISTS scenes (
    id          TEXT PRIMARY KEY,
    title       TEXT,
    description TEXT,
    emoji       TEXT,
    color       TEXT,
    cefr_level  TEXT,
    sort_order  INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dialogue_turns (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER,
    scene_id      TEXT,
    role          TEXT,
    fr            TEXT,
    cn            TEXT,
    recast_of     TEXT,
    explanation   TEXT,
    is_correction INTEGER DEFAULT 0,
    created_at    TEXT
);

CREATE TABLE IF NOT EXISTS word_cards (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER,
    word            TEXT,
    meaning         TEXT,
    pos             TEXT,
    example         TEXT,
    pronunciation   TEXT,
    cefr_level      TEXT,
    source_scene_id TEXT,
    created_at      TEXT,
    UNIQUE (user_id, word)
);

CREATE TABLE IF NOT EXISTS review_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id          INTEGER,
    user_id          INTEGER,
    repetitions      INTEGER DEFAULT 0,
    ease_factor      REAL DEFAULT 2.5,
    interval_days    INTEGER DEFAULT 0,
    next_due         TEXT,
    last_reviewed_at TEXT,
    total_reviews    INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_dialogue_scene ON dialogue_turns (scene_id, id);
CREATE INDEX IF NOT EXISTS idx_cards_user ON word_cards (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_review_card ON review_logs (card_id);

-- ===== v2 增量：输入流三表（旧 5 表结构一字不改）=====
CREATE TABLE IF NOT EXISTS input_texts (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    format      TEXT NOT NULL,
    cefr_level  TEXT NOT NULL,
    topic       TEXT NOT NULL,
    body_fr     TEXT NOT NULL,
    body_cn     TEXT NOT NULL,
    audio_url   TEXT,
    audio_text  TEXT,
    word_count  INTEGER NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS input_lines (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    text_id    TEXT NOT NULL,
    seq        INTEGER NOT NULL,
    speaker    TEXT,
    fr         TEXT NOT NULL,
    cn         TEXT NOT NULL,
    audio_url  TEXT,
    UNIQUE (text_id, seq)
);

CREATE TABLE IF NOT EXISTS input_words (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    text_id        TEXT NOT NULL,
    line_seq       INTEGER,
    word           TEXT NOT NULL,
    meaning        TEXT NOT NULL,
    pos            TEXT,
    cefr_level     TEXT,
    example        TEXT,
    pronunciation  TEXT,
    word_card_id   INTEGER,
    UNIQUE (text_id, word)
);

CREATE INDEX IF NOT EXISTS idx_input_texts_level ON input_texts (cefr_level, sort_order);
CREATE INDEX IF NOT EXISTS idx_input_lines_text ON input_lines (text_id, seq);
CREATE INDEX IF NOT EXISTS idx_input_words_text ON input_words (text_id);

-- ===== TASK-0052 增量：阅读完成落库（UNIQUE 保证一篇只记一次，重复标记幂等）=====
CREATE TABLE IF NOT EXISTS reading_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    text_id    TEXT NOT NULL,
    cefr_level TEXT,
    title      TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (user_id, text_id)
);
CREATE INDEX IF NOT EXISTS idx_reading_user ON reading_logs (user_id, created_at);

-- ===== 阶段0 增量：定级/考级尝试表（旧 8 表结构一字不改）=====
CREATE TABLE IF NOT EXISTS attempts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    kind         TEXT    NOT NULL CHECK (kind IN ('placement', 'exam')),
    score        INTEGER NOT NULL,
    detail_json  TEXT    NOT NULL,
    created_at   TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_attempts_user_kind ON attempts (user_id, kind, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_attempts_kind ON attempts (kind);

-- ===== 读音规则学习增量：规则级掌握度（旧表结构一字不改）=====
CREATE TABLE IF NOT EXISTS pronunciation_progress (
    user_id           INTEGER NOT NULL,
    rule_id           TEXT    NOT NULL,
    stage             TEXT    NOT NULL CHECK (stage IN ('seen', 'learned', 'confident')),
    practice_count    INTEGER NOT NULL DEFAULT 0,
    last_practiced_at TEXT,
    self_assessed     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, rule_id)
);

CREATE INDEX IF NOT EXISTS idx_pron_progress_user ON pronunciation_progress (user_id);
CREATE INDEX IF NOT EXISTS idx_pron_progress_user_stage ON pronunciation_progress (user_id, stage);

-- ===== TASK-0055 水平画像 v1：事件流水（增量） + 画像快照（懒计算可全量重建）=====
CREATE TABLE IF NOT EXISTS skill_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    skill      TEXT    NOT NULL,
    delta      REAL    NOT NULL,          -- event_score，0-100
    source     TEXT    NOT NULL,          -- placement/exam/chat/review/input
    source_id  TEXT,
    created_at TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_skill_events_user ON skill_events (user_id, skill, id);

CREATE TABLE IF NOT EXISTS skill_profile (
    user_id        INTEGER NOT NULL,
    skill          TEXT    NOT NULL,
    level_estimate TEXT,
    score          REAL    NOT NULL DEFAULT 0,
    prev_score     REAL,
    trend          TEXT    NOT NULL DEFAULT 'flat',
    updated_at     TEXT,
    PRIMARY KEY (user_id, skill)
);

-- ===== TASK-0058 成就 v1：判定源全为已落库真实事件，UNIQUE 保证幂等 =====
CREATE TABLE IF NOT EXISTS achievements (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    code       TEXT    NOT NULL,
    earned_at  TEXT    NOT NULL,
    UNIQUE (user_id, code)
);
CREATE INDEX IF NOT EXISTS idx_achievements_user ON achievements (user_id, earned_at);

-- ===== TASK-0062 使用反馈 v1：结构化方向 + 文字建议，汇总驱动版本决策 =====
CREATE TABLE IF NOT EXISTS feedback (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    category   TEXT    NOT NULL,          -- 预设方向 code（见 FEEDBACK_CATEGORIES），避免自由文本难聚合
    content    TEXT    NOT NULL,          -- 用户的文字建议
    contact    TEXT,                      -- 可选联系方式，不强制
    created_at TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_user ON feedback (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_feedback_category ON feedback (category);
"""


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(DDL)
        # TASK-0114 P4：VN 存档/轨迹（幂等；与云 schema 同源，客户端禁 UPDATE）
        conn.executescript(_VN_DDL)
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- P4 VN 存档/轨迹 DDL（幂等）
# TASK-0114；契约 docs/VN_P4_CONTRACT.md。云表对应列见两份 CLOUD_MIGRATION_MAP.md §6：
# 本地 user_id INTEGER ↔ 云 owner_id TEXT DEFAULT auth.uid()；其余列一一同源。
# vn_trace 承载幂等占位：UNIQUE(run_id, idempotency_key) + 首次 response_json 快照。
_VN_DDL = """
CREATE TABLE IF NOT EXISTS vn_runs (
    run_id                  TEXT PRIMARY KEY,
    user_id                 INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    seed                    INTEGER NOT NULL DEFAULT 0,
    status                  TEXT    NOT NULL DEFAULT 'running',
    step_no                 INTEGER NOT NULL DEFAULT 0,
    content_version         TEXT    NOT NULL,
    affinity_config_version TEXT    NOT NULL,
    state_json              TEXT    NOT NULL,
    created_at              TEXT    NOT NULL,
    updated_at              TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS vn_trace (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                  TEXT    NOT NULL REFERENCES vn_runs(run_id) ON DELETE CASCADE,
    user_id                 INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    step_no                 INTEGER NOT NULL,
    event_id                TEXT,
    choice_id               TEXT,
    dialogue_turn_ids       TEXT    NOT NULL DEFAULT '[]',
    idempotency_key         TEXT,
    content_version         TEXT    NOT NULL,
    affinity_config_version TEXT    NOT NULL,
    state_json              TEXT    NOT NULL,
    response_json           TEXT    NOT NULL DEFAULT '',
    status                  TEXT    NOT NULL DEFAULT 'ok',
    created_at              TEXT    NOT NULL,
    UNIQUE (run_id, idempotency_key),
    UNIQUE (run_id, step_no)
);
CREATE INDEX IF NOT EXISTS idx_vn_runs_user  ON vn_runs(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_vn_trace_user ON vn_trace(user_id, run_id, step_no);
"""

# ---------------------------------------------------------------- 账号系统 DDL（幂等）
# ARCHITECTURE_AUTH.md §4。SQLite 的 ADD COLUMN 不能加 NOT NULL/UNIQUE，故全部带默认值。

_AUTH_DDL = """
CREATE TABLE IF NOT EXISTS families (
    family_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    invite_code TEXT NOT NULL UNIQUE,
    created_by  INTEGER NOT NULL REFERENCES users(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash   TEXT PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    last_seen_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_exp  ON sessions(expires_at);
CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type       TEXT NOT NULL CHECK(type IN ('email_verify','password_reset')),
    expires_at TEXT NOT NULL,
    used_at    TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_authtokens_user ON auth_tokens(user_id, type);
"""

# (列名, 列定义) —— ADD COLUMN 前一律查 PRAGMA table_info，避免重复加列
_AUTH_USER_COLUMNS = (
    ("email", "TEXT"),
    ("password_hash", "TEXT"),
    ("email_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("family_id", "INTEGER REFERENCES families(family_id) ON DELETE SET NULL"),
    ("role", "TEXT NOT NULL DEFAULT 'user'"),
    ("must_change_password", "INTEGER NOT NULL DEFAULT 0"),
    ("provider", "TEXT NOT NULL DEFAULT 'local'"),
    ("openid", "TEXT"),
    ("unionid", "TEXT"),
    # 与 ensure_profile_initialized 共用；这里先建列，reset_user_progress 才不会因旧库缺列报错
    ("profile_initialized", "INTEGER NOT NULL DEFAULT 0"),
)

_AUTH_USER_INDEXES = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_provider_openid ON users(provider, openid) WHERE openid IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_family ON users(family_id);
"""


def init_auth_schema() -> None:
    """账号系统一次性幂等初始化；app.py 启动与 migrate_auth.py 都调它。"""
    conn = get_conn()
    try:
        conn.executescript(_AUTH_DDL)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        for name, definition in _AUTH_USER_COLUMNS:
            if name not in cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")
        conn.executescript(_AUTH_USER_INDEXES)
        conn.commit()
    finally:
        conn.close()


def is_empty() -> bool:
    conn = get_conn()
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        return row["n"] == 0
    finally:
        conn.close()


# ---------------------------------------------------------------- 出参转换

def row_to_scene(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "emoji": row["emoji"],
        "color": row["color"],
        "cefr_level": row["cefr_level"],
        "sort_order": row["sort_order"],
    }


def row_to_dialogue_turn(row: sqlite3.Row, preset: bool = False) -> dict:
    """preset=True 时为起始对话：按契约 id/recast_of/explanation/created_at 均为 null。"""
    return {
        "id": None if preset else row["id"],
        "role": row["role"],
        "fr": row["fr"],
        "cn": row["cn"],
        "recast_of": None if preset else row["recast_of"],
        "explanation": None if preset else row["explanation"],
        "is_correction": False if preset else bool(row["is_correction"]),
        "created_at": None if preset else row["created_at"],
    }


def row_to_word_card(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "word": row["word"],
        "meaning": row["meaning"],
        "pos": row["pos"],
        "example": row["example"],
        "pronunciation": row["pronunciation"],
        "cefr_level": row["cefr_level"],
        "source_scene_id": row["source_scene_id"],
        "created_at": row["created_at"],
    }


def row_to_user(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "cefr_level": row["cefr_level"],
        "target_level": row["target_level"],
        "xp": row["xp"],
        "streak_days": row["streak_days"],
        "last_active_date": row["last_active_date"],
        "created_at": row["created_at"],
    }


def row_to_attempt(row: sqlite3.Row) -> dict:
    """attempts 出参：detail_json 保持 JSON 字符串，由调用方 json.loads。"""
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "kind": row["kind"],
        "score": row["score"],
        "detail_json": row["detail_json"],
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------- 场景

def list_scenes() -> list:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM scenes ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        return [row_to_scene(r) for r in rows]
    finally:
        conn.close()


def get_scene(scene_id: str):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        return row_to_scene(row) if row else None
    finally:
        conn.close()


def get_start_dialogue(scene_id: str) -> list:
    """起始对话在 seed 时以 created_at IS NULL 标识，按插入顺序返回。"""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM dialogue_turns "
            "WHERE scene_id = ? AND created_at IS NULL ORDER BY id ASC",
            (scene_id,),
        ).fetchall()
        return [row_to_dialogue_turn(r, preset=True) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------- 对话轮

def add_dialogue_turn(
    user_id: int,
    scene_id: str,
    role: str,
    fr: str,
    cn: str | None,
    recast_of: str | None = None,
    explanation: str | None = None,
    is_correction: bool = False,
) -> dict:
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO dialogue_turns "
            "(user_id, scene_id, role, fr, cn, recast_of, explanation, is_correction, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                scene_id,
                role,
                fr,
                cn,
                recast_of,
                explanation,
                1 if is_correction else 0,
                now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM dialogue_turns WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return row_to_dialogue_turn(row)
    finally:
        conn.close()


# ---------------------------------------------------------------- 用户

def ensure_profile_initialized(user_id: int = DEFAULT_USER_ID) -> None:
    """TASK-0040 假值清零迁移（幂等）：users 补 profile_initialized 列；逐个清零未初始化用户。

    账号系统后新注册用户也需要翻转引导标志，故遍历全体未初始化行（签名保留兼容旧调用）。
    """
    conn = get_conn()
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "profile_initialized" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN profile_initialized INTEGER DEFAULT 0")
            conn.commit()
        rows = conn.execute(
            "SELECT id FROM users WHERE profile_initialized IS NULL OR profile_initialized = 0"
        ).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE users SET xp = 0, streak_days = 0, last_active_date = NULL, "
                "profile_initialized = 1 WHERE id = ?",
                (row["id"],),
            )
        conn.commit()
    finally:
        conn.close()


def list_dialogue_history(
    user_id: int = DEFAULT_USER_ID,
    scene_id: str | None = None,
    limit: int = 50,
) -> list:
    """TASK-0040：读回真实对话（created_at IS NOT NULL 排除种子预置行），按 id 正序返回。"""
    conn = get_conn()
    try:
        sql = "SELECT * FROM dialogue_turns WHERE user_id = ? AND created_at IS NOT NULL"
        params: list = [user_id]
        if scene_id:
            sql += " AND scene_id = ?"
            params.append(scene_id)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return [row_to_dialogue_turn(r) for r in reversed(rows)]
    finally:
        conn.close()


def clear_dialogue_history(
    user_id: int = DEFAULT_USER_ID,
    scene_id: str | None = None,
) -> int:
    """重置对话：删除真实对话轮（created_at IS NOT NULL），种子预置行保留。返回删除条数。"""
    conn = get_conn()
    try:
        sql = "DELETE FROM dialogue_turns WHERE user_id = ? AND created_at IS NOT NULL"
        params: list = [user_id]
        if scene_id:
            sql += " AND scene_id = ?"
            params.append(scene_id)
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def get_user(user_id: int = DEFAULT_USER_ID):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return row_to_user(row) if row else None
    finally:
        conn.close()


def update_user_activity(user_id: int, xp_delta: int = 0) -> None:
    """每轮 +10 XP（由 app 层按轮数传入），并按 last_active_date 更新连续天数。"""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT xp, streak_days, last_active_date FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return
        today = datetime.now(timezone.utc).date()
        last_raw = row["last_active_date"]
        try:
            last = datetime.strptime(last_raw, "%Y-%m-%d").date() if last_raw else None
        except ValueError:
            last = None
        if last == today:
            streak = row["streak_days"]
        elif last == today - timedelta(days=1):
            streak = row["streak_days"] + 1
        else:
            streak = 1
        conn.execute(
            "UPDATE users SET xp = ?, streak_days = ?, last_active_date = ? WHERE id = ?",
            (row["xp"] + xp_delta, streak, today.strftime("%Y-%m-%d"), user_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_profile(user_id: int = DEFAULT_USER_ID):
    """UserProfile = 用户字段 + stats 统计对象。"""
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return None
        profile = row_to_user(row)
        profile.pop("created_at", None)

        now = now_iso()
        week_ago = iso_days_from_now(-7)

        due = conn.execute(
            "SELECT COUNT(*) AS n FROM review_logs WHERE user_id = ? AND next_due <= ?",
            (user_id, now),
        ).fetchone()["n"]
        new_week = conn.execute(
            "SELECT COUNT(*) AS n FROM word_cards WHERE user_id = ? AND created_at >= ?",
            (user_id, week_ago),
        ).fetchone()["n"]
        mastered = conn.execute(
            "SELECT COUNT(*) AS n FROM review_logs WHERE user_id = ? AND repetitions >= 5",
            (user_id,),
        ).fetchone()["n"]
        total_cards = conn.execute(
            "SELECT COUNT(*) AS n FROM word_cards WHERE user_id = ?",
            (user_id,),
        ).fetchone()["n"]
        dialogue_count = conn.execute(
            "SELECT COUNT(*) AS n FROM dialogue_turns "
            "WHERE user_id = ? AND created_at IS NOT NULL",
            (user_id,),
        ).fetchone()["n"]
        agg = conn.execute(
            "SELECT COALESCE(SUM(repetitions),0) AS reps, "
            "COALESCE(SUM(total_reviews),0) AS total "
            "FROM review_logs WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        total = agg["total"]
        accuracy = round(agg["reps"] / total, 2) if total else 0.0

        profile["stats"] = {
            "due_cards_count": due,
            "new_words_week": new_week,
            "mastered_count": mastered,
            "accuracy": accuracy,
            "total_cards": total_cards,
            "dialogue_count": dialogue_count,
            "review_count": total,
            "read_count": count_read_texts(user_id),
            "last_read": last_read_text(user_id),
        }
        return profile
    finally:
        conn.close()


# ---------------------------------------------------------------- 生词卡

def card_exists(user_id: int, word: str) -> bool:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT 1 FROM word_cards WHERE user_id = ? AND word = ?", (user_id, word)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def create_card(
    user_id: int,
    word: str,
    meaning: str | None,
    pos: str | None,
    example: str | None = None,
    pronunciation: str | None = None,
    cefr_level: str | None = None,
    source_scene_id: str | None = None,
):
    """建卡（查重）+ 同步插入初始 review_logs。已存在则返回已有卡片 dict。"""
    conn = get_conn()
    try:
        existing = conn.execute(
            "SELECT * FROM word_cards WHERE user_id = ? AND word = ?", (user_id, word)
        ).fetchone()
        if existing:
            return row_to_word_card(existing)

        created = now_iso()
        cur = conn.execute(
            "INSERT INTO word_cards "
            "(user_id, word, meaning, pos, example, pronunciation, cefr_level, source_scene_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                word,
                meaning,
                pos,
                example,
                pronunciation,
                cefr_level,
                source_scene_id,
                created,
            ),
        )
        card_id = cur.lastrowid
        # 初始复习记录：repetitions=0, ease_factor=2.5, interval_days=0, next_due=当前时间
        conn.execute(
            "INSERT INTO review_logs "
            "(card_id, user_id, repetitions, ease_factor, interval_days, next_due, "
            "last_reviewed_at, total_reviews) "
            "VALUES (?, ?, 0, 2.5, 0, ?, NULL, 0)",
            (card_id, user_id, created),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM word_cards WHERE id = ?", (card_id,)).fetchone()
        return row_to_word_card(row)
    finally:
        conn.close()


def list_cards(scene_id: str | None = None, user_id: int = DEFAULT_USER_ID) -> list:
    conn = get_conn()
    try:
        if scene_id:
            rows = conn.execute(
                "SELECT * FROM word_cards WHERE user_id = ? AND source_scene_id = ? "
                "ORDER BY created_at DESC, id DESC",
                (user_id, scene_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM word_cards WHERE user_id = ? ORDER BY created_at DESC, id DESC",
                (user_id,),
            ).fetchall()
        return [row_to_word_card(r) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------- 复习

def count_due_reviews(user_id: int = DEFAULT_USER_ID, now: str | None = None) -> int:
    """到期卡片数（next_due <= now），与 get_profile().stats.due_cards_count 同口径。"""
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM review_logs WHERE user_id = ? AND next_due <= ?",
            (user_id, now or now_iso()),
        ).fetchone()["n"]
    finally:
        conn.close()


def list_due_reviews(
    user_id: int = DEFAULT_USER_ID,
    now: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list:
    """到期卡片队列：WordCard 字段 + review_state，按最早到期优先。

    TASK-0057 / UX_PROGRESS_PLAN §5.2 冻结契约：JOIN 只认本用户的卡，
    next_due<=now，ORDER BY next_due,r.id，LIMIT/OFFSET 温和分页。
    """
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT c.*, r.repetitions AS _reps, r.ease_factor AS _ease, "
            "r.interval_days AS _interval, r.next_due AS _next_due, "
            "r.total_reviews AS _total "
            "FROM review_logs r JOIN word_cards c ON r.card_id = c.id "
            "WHERE c.user_id = ? AND c.user_id = r.user_id AND r.next_due <= ? "
            "ORDER BY r.next_due, r.id LIMIT ? OFFSET ?",
            (user_id, now or now_iso(), limit, offset),
        ).fetchall()
        items = []
        for row in rows:
            card = row_to_word_card(row)
            card["review_state"] = {
                "repetitions": row["_reps"],
                "ease_factor": row["_ease"],
                "interval_days": row["_interval"],
                "next_due": row["_next_due"],
                "total_reviews": row["_total"],
            }
            items.append(card)
        return items
    finally:
        conn.close()


def get_review_state(card_id: int, user_id: int = DEFAULT_USER_ID):
    """取该卡当前的 review_logs 状态；卡片不存在或不属于该用户返回 None。"""
    conn = get_conn()
    try:
        card = conn.execute(
            "SELECT 1 FROM word_cards WHERE id = ? AND user_id = ?", (card_id, user_id)
        ).fetchone()
        if card is None:
            return None
        row = conn.execute(
            "SELECT * FROM review_logs WHERE card_id = ? AND user_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (card_id, user_id),
        ).fetchone()
        if row is None:
            # 理论上建卡时必插；兜底防御，返回初始状态
            return {
                "repetitions": 0,
                "ease_factor": 2.5,
                "interval_days": 0,
                "next_due": now_iso(),
                "total_reviews": 0,
            }
        return {
            "repetitions": row["repetitions"],
            "ease_factor": row["ease_factor"],
            "interval_days": row["interval_days"],
            "next_due": row["next_due"],
            "total_reviews": row["total_reviews"],
        }
    finally:
        conn.close()


def update_review(
    card_id: int,
    new_state: dict,
    next_due: str,
    user_id: int = DEFAULT_USER_ID,
) -> int:
    """只更新本用户的复习记录；卡片不属于该用户时影响 0 行（返回 rowcount）。"""
    conn = get_conn()
    try:
        cur = conn.execute(
            "UPDATE review_logs SET repetitions = ?, ease_factor = ?, interval_days = ?, "
            "next_due = ?, last_reviewed_at = ?, total_reviews = total_reviews + 1 "
            "WHERE card_id = ? AND user_id = ? "
            "AND EXISTS (SELECT 1 FROM word_cards WHERE id = ? AND user_id = ?)",
            (
                new_state["repetitions"],
                new_state["ease_factor"],
                new_state["interval_days"],
                next_due,
                now_iso(),
                card_id,
                user_id,
                card_id,
                user_id,
            ),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


# ================================================================ v2 输入流数据访问
# 三张新表 + 复用 word_cards / create_card；所有出参严格对齐 §5.2 Schema。

CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]
INPUT_LEVELS = ("A1", "A2", "B1", "B2")  # v2.2：放行 A1 零基础语料可见性


def _cefr_index(level) -> int:
    return CEFR_ORDER.index(level) if level in CEFR_ORDER else 0


def _row_to_input_text_summary(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "format": row["format"],
        "cefr_level": row["cefr_level"],
        "topic": row["topic"],
        "word_count": row["word_count"],
        "audio_url": row["audio_url"],
        "sort_order": row["sort_order"],
    }


def _row_to_input_text(row: sqlite3.Row) -> dict:
    """input_texts 全部 13 字段。"""
    return {
        "id": row["id"],
        "title": row["title"],
        "format": row["format"],
        "cefr_level": row["cefr_level"],
        "topic": row["topic"],
        "body_fr": row["body_fr"],
        "body_cn": row["body_cn"],
        "audio_url": row["audio_url"],
        "audio_text": row["audio_text"],
        "word_count": row["word_count"],
        "sort_order": row["sort_order"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_input_line(row: sqlite3.Row) -> dict:
    return {
        "seq": row["seq"],
        "speaker": row["speaker"],
        "fr": row["fr"],
        "cn": row["cn"],
        "audio_url": row["audio_url"],
    }


def _row_to_input_word(row: sqlite3.Row) -> dict:
    return {
        "word": row["word"],
        "meaning": row["meaning"],
        "pos": row["pos"],
        "cefr_level": row["cefr_level"],
        "example": row["example"],
        "pronunciation": row["pronunciation"],
        "line_seq": row["line_seq"],
        "word_card_id": row["word_card_id"],
    }


_WORD_ORDER_SQL = "ORDER BY (line_seq IS NULL) ASC, line_seq ASC, word ASC"


def list_input_levels() -> list:
    """LevelInfo[]，只返回有语料的 A1/A2/B1/B2，按 CEFR 顺序。"""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT cefr_level, COUNT(*) AS n FROM input_texts GROUP BY cefr_level"
        ).fetchall()
        counts = {r["cefr_level"]: r["n"] for r in rows}
        return [
            {"level": level, "count": counts[level]}
            for level in CEFR_ORDER
            if level in INPUT_LEVELS and counts.get(level, 0) > 0
        ]
    finally:
        conn.close()


def list_input_texts(level: str | None = None, limit: int = 20, offset: int = 0) -> dict:
    """TextListResult：CEFR 顺序 + sort_order 升序，再分页。"""
    conn = get_conn()
    try:
        if level:
            rows = conn.execute(
                "SELECT * FROM input_texts WHERE cefr_level = ?", (level,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM input_texts").fetchall()
        rows = sorted(
            rows,
            key=lambda r: (_cefr_index(r["cefr_level"]), r["sort_order"], r["id"]),
        )
        return {
            "items": [
                _row_to_input_text_summary(r) for r in rows[offset : offset + limit]
            ],
            "total": len(rows),
            "level": level,
        }
    finally:
        conn.close()


def get_input_text_detail(text_id: str) -> dict | None:
    """InputTextDetail（含 lines / words）；不存在返回 None。"""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM input_texts WHERE id = ?", (text_id,)
        ).fetchone()
        if row is None:
            return None
        detail = _row_to_input_text(row)
        detail["lines"] = [
            _row_to_input_line(r)
            for r in conn.execute(
                "SELECT * FROM input_lines WHERE text_id = ? ORDER BY seq ASC",
                (text_id,),
            ).fetchall()
        ]
        detail["words"] = [
            _row_to_input_word(r)
            for r in conn.execute(
                f"SELECT * FROM input_words WHERE text_id = ? {_WORD_ORDER_SQL}",
                (text_id,),
            ).fetchall()
        ]
        return detail
    finally:
        conn.close()


def get_input_text_row(text_id: str) -> dict | None:
    """轻量取 input_texts 单行的全部字段，不存在返回 None（供推荐打分用）。"""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM input_texts WHERE id = ?", (text_id,)
        ).fetchone()
        return _row_to_input_text(row) if row else None
    finally:
        conn.close()


def get_all_input_texts() -> list:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM input_texts").fetchall()
        return [_row_to_input_text(r) for r in rows]
    finally:
        conn.close()


def get_input_words(text_id: str) -> list:
    conn = get_conn()
    try:
        return [
            _row_to_input_word(r)
            for r in conn.execute(
                f"SELECT * FROM input_words WHERE text_id = ? {_WORD_ORDER_SQL}",
                (text_id,),
            ).fetchall()
        ]
    finally:
        conn.close()


def get_mastered_words(user_id: int = DEFAULT_USER_ID) -> set:
    """掌握度口径：review_logs.repetitions >= 5 的 word 集合（§4.3 / §6）。"""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT c.word FROM word_cards c "
            "JOIN review_logs r ON r.card_id = c.id "
            "WHERE c.user_id = ? AND r.repetitions >= 5",
            (user_id,),
        ).fetchall()
        return {r["word"] for r in rows}
    finally:
        conn.close()


# ---------------------------------------------------------------- 阅读完成（TASK-0052）

def mark_text_read(
    user_id: int,
    text_id: str,
    cefr_level: str | None = None,
    title: str | None = None,
) -> bool:
    """标记一篇短文已读。幂等：UNIQUE(user_id,text_id) + INSERT OR IGNORE，首次记入返回 True。"""
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO reading_logs (user_id, text_id, cefr_level, title, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, text_id, cefr_level, title, now_iso()),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def count_read_texts(user_id: int = DEFAULT_USER_ID) -> int:
    """已读篇数（按去重后的 text_id 计）。"""
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM reading_logs WHERE user_id = ?", (user_id,)
        ).fetchone()["n"]
    finally:
        conn.close()


def last_read_text(user_id: int = DEFAULT_USER_ID) -> dict | None:
    """最近一篇已读（成长卡"最近一篇"展示用）。"""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT text_id, cefr_level, title, created_at FROM reading_logs "
            "WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        return dict(row)
    finally:
        conn.close()


def get_retention(user_id: int = DEFAULT_USER_ID) -> dict:
    """TASK-0060 留存激励 v1（UX_PROGRESS_PLAN §D）：纯读现有表聚合，零新表/字段。

    四块：接着上次（last_read）/ 今日小目标（今日真实行为计数）/ streak 正向文案 /
    微进步（本周 vs 上周 + 等级趋势）。所有"今日/本周"按 UTC 日口径，与 now_iso 一致。
    文案禁负面词（断签/落后/未完成）；失败由 API 层静默降级。
    """
    conn = get_conn()
    try:
        today_start = today_str() + "T00:00:00Z"
        week_start = iso_days_from_now(-7)
        last_week_start = iso_days_from_now(-14)

        # 今日小目标：读 1 篇 / 复习 3 词 / 对话 1 轮（真实行为计数）
        read_today = conn.execute(
            "SELECT COUNT(*) AS n FROM reading_logs WHERE user_id = ? AND created_at >= ?",
            (user_id, today_start),
        ).fetchone()["n"]
        review_today = conn.execute(
            "SELECT COUNT(*) AS n FROM review_logs WHERE user_id = ? AND last_reviewed_at >= ?",
            (user_id, today_start),
        ).fetchone()["n"]
        chat_today = conn.execute(
            "SELECT COUNT(*) AS n FROM dialogue_turns "
            "WHERE user_id = ? AND created_at IS NOT NULL AND created_at >= ?",
            (user_id, today_start),
        ).fetchone()["n"]
        daily_goals = {
            "read":   {"done": read_today >= 1, "count": read_today,   "target": 1, "label": "读 1 篇"},
            "review": {"done": review_today >= 3, "count": review_today, "target": 3, "label": "复习 3 个词"},
            "chat":   {"done": chat_today >= 1,   "count": chat_today,   "target": 1, "label": "聊 1 轮"},
        }

        # 微进步：本周 vs 上周（新词/阅读），等级趋势复用 skill_profile 快照（纯读）
        def wins(table: str) -> tuple:
            this = conn.execute(
                f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = ? AND created_at >= ?",
                (user_id, week_start),
            ).fetchone()["n"]
            last = conn.execute(
                f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = ? "
                "AND created_at >= ? AND created_at < ?",
                (user_id, last_week_start, week_start),
            ).fetchone()["n"]
            return this, last

        words_this, words_last = wins("word_cards")
        reads_this, reads_last = wins("reading_logs")
        trend_rows = conn.execute(
            "SELECT trend FROM skill_profile WHERE user_id = ?", (user_id,)
        ).fetchall()
        level_trend = "up" if any(r["trend"] == "up" for r in trend_rows) else "flat"
        micro_progress = {
            "words_this_week": words_this, "words_last_week": words_last,
            "reads_this_week": reads_this, "reads_last_week": reads_last,
            "level_trend": level_trend,
        }

        # streak 正向文案：连续天数只作记录，断签温和召回、零负面词
        urow = conn.execute(
            "SELECT streak_days, last_active_date FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        days = (urow["streak_days"] if urow else 0) or 0
        last_active = (urow["last_active_date"] if urow else None) or ""
        today = today_str()
        yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).strftime("%Y-%m-%d")
        if last_active == today:
            tone = "今天也在，真开心 🌿"
        elif last_active == yesterday:
            tone = "又见面啦，接着走就好 🌱"
        elif days > 0:
            tone = "又见面啦，重新开始就好 🌱"
        else:
            tone = "从今天开始，慢慢来就好 🌱"
        streak = {"days": days, "tone": tone}

        return {
            "continue_last": last_read_text(user_id),
            "daily_goals": daily_goals,
            "streak": streak,
            "micro_progress": micro_progress,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- 使用反馈（TASK-0062）

def submit_feedback(
    category: str, content: str, contact: str | None = None,
    user_id: int = DEFAULT_USER_ID,
) -> dict:
    """写入一条使用反馈；category 必须是预设方向 code，content 去空白后非空。"""
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO feedback (user_id, category, content, contact, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, category, content.strip(), (contact or "").strip() or None, now_iso()),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    finally:
        conn.close()


def get_feedback_summary(user_id: int = DEFAULT_USER_ID, recent_limit: int = 20) -> dict:
    """反馈汇总（决策依据）：按方向聚合计数 + 最近若干条原文。

    只统计当前 user 的反馈（原型阶段 user_id 固定 1）；by_category 对预设方向
    全部列出（含 0，便于看哪些方向从没被提），再按 count 降序、code 升序排列。
    """
    conn = get_conn()
    try:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM feedback WHERE user_id = ?", (user_id,)
        ).fetchone()["n"]
        counts = {
            r["category"]: r["n"]
            for r in conn.execute(
                "SELECT category, COUNT(*) AS n FROM feedback WHERE user_id = ? GROUP BY category",
                (user_id,),
            ).fetchall()
        }
        by_category = sorted(
            (
                {
                    "category": code,
                    "label": label,
                    "count": counts.get(code, 0),
                }
                for code, label in FEEDBACK_CATEGORIES.items()
            ),
            key=lambda x: (-x["count"], x["category"]),
        )
        recent = [
            {
                "id": r["id"],
                "category": r["category"],
                "label": FEEDBACK_CATEGORIES.get(r["category"], r["category"]),
                "content": r["content"],
                "created_at": r["created_at"],
            }
            for r in conn.execute(
                "SELECT id, category, content, created_at FROM feedback "
                "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, recent_limit),
            ).fetchall()
        ]
        return {"total": total, "by_category": by_category, "recent": recent}
    finally:
        conn.close()


def feedback_categories() -> list:
    """反馈预设方向（code + 展示名），供前端浮层渲染，前后端单一数据源。"""
    return [{"code": code, "label": label} for code, label in FEEDBACK_CATEGORIES.items()]


def collect_input_words(
    text_id: str, words: list | None = None, user_id: int = DEFAULT_USER_ID
) -> dict | None:
    """收词入库：复用 create_card（含查重 + 初始 review_logs），回填 word_card_id。

    words 为 None / 空列表 → 收该文本全部生词；否则只收存在于 input_words 的词。
    文本不存在返回 None（由 API 层转 404）。幂等：重复调用不重复建卡。
    """
    # 第一段：单连接读取目标生词，随即关闭，避免与 create_card 的独立连接争抢写锁。
    conn = get_conn()
    try:
        if (
            conn.execute(
                "SELECT 1 FROM input_texts WHERE id = ?", (text_id,)
            ).fetchone()
            is None
        ):
            return None
        rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM input_words WHERE text_id = ? {_WORD_ORDER_SQL}",
                (text_id,),
            ).fetchall()
        ]
    finally:
        conn.close()

    if words:
        wanted = set(words)
        rows = [r for r in rows if r["word"] in wanted]

    collected: list = []
    already_existed: list = []
    skipped: list = []
    backfill: list = []
    for r in rows:
        word, meaning = r.get("word"), r.get("meaning")
        if not (
            isinstance(word, str)
            and word.strip()
            and isinstance(meaning, str)
            and meaning.strip()
        ):
            skipped.append(word if isinstance(word, str) else str(word))
            continue
        existed = card_exists(user_id, word)
        card = create_card(
            user_id=user_id,
            word=word,
            meaning=meaning,
            pos=r.get("pos"),
            example=r.get("example"),
            pronunciation=r.get("pronunciation"),
            cefr_level=r.get("cefr_level"),
            source_scene_id=None,  # 输入流来源语义存 input_words.word_card_id，不污染场景字段
        )
        collected.append(card)
        if existed:
            already_existed.append(word)
        backfill.append((card["id"], r["id"]))

    if backfill:
        conn = get_conn()
        try:
            conn.executemany(
                "UPDATE input_words SET word_card_id = ? WHERE id = ?", backfill
            )
            conn.commit()
        finally:
            conn.close()

    return {
        "text_id": text_id,
        "collected": collected,
        "already_existed": already_existed,
        "skipped": skipped,
    }


# ================================================================ 阶段0 增量：定级尝试
# attempts 仅存原始记录，本阶段只写 kind='placement'；kind='exam' 为波二预留。

def add_attempt(user_id: int, kind: str, score: int, detail: dict) -> dict:
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO attempts (user_id, kind, score, detail_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, kind, score, json.dumps(detail, ensure_ascii=False), now_iso()),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM attempts WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return row_to_attempt(row)
    finally:
        conn.close()


# ================================================================ TASK-0055 水平画像 v1
# §5.4：提交侧只写事件流水（skill_events），画像懒计算（读 /api/profile/skills 时全量重放
# EWMA 并 upsert 快照 skill_profile），算法调整后 rebuild 即自愈，防数据污染。
# 7 维采集：vocabulary/grammar/listening/reading/speaking/fluency/memory；
# 前端五维展示：词汇/语法写作/听力/阅读/口语（vocabulary+memory、speaking+fluency 前端加权融合）。

SKILL_DIMS = (
    "vocabulary", "grammar", "listening", "reading",
    "speaking", "fluency", "memory",
)

# EWMA 平滑系数 α：来源可信度越高 α 越大（exam 高、chat 弱）
SKILL_ALPHA = {
    "placement": 0.80,
    "exam": 0.60,
    "input": 0.30,
    "review": 0.25,
    "chat": 0.15,
}


def _score_to_level(score: float) -> str:
    """score(0-100) → 档位估计；仅画像展示用，不改 cefr_level 本体（不动定级/考级契约）。"""
    if score < 40:
        return "A1"
    if score < 55:
        return "A2"
    if score < 70:
        return "B1"
    if score < 85:
        return "B2"
    return "C1"


def record_skill_events(
    user_id: int,
    events: list,   # [(skill, event_score, source, source_id|None), ...]
) -> int:
    """提交侧批量写事件流水；非法 skill/source 静默跳过（画像永不阻塞主流程）。"""
    rows = []
    for skill, event_score, source, source_id in events:
        if skill not in SKILL_DIMS or source not in SKILL_ALPHA:
            continue
        try:
            s = float(event_score)
        except (TypeError, ValueError):
            continue
        if not 0 <= s <= 100:
            continue
        rows.append((user_id, skill, s, source, source_id, now_iso()))
    if not rows:
        return 0
    conn = get_conn()
    try:
        conn.executemany(
            "INSERT INTO skill_events (user_id, skill, delta, source, source_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def rebuild_skill_profile(user_id: int = DEFAULT_USER_ID) -> list:
    """全量重放 skill_events → EWMA 增量 → upsert skill_profile 快照。

    trend v1 简化：最终 score 与"最后一次事件前"的 score 比较，±2 阈值判 up/down/flat。
    """
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT skill, delta, source FROM skill_events "
            "WHERE user_id = ? ORDER BY skill, id",
            (user_id,),
        ).fetchall()
        per_skill: dict = {}
        for r in rows:
            per_skill.setdefault(r["skill"], []).append((r["delta"], r["source"]))
        if not per_skill:
            return []
        for skill, evs in per_skill.items():
            score = None
            prev = None
            for delta, source in evs:
                alpha = SKILL_ALPHA[source]
                prev = score
                score = delta if score is None else (1 - alpha) * score + alpha * delta
            trend = "flat"
            if prev is not None:
                if score - prev >= 2:
                    trend = "up"
                elif prev - score >= 2:
                    trend = "down"
            conn.execute(
                "INSERT INTO skill_profile (user_id, skill, level_estimate, score, prev_score, trend, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(user_id, skill) DO UPDATE SET "
                "level_estimate=excluded.level_estimate, score=excluded.score, "
                "prev_score=excluded.prev_score, trend=excluded.trend, updated_at=excluded.updated_at",
                (user_id, skill, _score_to_level(score), round(score, 1), prev, trend, now_iso()),
            )
        conn.commit()
        out = conn.execute(
            "SELECT skill, level_estimate, score, prev_score, trend, updated_at "
            "FROM skill_profile WHERE user_id = ? ORDER BY skill",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in out]
    finally:
        conn.close()


def calculate_skill_profile(events: list) -> list:
    """纯计算版 rebuild_skill_profile：云 shim 传入事件，零 SQLite 读写。

    与 rebuild_skill_profile 同口径：按 skill 分组按序 EWMA，prev 取最后一次
    事件前的分数，±2 判趋势，score 保留 1 位。items 形状与旧接口完全一致。
    """
    per_skill: dict = {}
    for e in events or []:
        if not isinstance(e, dict):
            continue
        skill, source = e.get("skill"), e.get("source")
        if skill not in SKILL_DIMS or source not in SKILL_ALPHA:
            continue
        try:
            delta = float(e.get("delta"))
        except (TypeError, ValueError):
            continue
        per_skill.setdefault(skill, []).append((delta, source))

    items = []
    for skill, evs in per_skill.items():
        score = None
        prev = None
        for delta, source in evs:
            alpha = SKILL_ALPHA[source]
            prev = score
            score = delta if score is None else (1 - alpha) * score + alpha * delta
        trend = "flat"
        if prev is not None:
            if score - prev >= 2:
                trend = "up"
            elif prev - score >= 2:
                trend = "down"
        items.append({
            "skill": skill,
            "level_estimate": _score_to_level(score),
            "score": round(score, 1),
            "prev_score": prev,
            "trend": trend,
            "updated_at": now_iso(),
        })
    return sorted(items, key=lambda i: i["skill"])


def get_skill_profile(user_id: int = DEFAULT_USER_ID) -> list:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT skill, level_estimate, score, prev_score, trend, updated_at "
            "FROM skill_profile WHERE user_id = ? ORDER BY skill",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def count_skill_events(user_id: int = DEFAULT_USER_ID) -> int:
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM skill_events WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def get_latest_attempt(user_id: int, kind: str) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM attempts WHERE user_id = ? AND kind = ? ORDER BY id DESC LIMIT 1",
            (user_id, kind),
        ).fetchone()
        return row_to_attempt(row) if row else None
    finally:
        conn.close()


def count_attempts(user_id: int, kind: str) -> int:
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM attempts WHERE user_id = ? AND kind = ?",
            (user_id, kind),
        ).fetchone()["n"]
    finally:
        conn.close()


# ================================================================ TASK-0058 成就 v1
# 判定源全为已落库真实事件；阈值/文案放服务端常量，不下放前端（§5.3 防伪造）。
# XP 分值【待冻结，以 PM 为准】，暂取温和值 20；改一处即可全局生效。
XP_PER_ACHIEVEMENT = 20

ACHIEVEMENT_DEFS = [
    {"code": "first_chat",  "name_zh": "初次开口",   "desc_zh": "完成第一段对话",        "metric": "dialogue_count", "threshold": 1},
    {"code": "chat_10",     "name_zh": "聊得投缘",   "desc_zh": "累计 10 轮对话",         "metric": "dialogue_count", "threshold": 10},
    {"code": "first_card",  "name_zh": "收下第一个词", "desc_zh": "收藏第一张生词卡",      "metric": "total_cards",    "threshold": 1},
    {"code": "cards_20",    "name_zh": "小词库",     "desc_zh": "累计收藏 20 张生词卡",    "metric": "total_cards",    "threshold": 20},
    {"code": "mastered_5",  "name_zh": "牢牢记住",   "desc_zh": "掌握 5 个词",             "metric": "mastered_count", "threshold": 5},
    {"code": "review_10",   "name_zh": "温故知新",   "desc_zh": "累计复习 10 次",          "metric": "review_count",   "threshold": 10},
    {"code": "reader_3",    "name_zh": "读了几篇",   "desc_zh": "读完 3 篇短文",           "metric": "read_count",     "threshold": 3},
    {"code": "streak_3",    "name_zh": "连续三天",   "desc_zh": "连续 3 天来走走",         "metric": "streak_days",    "threshold": 3},
]


def calculate_achievements(stats: dict, earned: list | dict) -> dict:
    """纯计算版成就判定：云 shim 传统计与已解锁列表，零 SQLite 读写。

    earned 可为 [{code,earned_at},...] 或 {code: earned_at}；形状与旧接口一致。
    新解锁不在这里落库/加 XP，由 shim 调 RPC 完成。
    """
    if isinstance(earned, dict):
        owned = dict(earned)
    else:
        owned = {}
        for row in earned or []:
            if isinstance(row, dict) and isinstance(row.get("code"), str):
                owned[row["code"]] = row.get("earned_at")
    new_codes = []
    for d in ACHIEVEMENT_DEFS:
        code = d["code"]
        if code in owned:
            continue
        try:
            value = float((stats or {}).get(d["metric"], 0) or 0)
        except (TypeError, ValueError):
            value = 0
        if value >= d["threshold"]:
            owned[code] = now_iso()
            new_codes.append(code)
    items = [
        {
            "code": d["code"],
            "name_zh": d["name_zh"],
            "desc_zh": d["desc_zh"],
            "earned_at": owned.get(d["code"]),
            "unlocked": d["code"] in owned,
        }
        for d in ACHIEVEMENT_DEFS
    ]
    return {
        "items": items,
        "unlocked_count": sum(1 for i in items if i["unlocked"]),
        "new_codes": new_codes,
    }


def evaluate_achievements(user_id: int = DEFAULT_USER_ID) -> dict:
    """读时全量判定成就（沿用 skill_profile 懒计算模式）。

    - 满足阈值且未解锁 → INSERT OR IGNORE（UNIQUE 幂等），记入 new_codes
    - 本次新解锁的成就在**同一事务**内累加 XP（纯 xp 更新，不碰 streak）
    - 返回 {items, unlocked_count, new_codes}；items 含全部成就的灰态/解锁态
    """
    conn = get_conn()
    try:
        # 判定源全部来自已落库真实数据，口径与 get_profile().stats 一致
        stats = {
            "dialogue_count": conn.execute(
                "SELECT COUNT(*) AS n FROM dialogue_turns "
                "WHERE user_id = ? AND created_at IS NOT NULL", (user_id,)
            ).fetchone()["n"],
            "total_cards": conn.execute(
                "SELECT COUNT(*) AS n FROM word_cards WHERE user_id = ?", (user_id,)
            ).fetchone()["n"],
            "mastered_count": conn.execute(
                "SELECT COUNT(*) AS n FROM review_logs "
                "WHERE user_id = ? AND repetitions >= 5", (user_id,)
            ).fetchone()["n"],
            "review_count": conn.execute(
                "SELECT COALESCE(SUM(total_reviews),0) AS n FROM review_logs "
                "WHERE user_id = ?", (user_id,)
            ).fetchone()["n"],
            "read_count": count_read_texts(user_id),
        }
        urow = conn.execute(
            "SELECT streak_days FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        stats["streak_days"] = (urow["streak_days"] if urow else 0) or 0

        earned = {
            r["code"]: r["earned_at"]
            for r in conn.execute(
                "SELECT code, earned_at FROM achievements WHERE user_id = ?", (user_id,)
            ).fetchall()
        }
        new_codes = []
        for d in ACHIEVEMENT_DEFS:
            if d["code"] in earned:
                continue
            if stats.get(d["metric"], 0) >= d["threshold"]:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO achievements (user_id, code, earned_at) "
                    "VALUES (?, ?, ?)", (user_id, d["code"], now_iso()),
                )
                if cur.rowcount > 0:
                    new_codes.append(d["code"])
                    earned[d["code"]] = conn.execute(
                        "SELECT earned_at FROM achievements WHERE user_id=? AND code=?",
                        (user_id, d["code"]),
                    ).fetchone()["earned_at"]
        if new_codes:
            conn.execute(
                "UPDATE users SET xp = xp + ? WHERE id = ?",
                (XP_PER_ACHIEVEMENT * len(new_codes), user_id),
            )
        conn.commit()

        items = [
            {
                "code": d["code"],
                "name_zh": d["name_zh"],
                "desc_zh": d["desc_zh"],
                "earned_at": earned.get(d["code"]),
                "unlocked": d["code"] in earned,
            }
            for d in ACHIEVEMENT_DEFS
        ]
        return {
            "items": items,
            "unlocked_count": sum(1 for i in items if i["unlocked"]),
            "new_codes": new_codes,
        }
    finally:
        conn.close()


def set_user_cefr_level(user_id: int, level: str) -> None:
    """只更新 cefr_level；target_level / xp / streak_days 一律不动。"""
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE users SET cefr_level = ? WHERE id = ?", (level, user_id)
        )
        conn.commit()
    finally:
        conn.close()


# ================================================================ 读音规则学习增量：规则级掌握度
# 契约 PRONUNCIATION_CONTRACT.md v1.0 §2.1 / §3.3 / §3.4；所有 SQL 显式带 user_id。

def _row_to_progress_item(row: sqlite3.Row) -> dict:
    """ProgressItem 出参：self_assessed 由库内 0/1 转 bool。"""
    return {
        "rule_id": row["rule_id"],
        "stage": row["stage"],
        "practice_count": row["practice_count"],
        "last_practiced_at": row["last_practiced_at"],
        "self_assessed": bool(row["self_assessed"]),
    }


def get_progress(user_id: int = DEFAULT_USER_ID) -> dict:
    """读取当前用户全部进度：统计 + 明细（total_rules 由 app 层按规则缓存补）。"""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM pronunciation_progress WHERE user_id = ? ORDER BY rule_id ASC",
            (user_id,),
        ).fetchall()
        counts = {"seen": 0, "learned": 0, "confident": 0}
        for row in rows:
            counts[row["stage"]] = counts.get(row["stage"], 0) + 1
        return {
            "user_id": user_id,
            "seen_count": counts["seen"],
            "learned_count": counts["learned"],
            "confident_count": counts["confident"],
            "learned_total": counts["learned"] + counts["confident"],
            "items": [_row_to_progress_item(row) for row in rows],
        }
    finally:
        conn.close()


def upsert_progress(
    user_id: int,
    rule_id: str,
    stage: str | None = None,
    self_assessed: int | None = None,
) -> dict:
    """幂等 upsert 某规则的掌握状态，返回更新后的 ProgressItem。

    ★裁决④：practice_count 服务端 +1 累加（新记录从 1 起），不接受客户端目标值；
    self_assessed 只增不减（已有 1 传 0 保留 1，None 表示缺省保留旧值）；
    last_practiced_at 每次由服务端 now_iso() 写入。
    """
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM pronunciation_progress WHERE user_id = ? AND rule_id = ?",
            (user_id, rule_id),
        ).fetchone()
        ts = now_iso()
        if row is None:
            final_stage = "seen" if stage is None else stage
            final_self = 1 if self_assessed else 0
            conn.execute(
                "INSERT INTO pronunciation_progress "
                "(user_id, rule_id, stage, practice_count, last_practiced_at, self_assessed) "
                "VALUES (?, ?, ?, 1, ?, ?)",
                (user_id, rule_id, final_stage, ts, final_self),
            )
        else:
            final_stage = row["stage"] if stage is None else stage
            if self_assessed is None:
                final_self = row["self_assessed"]
            else:
                final_self = 1 if (row["self_assessed"] or self_assessed) else 0
            conn.execute(
                "UPDATE pronunciation_progress SET stage = ?, "
                "practice_count = practice_count + 1, last_practiced_at = ?, self_assessed = ? "
                "WHERE user_id = ? AND rule_id = ?",
                (final_stage, ts, final_self, user_id, rule_id),
            )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM pronunciation_progress WHERE user_id = ? AND rule_id = ?",
            (user_id, rule_id),
        ).fetchone()
        return _row_to_progress_item(row)
    finally:
        conn.close()


# ---------------------------------------------------------------- 账号系统：用户 / 家庭 CRUD
# 只新增，不改上面任何业务函数的 user_id 逻辑（数据隔离由第三个角色完成）。

def row_to_auth_user(row: sqlite3.Row) -> dict:
    """账号出参：带认证字段，但绝不含 password_hash。"""
    data = row_to_user(row)
    data.update({
        "email": row["email"],
        "email_verified": bool(row["email_verified"]),
        "family_id": row["family_id"],
        "role": row["role"],
        "must_change_password": bool(row["must_change_password"]),
        "provider": row["provider"],
    })
    return data


def list_users() -> list:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
        return [row_to_auth_user(r) for r in rows]
    finally:
        conn.close()


def get_user_auth(user_id: int = DEFAULT_USER_ID) -> dict | None:
    """按 uid 取账号视图（/api/auth/me、families/switch 用）。"""
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return row_to_auth_user(row) if row else None
    finally:
        conn.close()


def get_user_by_email(email: str) -> dict | None:
    """内部用：返回整行（含 password_hash）；禁止把结果直接序列化给前端。"""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_user(
    email: str,
    password_hash: str,
    username: str | None = None,
    cefr: str | None = None,
    target: str | None = None,
) -> int:
    """新用户从 id=2 起；email 已 lower。重复邮箱抛 sqlite3.IntegrityError。"""
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO users "
            "(username, cefr_level, target_level, xp, streak_days, created_at, "
            " email, password_hash, email_verified, role, must_change_password, "
            " provider, profile_initialized) "
            "VALUES (?, ?, ?, 0, 0, ?, ?, ?, 0, 'user', 0, 'local', 1)",
            (
                (username or email.split("@")[0]).strip(),
                cefr or "A2",
                target or "B2",
                now_iso(),
                email.strip().lower(),
                password_hash,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def rename_user(uid: int, name: str) -> None:
    conn = get_conn()
    try:
        conn.execute("UPDATE users SET username = ? WHERE id = ?", (name, uid))
        conn.commit()
    finally:
        conn.close()


def set_user_password(uid: int, password_hash: str) -> None:
    """改密/重置统一入口：写新哈希并清 must_change_password。

    migrate_auth.py 用直 SQL 写入初始哈希并保留 must_change_password=1（不走这里）。
    """
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
            (password_hash, uid),
        )
        conn.commit()
    finally:
        conn.close()


def set_email_verified(uid: int) -> None:
    conn = get_conn()
    try:
        conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (uid,))
        conn.commit()
    finally:
        conn.close()


def list_family_members(family_id: int | None) -> list:
    if family_id is None:
        return []
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM users WHERE family_id = ? ORDER BY id ASC", (family_id,)
        ).fetchall()
        return [row_to_auth_user(r) for r in rows]
    finally:
        conn.close()


def create_family(uid: int, name: str, invite_code: str) -> int:
    conn = get_conn()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO families (name, invite_code, created_by, created_at) "
                "VALUES (?, ?, ?, ?)",
                (name, invite_code, uid, now_iso()),
            )
            family_id = int(cur.lastrowid)
            conn.execute("UPDATE users SET family_id = ? WHERE id = ?", (family_id, uid))
        return family_id
    finally:
        conn.close()


def join_family(uid: int, invite_code: str) -> bool:
    """邀请码有效则加入并返回 True；无效返回 False。"""
    conn = get_conn()
    try:
        with conn:
            row = conn.execute(
                "SELECT family_id FROM families WHERE invite_code = ?", (invite_code,)
            ).fetchone()
            if row is None:
                return False
            conn.execute(
                "UPDATE users SET family_id = ? WHERE id = ?", (row["family_id"], uid)
            )
        return True
    finally:
        conn.close()


def leave_family(uid: int) -> bool:
    conn = get_conn()
    try:
        with conn:
            cur = conn.execute(
                "UPDATE users SET family_id = NULL WHERE id = ? AND family_id IS NOT NULL",
                (uid,),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def get_family(uid: int) -> dict | None:
    """当前用户所在家庭组；未加入返回 None。"""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT f.* FROM families f JOIN users u ON u.family_id = f.family_id "
            "WHERE u.id = ?",
            (uid,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# 全库无 FOREIGN KEY 声明，PRAGMA 形同虚设；以下级联全部手写，单事务。
_DETAIL_TABLES = (
    "dialogue_turns", "word_cards", "review_logs", "reading_logs",
    "attempts", "pronunciation_progress", "skill_events", "skill_profile",
    "achievements", "feedback", "xp_events", "grammar_error_log",
    "listening_logs", "pron_score_logs", "speaking_reports",
    # TASK-0114：先轨迹后存档（无 FK 环境下也保持顺序）
    "vn_trace", "vn_runs",
)


def _clear_user_details(conn: sqlite3.Connection, uid: int, existing: set[str]) -> None:
    """清明细表；模块自建表可能尚未建，跳过缺失表。"""
    for table in _DETAIL_TABLES:
        if table in existing:
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (uid,))


def delete_user_cascade(uid: int) -> bool:
    """删除用户及其全部数据；拒绝 uid==1（ValueError）。

    顺序：input_words.word_card_id 置 NULL → 15 明细表 → 家庭组 created_by 交接给
    主账号 → sessions/auth_tokens → users。任一步失败整事务回滚。
    """
    if uid == DEFAULT_USER_ID:
        raise ValueError("主账号（id=1）不可删除")
    conn = get_conn()
    try:
        with conn:
            existing = {
                r["name"]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            if "word_cards" in existing and "input_words" in existing:
                conn.execute(
                    "UPDATE input_words SET word_card_id = NULL "
                    "WHERE word_card_id IN (SELECT id FROM word_cards WHERE user_id = ?)",
                    (uid,),
                )
            _clear_user_details(conn, uid, existing)
            if "families" in existing:
                conn.execute(
                    "UPDATE families SET created_by = ? WHERE created_by = ?",
                    (DEFAULT_USER_ID, uid),
                )
            if "sessions" in existing:
                conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
            if "auth_tokens" in existing:
                conn.execute("DELETE FROM auth_tokens WHERE user_id = ?", (uid,))
            cur = conn.execute("DELETE FROM users WHERE id = ?", (uid,))
        return cur.rowcount > 0
    finally:
        conn.close()


def reset_user_progress(uid: int) -> bool:
    """清 15 张明细表 + xp/streak/last_active/profile_initialized 归零；保留档案字段。"""
    conn = get_conn()
    try:
        with conn:
            existing = {
                r["name"]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            _clear_user_details(conn, uid, existing)
            cur = conn.execute(
                "UPDATE users SET xp = 0, streak_days = 0, last_active_date = NULL, "
                "profile_initialized = 0 WHERE id = ?",
                (uid,),
            )
        return cur.rowcount > 0
    finally:
        conn.close()
