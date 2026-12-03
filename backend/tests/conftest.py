from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# 用内存库：每用例一次性数据，零文件系统冷建连开销，且天然隔离
os.environ["THERMCAP_DB"] = ":memory:"

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402


@pytest.fixture()
def client():
    # 每个用例一块干净的内存库：删掉静态连接即可让下次连接重建
    from app import db as db_mod
    db_mod._conn = None
    seed_if_empty()
    yield TestClient(app)


# ---- 场景小帮手 ----

def switch(client, board_id: int):
    r = client.post("/api/板芯/切换", json={"board_id": board_id})
    assert r.status_code == 200, r.text
    return r.json()


def set_policy(client, policy: str):
    r = client.post("/api/温规", json={"cross_policy": policy})
    assert r.status_code == 200, r.text
    return r.json()


def heat_secondary_over(client, delta_c: float = 32.0):
    """切到副芯加压，使副芯探温越过升档阈（种子副芯 41℃，阈 70℃）。"""
    switch(client, 2)
    r = client.post("/api/负载/加压", json={"delta_c": delta_c})
    assert r.status_code == 200, r.text
    return r.json()


def tier_of(client, board_id: int) -> str:
    r = client.get(f"/api/档位?board_id={board_id}")
    assert r.status_code == 200, r.text
    return r.json()["档位"]


def budget_of(client, board_id: int) -> dict:
    r = client.get(f"/api/预算?board_id={board_id}")
    assert r.status_code == 200, r.text
    return r.json()
