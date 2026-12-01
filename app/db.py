"""SQLite 数据层。

设计原则（对应产品定位）：
- 单文件本地库，无服务端依赖，备份 = 复制 data/ 文件夹；
- 不设任何上传接口，数据不出设备。
"""
from __future__ import annotations

import os
import sqlite3
from typing import Any, Iterable

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    teacher     TEXT DEFAULT '',
    weekday     INTEGER NOT NULL,          -- 1=周一 ... 7=周日
    start_period INTEGER NOT NULL DEFAULT 1,
    end_period   INTEGER NOT NULL DEFAULT 2,
    location    TEXT DEFAULT '',
    color       TEXT DEFAULT '#3b82f6',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id   INTEGER,
    title       TEXT NOT NULL,
    raw_text    TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT 'knowledge',
    image_path  TEXT DEFAULT '',
    session_date TEXT NOT NULL,            -- 归属课时日期 YYYY-MM-DD
    period      INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (course_id) REFERENCES courses(id)
);

CREATE TABLE IF NOT EXISTS todos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id     INTEGER,
    course_id   INTEGER,
    title       TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'homework',   -- homework/quiz/exam
    due_date    TEXT,                      -- YYYY-MM-DD，可为空
    due_raw     TEXT DEFAULT '',           -- 原文时间表达，保留可追溯
    done        INTEGER NOT NULL DEFAULT 0,
    remind_days INTEGER NOT NULL DEFAULT 2,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (note_id) REFERENCES notes(id),
    FOREIGN KEY (course_id) REFERENCES courses(id)
);

CREATE TABLE IF NOT EXISTS cards (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id     INTEGER,
    course_id   INTEGER,
    front       TEXT NOT NULL,
    back        TEXT NOT NULL DEFAULT '',
    box         INTEGER NOT NULL DEFAULT 1,   -- 记忆盒 1..5，艾宾浩斯式递进
    next_review TEXT,
    reviews     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (note_id) REFERENCES notes(id)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_notes_course ON notes(course_id);
CREATE INDEX IF NOT EXISTS idx_todos_due ON todos(due_date);
CREATE INDEX IF NOT EXISTS idx_cards_review ON cards(next_review);
"""


def ensure_dirs() -> None:
    os.makedirs(config.DATA_DIR, exist_ok=True)
    os.makedirs(config.UPLOAD_DIR, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    ensure_dirs()
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def query(sql: str, args: Iterable[Any] = ()) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(sql, tuple(args)).fetchall()
        return [dict(r) for r in rows]


def query_one(sql: str, args: Iterable[Any] = ()) -> dict | None:
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql: str, args: Iterable[Any] = ()) -> int:
    """执行写操作，返回 lastrowid。"""
    with get_conn() as conn:
        cur = conn.execute(sql, tuple(args))
        conn.commit()
        return cur.lastrowid


def get_setting(key: str, default: str = "") -> str:
    row = query_one("SELECT value FROM settings WHERE key = ?", (key,))
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def is_empty() -> bool:
    row = query_one("SELECT COUNT(*) AS c FROM courses")
    return (row or {"c": 0})["c"] == 0
