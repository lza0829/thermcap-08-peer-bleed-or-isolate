"""副芯过阈主芯对拍 —— 跨芯热事件红测。

口径（一次只听一种）：
- 隔离：副芯过阈只收口副芯档位，主芯档位/预算/烫迹一律不动，旁证明确记“无旁证”。
- 连坐：副芯过阈时主芯同步升到非全速，且主芯烫迹必须留“连坐”旁证原文。
错账：听隔离却主芯升档；听连坐却主芯仍全速或烫迹无连坐旁证。
"""
from __future__ import annotations

from conftest import switch, set_policy, heat_secondary_over, tier_of, budget_of  # noqa: E402


def _events(client, board_id: int):
    r = client.get(f"/api/烫迹?board_id={board_id}")
    assert r.status_code == 200, r.text
    return r.json()["事件"]


def _tier_row_at(client, board_id: int) -> str:
    r = client.get(f"/api/对拍")
    assert r.status_code == 200, r.text
    return r.json()


def _duipai(client):
    r = client.get("/api/对拍")
    assert r.status_code == 200, r.text
    return r.json()


def _tier_stamp(client, board_id: int) -> str:
    from app.db import db
    with db() as conn:
        row = conn.execute("SELECT at FROM tier_state WHERE board_id=?", (board_id,)).fetchone()
        return row["at"]


def _cool_secondary_back_to_full(client):
    """把副芯凉回全速，为第二次过阈制造一次新的越线。"""
    r = client.post("/api/负载/卸压", json={"delta_c": 40})
    assert r.status_code == 200, r.text
    r = client.post("/api/冷却/滴答", json={"seconds": 25})
    assert r.status_code == 200, r.text
    assert r.json()["档位"] == "全速"


# ---------- 0. 策略口径 ----------

def test_默认只听隔离且策略只能二选一(client):
    r = client.get("/api/温规")
    assert r.status_code == 200
    assert r.json()["温规"]["cross_policy"] == "隔离"

    r = client.post("/api/温规", json={"cross_policy": "连坐"})
    assert r.status_code == 200
    assert r.json()["温规"]["cross_policy"] == "连坐"

    r = client.post("/api/温规", json={"cross_policy": "随便"})
    assert r.status_code == 422


# ---------- 1. 听隔离 ----------

def test_隔离_副芯过阈主芯档名预算烫迹全不动(client):
    set_policy(client, "隔离")
    primary_before = tier_of(client, 1)
    stamp_before = _tier_stamp(client, 1)
    b1_budget_before = budget_of(client, 1)
    b2_budget_before = budget_of(client, 2)
    tier_events_primary_before = [
        e for e in _events(client, 1) if e["kind"] == "改档"
    ]

    heat = heat_secondary_over(client)
    assert heat["最高"] >= 70.0
    # 副芯自身按副芯探温收口
    assert tier_of(client, 2) != "全速"

    switch(client, 1)
    # 主芯档位原样，连 tier_state 行都不许被重写
    assert tier_of(client, 1) == primary_before
    assert _tier_stamp(client, 1) == stamp_before
    # 两边预算都不许动
    assert budget_of(client, 1) == b1_budget_before
    assert budget_of(client, 2) == b2_budget_before
    # 主芯不得因副芯过阈新增任何改档事件，更不得有连坐字样
    tier_events_primary_after = [e for e in _events(client, 1) if e["kind"] == "改档"]
    assert tier_events_primary_after == tier_events_primary_before
    assert all("连坐" not in e["detail"] for e in _events(client, 1))

    dp = _duipai(client)
    # 主副档名同屏
    assert set(dp["档名"].keys()) == {"1", "2"}
    book = dp["副芯册"]
    assert len(book) == 1
    row = book[0]
    assert row["策略"] == "隔离"
    assert row["过阈前主芯档名"] == primary_before
    assert row["过阈后主芯档名"] == primary_before
    assert row["过阈后副芯档名"] == tier_of(client, 2)
    assert row["连坐旁证"] == "无旁证"
    assert row["副芯最高温"] >= 70.0
    assert dp["主过册"] == []


def test_隔离_切回拓印不被副芯档名覆盖(client):
    set_policy(client, "隔离")
    primary_before = tier_of(client, 1)
    heat_secondary_over(client)
    switch(client, 1)
    row = _duipai(client)["副芯册"][0]
    before_cell = row["过阈前主芯档名"]
    secondary_cell = row["过阈后副芯档名"]
    # 再来来看，拓印仍是主芯档名，不允许被副芯档名顶写
    dp = _duipai(client)
    row2 = dp["副芯册"][0]
    assert row2["过阈前主芯档名"] == before_cell == primary_before
    assert row2["过阈后主芯档名"] == primary_before
    assert row2["过阈后副芯档名"] == secondary_cell
    assert row2["过阈前主芯档名"] != row2["过阈后副芯档名"] or primary_before == secondary_cell


# ---------- 2. 听连坐 ----------

def test_连坐_主芯必须非全速且主芯烫迹留旁证原文(client):
    set_policy(client, "连坐")
    # 把主芯先拨回全速，放大“被拖升”这条缝
    switch(client, 1)
    r = client.post("/api/档位/手动", json={"tier": "全速"})
    assert r.status_code == 200, r.text
    b1_budget_before = budget_of(client, 1)
    b2_budget_before = budget_of(client, 2)

    heat_secondary_over(client)
    switch(client, 1)

    assert tier_of(client, 1) != "全速"
    primary_events = _events(client, 1)
    lianzuo = [e for e in primary_events if e["kind"] == "改档" and "连坐" in e["detail"]]
    assert lianzuo, "连坐口径下主芯烫迹必须有连坐旁证"
    evidence_text = lianzuo[0]["detail"]

    # 连坐只动档位，不许动预算
    assert budget_of(client, 1) == b1_budget_before
    assert budget_of(client, 2) == b2_budget_before

    row = _duipai(client)["副芯册"][0]
    assert row["策略"] == "连坐"
    assert row["过阈前主芯档名"] == "全速"
    assert row["过阈后主芯档名"] == tier_of(client, 1)
    assert row["过阈后副芯档名"] == tier_of(client, 2)
    assert row["连坐旁证"] == evidence_text
    assert "无旁证" not in row["连坐旁证"]


def test_禁止用切预算归属冒充档位连坐(client):
    set_policy(client, "连坐")
    switch(client, 1)
    client.post("/api/档位/手动", json={"tier": "全速"})
    before_events = {(e["kind"], e["detail"]) for e in _events(client, 1)}
    b1 = budget_of(client, 1)
    heat_secondary_over(client)
    switch(client, 1)
    new_events = [e for e in _events(client, 1) if (e["kind"], e["detail"]) not in before_events]
    # 主芯侧唯一的新增必须是带连坐字样的改档，而不是预算/许写类动作
    assert len(new_events) == 1
    assert new_events[0]["kind"] == "改档" and "连坐" in new_events[0]["detail"]
    assert budget_of(client, 1) == b1


# ---------- 3. 连续两次过阈不得翻听 ----------

def test_连续副芯过阈两次策略不翻听(client):
    set_policy(client, "隔离")
    heat_secondary_over(client)
    _cool_secondary_back_to_full(client)
    heat_secondary_over(client, delta_c=55.0)
    switch(client, 1)

    dp = _duipai(client)
    book = dp["副芯册"]
    assert len(book) == 2
    assert [r["策略"] for r in book] == ["隔离", "隔离"]
    assert [r["连坐旁证"] for r in book] == ["无旁证", "无旁证"]
    assert book[0]["seq"] < book[1]["seq"]
    # 全局口径没有被事件翻掉
    assert client.get("/api/温规").json()["温规"]["cross_policy"] == "隔离"
    # 主芯始终没被拖升
    assert book[0]["过阈前主芯档名"] == book[1]["过阈后主芯档名"]


# ---------- 4. 主芯过阈另袋，不得冒充副芯入口 ----------

def test_主芯过阈入主过袋不得记副芯册(client):
    switch(client, 1)
    client.post("/api/档位/手动", json={"tier": "全速"})
    secondary_tier_before = tier_of(client, 2)
    r = client.post("/api/负载/加压", json={"delta_c": 1})
    assert r.status_code == 200, r.text
    assert r.json()["档位"] != "全速"

    dp = _duipai(client)
    assert dp["副芯册"] == []
    assert len(dp["主过册"]) == 1
    assert dp["主过册"][0]["触发板芯"] == 1
    assert dp["主过册"][0]["scope"] == "主芯过阈"
    # 副芯不得被主芯过阈波及
    assert tier_of(client, 2) == secondary_tier_before


def test_禁止主芯加压冒充副芯过阈(client):
    switch(client, 1)
    client.post("/api/负载/加压", json={"delta_c": 10})
    dp = _duipai(client)
    assert all(r["触发板芯"] != 2 for r in dp["副芯册"])
    assert all("副芯" not in r.get("连坐旁证", "") for r in dp["主过册"])


# ---------- 5. 预算旁读与许写分芯 ----------

def test_主芯许写不扣副芯预算且旁读差为〇(client):
    switch(client, 1)
    b2_before = budget_of(client, 2)
    r = client.post("/api/许写", json={"payload": "主芯辛"})
    assert r.status_code == 200
    assert r.json()["结果"].startswith("成功")
    b2_after = budget_of(client, 2)
    assert b2_after == b2_before  # 副芯旁读前后预算差记作〇
    b1 = budget_of(client, 1)
    assert b1["余量"] == 40 - 5

    # 跨芯旁证三件之一：主芯辛载荷长度
    heat_secondary_over(client)
    row = _duipai(client)["副芯册"][0]
    assert row["主芯辛载荷长度"] == len("主芯辛")


def test_旁读接口只读不写(client):
    stamp_before = _tier_stamp(client, 2)
    n_events = len(_events(client, 2))
    for path in ("/api/档位", "/api/预算", "/api/探温", "/api/烫迹", "/api/冷却"):
        r = client.get(f"{path}?board_id=2")
        assert r.status_code == 200, (path, r.text)
        assert r.json()["板芯"] == 2
    assert _tier_stamp(client, 2) == stamp_before
    assert len(_events(client, 2)) == n_events


# ---------- 6. 半截切板失败回退 ----------

def test_半烫在途拒切板且原样回退(client):
    switch(client, 1)
    r = client.post("/api/半烫/开始", json={"payload": "半8"})
    assert r.status_code == 200, r.text
    active_before = client.get("/api/板芯").json()["板芯"]
    cur = next(b for b in active_before if b["active"] == "是")
    assert cur["id"] == 1

    r = client.post("/api/板芯/切换", json={"board_id": 2})
    assert r.status_code == 409
    # 活动板芯仍是主芯，没有任何半截切换留下的脏账
    cur = next(b for b in client.get("/api/板芯").json()["板芯"] if b["active"] == "是")
    assert cur["id"] == 1
    assert client.get("/api/半烫?board_id=1").json()["在途"][0]["state"] == "在途"


def test_半烫回退不扣预算(client):
    switch(client, 1)
    b1_before = budget_of(client, 1)["余量"]
    r = client.post("/api/半烫/开始", json={"payload": "半8"})
    sid = r.json()["id"]
    r = client.post("/api/半烫/收口", json={"id": sid, "success": False})
    assert r.status_code == 200
    assert r.json()["状态"] == "回退"
    assert budget_of(client, 1)["余量"] == b1_before
    # 回退清掉在途后允许切板
    r = switch(client, 2)
    assert r["当前"] == 2


def test_切不存在板芯回退(client):
    r = client.post("/api/板芯/切换", json={"board_id": 99})
    assert r.status_code == 404
    cur = next(b for b in client.get("/api/板芯").json()["板芯"] if b["active"] == "是")
    assert cur["id"] == 1


def test_切板回双芯档名与双芯探温(client):
    r = switch(client, 2)
    assert set(r["双芯档名"].keys()) == {"1", "2"}
    assert set(r["双芯探温"].keys()) == {"1", "2"}


# ---------- 7. 冷启动 persistence ----------

def test_冷启动后两芯档名策略册仍可读(client):
    set_policy(client, "连坐")
    switch(client, 1)
    client.post("/api/档位/手动", json={"tier": "全速"})
    heat_secondary_over(client)
    switch(client, 1)
    dp_before = _duipai(client)

    from app.seed import seed_if_empty
    seed_if_empty()  # 进程重启再播种：已有数据时应为空操作

    dp_after = _duipai(client)
    assert dp_after["策略"] == "连坐"
    assert dp_after["档名"] == dp_before["档名"]
    assert len(dp_after["副芯册"]) == 1
    row = dp_after["副芯册"][0]
    # 四格同窗仍在
    assert all(k in row for k in (
        "过阈前主芯档名", "过阈后主芯档名", "过阈后副芯档名", "连坐旁证"))
    assert row["过阈前主芯档名"] == "全速"
    assert row["过阈后主芯档名"] != "全速"


# ---------- 8. 跨芯旁证三件同支一口径 ----------

def test_旁证三件同时支隔离(client):
    set_policy(client, "隔离")
    heat_secondary_over(client)
    row = _duipai(client)["副芯册"][0]
    assert isinstance(row["主芯辛载荷长度"], int | type(None))
    assert row["副芯最高温"] >= 70.0
    assert row["连坐旁证"] == "无旁证"
    # 三件同时指向隔离：主芯无改档痕迹
    assert tier_of(client, 1) == row["过阈前主芯档名"] == row["过阈后主芯档名"]
