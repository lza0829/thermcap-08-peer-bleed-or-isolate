"""老库迁移：旧表结构（无 cross_policy、无跨芯册）须平滑升级且不丢数据。"""
from __future__ import annotations

import sqlite3

from app.db import init_schema, migrate
from app.services.thermal import cross_book, get_cross_policy
from app.seed import seed_if_empty


_OLD_SCHEMA = """
CREATE TABLE boards (id INTEGER PRIMARY KEY, name TEXT NOT NULL, active TEXT NOT NULL DEFAULT '否');
CREATE TABLE probes (id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL, name TEXT NOT NULL,
  celsius REAL NOT NULL, alive TEXT NOT NULL DEFAULT '是', at TEXT NOT NULL);
CREATE TABLE tier_state (board_id INTEGER PRIMARY KEY, tier TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE budget (board_id INTEGER PRIMARY KEY, points_left INTEGER NOT NULL, points_cap INTEGER NOT NULL);
CREATE TABLE cool_state (board_id INTEGER PRIMARY KEY, remain_sec INTEGER NOT NULL,
  forced TEXT NOT NULL DEFAULT '否', fan TEXT NOT NULL DEFAULT '怠速');
CREATE TABLE rules (id INTEGER PRIMARY KEY CHECK (id = 1), up_celsius REAL NOT NULL,
  down_celsius REAL NOT NULL, cool_seconds INTEGER NOT NULL, write_cost INTEGER NOT NULL,
  frozen TEXT NOT NULL DEFAULT '否');
CREATE TABLE write_log (id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL, payload TEXT NOT NULL,
  result TEXT NOT NULL, tier_seen TEXT NOT NULL, budget_after INTEGER, at TEXT NOT NULL);
CREATE TABLE load_log (id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL, action TEXT NOT NULL,
  delta_c REAL NOT NULL, result TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE inflight (id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL, payload TEXT NOT NULL,
  state TEXT NOT NULL, tier_at_start TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE events (id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL, kind TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', at TEXT NOT NULL);
CREATE TABLE verify_proj (id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL, kind TEXT NOT NULL,
  projection TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE store_kv (board_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
  PRIMARY KEY(board_id, key));
"""


def test_老库迁移补口径列与跨芯册且不丢数据():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_OLD_SCHEMA)
    conn.execute(
        "INSERT INTO rules(id, up_celsius, down_celsius, cool_seconds, write_cost, frozen) "
        "VALUES (1, 70.0, 45.0, 20, 5, '否')"
    )
    conn.execute("INSERT INTO boards(id, name, active) VALUES (1, '主芯', '是')")
    conn.execute("INSERT INTO tier_state(board_id, tier, at) VALUES (1, '降频', 't0')")
    conn.commit()

    init_schema(conn)  # 建新表（IF NOT EXISTS，不动旧表）
    migrate(conn)       # 给旧 rules 补 cross_policy
    conn.commit()

    # 旧数据仍在
    assert conn.execute("SELECT tier FROM tier_state WHERE board_id=1").fetchone()["tier"] == "降频"
    # 新列存在且默认隔离
    row = conn.execute("SELECT cross_policy FROM rules WHERE id=1").fetchone()
    assert row["cross_policy"] == "隔离"
    # 跨芯册表已建、可读、初始为空
    fu, zhu = cross_book(conn)
    assert fu == [] and zhu == []
    # 再跑一次迁移必须幂等
    migrate(conn)
    assert get_cross_policy(conn) == "隔离"
    conn.close()


def test_迁移后切连坐可正常落账(client):
    # 走完整应用路径确认新列可写、CHECK 约束生效
    r = client.post("/api/温规", json={"cross_policy": "连坐"})
    assert r.status_code == 200
    assert r.json()["温规"]["cross_policy"] == "连坐"
    r = client.post("/api/温规", json={"cross_policy": "隔离"})
    assert r.json()["温规"]["cross_policy"] == "隔离"


def test_seed_对已存在数据为空操作(client):
    before = client.get("/api/对拍").json()
    seed_if_empty()
    after = client.get("/api/对拍").json()
    assert after["档名"] == before["档名"]
    boards = client.get("/api/板芯").json()["板芯"]
    assert len(boards) == 2
