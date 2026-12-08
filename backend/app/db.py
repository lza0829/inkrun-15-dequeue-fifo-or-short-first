from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS heads (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  media TEXT NOT NULL,
  state TEXT NOT NULL,
  pages_done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  head_id TEXT NOT NULL,
  pages INTEGER NOT NULL,
  status TEXT NOT NULL,
  queue_pos INTEGER NOT NULL DEFAULT 0,
  note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS locks (
  head_id TEXT PRIMARY KEY,
  job_id INTEGER,
  held INTEGER NOT NULL DEFAULT 0,
  since TEXT
);
CREATE TABLE IF NOT EXISTS paper_path (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  jammed INTEGER NOT NULL DEFAULT 0,
  sheet_in_path INTEGER NOT NULL DEFAULT 0,
  note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS policy (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  exclusive_mode TEXT NOT NULL,
  jam_fate TEXT NOT NULL,
  cancel_releases INTEGER NOT NULL,
  requeue_front INTEGER NOT NULL,
  pick_policy TEXT NOT NULL DEFAULT 'FIFO'
);
CREATE TABLE IF NOT EXISTS pick_sessions (
  token TEXT PRIMARY KEY,
  policy TEXT NOT NULL,
  job_id INTEGER,
  head_id TEXT,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT '飞行中'
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL DEFAULT (datetime('now')),
  kind TEXT NOT NULL,
  detail TEXT NOT NULL
);
"""

# 老库补列：挑活口档（FIFO / 短页优先）
MIGRATIONS = (
    (
        "policy",
        "pick_policy",
        "ALTER TABLE policy ADD COLUMN pick_policy TEXT NOT NULL DEFAULT 'FIFO'",
    ),
)


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    _migrate(con)
    return con


def _migrate(con: sqlite3.Connection) -> None:
    existing = {r[1] for r in con.execute("PRAGMA table_info(policy)")}
    for _table, column, ddl in MIGRATIONS:
        if column not in existing:
            con.execute(ddl)
    con.commit()


@contextmanager
def db():
    con = connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()


def rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(con, sql, args=()):
    r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def log(con, kind: str, detail: str) -> None:
    con.execute("INSERT INTO events(kind, detail) VALUES (?, ?)", (kind, detail))
