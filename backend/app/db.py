from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


# :memory: 下每个连接各自独立为空，必须复用同一条连接；文件库不受影响
_conn: sqlite3.Connection | None = None


def connect() -> sqlite3.Connection:
    global _conn
    if str(DB_PATH) == ":memory:":
        if _conn is None:
            _conn = _new_connection()
        return _conn
    return _new_connection()


def _new_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(DB_PATH) != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    # 内存库的共享连接不能关，关了数据就没了
    if str(DB_PATH) != ":memory:":
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        '''
        CREATE TABLE IF NOT EXISTS boards (
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          active TEXT NOT NULL DEFAULT '否'
        );
        CREATE TABLE IF NOT EXISTS probes (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          name TEXT NOT NULL,
          celsius REAL NOT NULL,
          alive TEXT NOT NULL DEFAULT '是',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tier_state (
          board_id INTEGER PRIMARY KEY,
          tier TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS budget (
          board_id INTEGER PRIMARY KEY,
          points_left INTEGER NOT NULL,
          points_cap INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cool_state (
          board_id INTEGER PRIMARY KEY,
          remain_sec INTEGER NOT NULL,
          forced TEXT NOT NULL DEFAULT '否',
          fan TEXT NOT NULL DEFAULT '怠速'
        );
        CREATE TABLE IF NOT EXISTS rules (
          id INTEGER PRIMARY KEY CHECK (id = 1),
          up_celsius REAL NOT NULL,
          down_celsius REAL NOT NULL,
          cool_seconds INTEGER NOT NULL,
          write_cost INTEGER NOT NULL,
          frozen TEXT NOT NULL DEFAULT '否',
          cross_policy TEXT NOT NULL DEFAULT '隔离'
            CHECK (cross_policy IN ('隔离', '连坐'))
        );
        CREATE TABLE IF NOT EXISTS write_log (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          result TEXT NOT NULL,
          tier_seen TEXT NOT NULL,
          budget_after INTEGER,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS load_log (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          action TEXT NOT NULL,
          delta_c REAL NOT NULL,
          result TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS inflight (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          state TEXT NOT NULL,
          tier_at_start TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS verify_proj (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          projection TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS store_kv (
          board_id INTEGER NOT NULL,
          key TEXT NOT NULL,
          value TEXT NOT NULL,
          PRIMARY KEY(board_id, key)
        );
        CREATE TABLE IF NOT EXISTS cross_event_book (
          id INTEGER PRIMARY KEY,
          seq INTEGER NOT NULL,
          scope TEXT NOT NULL CHECK (scope IN ('副芯过阈', '主芯过阈')),
          policy TEXT NOT NULL CHECK (policy IN ('隔离', '连坐')),
          trigger_board INTEGER NOT NULL,
          primary_before TEXT NOT NULL,
          primary_after TEXT NOT NULL,
          secondary_after TEXT NOT NULL,
          evidence TEXT NOT NULL,
          secondary_max_c REAL NOT NULL,
          xin_payload_len INTEGER,
          at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_cross_scope ON cross_event_book(scope);
        '''
    )


def migrate(conn: sqlite3.Connection) -> None:
    """老库补列/补表；幂等。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(rules)").fetchall()}
    if "cross_policy" not in cols:
        conn.execute(
            "ALTER TABLE rules ADD COLUMN cross_policy TEXT NOT NULL "
            "DEFAULT '隔离' CHECK (cross_policy IN ('隔离', '连坐'))"
        )
