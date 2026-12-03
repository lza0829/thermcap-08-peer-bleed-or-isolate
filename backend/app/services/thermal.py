from __future__ import annotations
import sqlite3
from app.services.common import TIERS, now

# 升档方向上的档位次序
_TIER_ORDER = {"全速": 0, "降频": 1, "只读": 2, "停写": 3}
CROSS_POLICIES = ("隔离", "连坐")
SCOPE_SECONDARY = "副芯过阈"
SCOPE_PRIMARY = "主芯过阈"
NO_EVIDENCE = "无旁证"


def active_board_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT id FROM boards WHERE active='是' LIMIT 1").fetchone()
    if not row:
        raise RuntimeError("无活动板芯")
    return int(row["id"])


def get_tier(conn: sqlite3.Connection, board_id: int) -> str:
    row = conn.execute("SELECT tier FROM tier_state WHERE board_id=?", (board_id,)).fetchone()
    return row["tier"] if row else "全速"


def get_budget(conn: sqlite3.Connection, board_id: int) -> tuple[int, int]:
    row = conn.execute("SELECT points_left, points_cap FROM budget WHERE board_id=?", (board_id,)).fetchone()
    return (int(row["points_left"]), int(row["points_cap"])) if row else (0, 0)


def get_rules(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM rules WHERE id=1").fetchone()


def get_cross_policy(conn: sqlite3.Connection) -> str:
    rules = get_rules(conn)
    return rules["cross_policy"] if rules else "隔离"


def max_probe_c(conn: sqlite3.Connection, board_id: int) -> float:
    row = conn.execute(
        "SELECT MAX(celsius) AS c FROM probes WHERE board_id=? AND alive='是'",
        (board_id,),
    ).fetchone()
    return float(row["c"] or 0.0)


def add_event(conn: sqlite3.Connection, board_id: int, kind: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO events(board_id, kind, detail, at) VALUES (?,?,?,?)",
        (board_id, kind, detail, now()),
    )


def set_tier(conn: sqlite3.Connection, board_id: int, tier: str, detail: str) -> None:
    if tier not in TIERS:
        raise ValueError("未知档位")
    conn.execute(
        "INSERT INTO tier_state(board_id, tier, at) VALUES (?,?,?) "
        "ON CONFLICT(board_id) DO UPDATE SET tier=excluded.tier, at=excluded.at",
        (board_id, tier, now()),
    )
    add_event(conn, board_id, "改档", f"{tier}|{detail}")


def refresh_verify(conn: sqlite3.Connection, board_id: int) -> None:
    tier = get_tier(conn, board_id)
    left, cap = get_budget(conn, board_id)
    c = max_probe_c(conn, board_id)
    cool = conn.execute("SELECT remain_sec, forced, fan FROM cool_state WHERE board_id=?", (board_id,)).fetchone()
    proj = f"档位={tier};探温最高={c:.1f};预算={left}/{cap};冷却秒={cool['remain_sec'] if cool else 0};急冷={cool['forced'] if cool else '否'}"
    conn.execute("DELETE FROM verify_proj WHERE board_id=?", (board_id,))
    conn.execute(
        "INSERT INTO verify_proj(board_id, kind, projection, at) VALUES (?,?,?,?)",
        (board_id, "综合", proj, now()),
    )


def _up_target(c: float, up: float) -> str | None:
    if c >= up + 15:
        return "停写"
    if c >= up + 5:
        return "只读"
    if c >= up:
        return "降频"
    return None


def apply_up_tier(
    conn: sqlite3.Connection, board_id: int, c: float, cur: str, detail_prefix: str
) -> str | None:
    """按温度把档位向上升。只升不降；没有实际升档返回 None。"""
    rules = get_rules(conn)
    target = _up_target(c, float(rules["up_celsius"]))
    if target is None or _TIER_ORDER[target] <= _TIER_ORDER[cur]:
        return None
    set_tier(conn, board_id, target, f"{detail_prefix}{c:.1f}")
    return target


def maybe_auto_tier(conn: sqlite3.Connection, board_id: int) -> None:
    rules = get_rules(conn)
    if rules and rules["frozen"] == "是":
        return
    c = max_probe_c(conn, board_id)
    cur = get_tier(conn, board_id)
    up = float(rules["up_celsius"])
    down = float(rules["down_celsius"])

    if c >= up:
        new_tier = apply_up_tier(conn, board_id, c, cur, "过阈")
        if new_tier is not None:
            if board_id == 2:
                _record_secondary_event(conn, c, new_tier)
            elif board_id == 1:
                _record_primary_event(conn, c, cur, new_tier)
        return

    if c <= down and cur != "全速":
        cool = conn.execute(
            "SELECT remain_sec FROM cool_state WHERE board_id=?", (board_id,)
        ).fetchone()
        if cool and int(cool["remain_sec"]) <= 0:
            set_tier(conn, board_id, "全速", f"冷却后{c:.1f}")


# ---------- 跨芯对拍册 ----------

def _last_tier_detail(conn: sqlite3.Connection, board_id: int) -> str:
    row = conn.execute(
        "SELECT detail FROM events WHERE board_id=? AND kind='改档' "
        "ORDER BY id DESC LIMIT 1",
        (board_id,),
    ).fetchone()
    return row["detail"] if row else NO_EVIDENCE


def _latest_xin_len(conn: sqlite3.Connection) -> int | None:
    """最近一笔主芯成功许写的载荷长度（跨芯旁证三件之一）。"""
    row = conn.execute(
        "SELECT payload FROM write_log WHERE board_id=1 AND result LIKE '成功%' "
        "ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return len(row["payload"]) if row else None


def _append_book(
    conn: sqlite3.Connection,
    scope: str,
    policy: str,
    trigger_board: int,
    primary_before: str,
    primary_after: str,
    secondary_after: str,
    evidence: str,
    sec_max: float,
) -> None:
    seq_row = conn.execute(
        "SELECT COALESCE(MAX(seq), 0) + 1 AS s FROM cross_event_book"
    ).fetchone()
    conn.execute(
        "INSERT INTO cross_event_book(seq, scope, policy, trigger_board, primary_before, "
        "primary_after, secondary_after, evidence, secondary_max_c, xin_payload_len, at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            seq_row["s"], scope, policy, trigger_board, primary_before, primary_after,
            secondary_after, evidence, sec_max, _latest_xin_len(conn), now(),
        ),
    )


def _record_secondary_event(
    conn: sqlite3.Connection, sec_max: float, sec_after: str
) -> None:
    """副芯过阈收口：一次只听一种口径，并落四格跨芯册。"""
    policy = get_cross_policy(conn)
    primary_before = get_tier(conn, 1)
    if policy == "连坐":
        primary_after = apply_up_tier(conn, 1, sec_max, primary_before, "连坐副芯过阈")
        if primary_after is None:
            # 主芯已不低于应处档：仍须在主芯烫迹留连坐旁证，不许静默
            set_tier(conn, 1, primary_before, f"连坐复核{sec_max:.1f}")
            primary_after = primary_before
        evidence = _last_tier_detail(conn, 1)
    else:
        # 隔离：主芯档位/预算/烫迹一律不写
        primary_after = primary_before
        evidence = NO_EVIDENCE
    _append_book(
        conn, SCOPE_SECONDARY, policy, 2,
        primary_before, primary_after, sec_after, evidence, sec_max,
    )


def _record_primary_event(
    conn: sqlite3.Connection, primary_max: float, primary_before: str, primary_after: str
) -> None:
    """主芯过阈进另袋（主过册），与副芯入口分袋，不得冒充副芯过阈。"""
    policy = get_cross_policy(conn)
    secondary_after = get_tier(conn, 2)
    evidence = _last_tier_detail(conn, 1)
    _append_book(
        conn, SCOPE_PRIMARY, policy, 1,
        primary_before, primary_after, secondary_after, evidence, primary_max,
    )


def board_snapshot(conn: sqlite3.Connection) -> tuple[dict, dict]:
    """双芯档名 + 双芯探温，键为板芯 id 字符串。"""
    tiers, temps = {}, {}
    rows = conn.execute("SELECT id FROM boards ORDER BY id").fetchall()
    for r in rows:
        bid = int(r["id"])
        tiers[str(bid)] = get_tier(conn, bid)
        temps[str(bid)] = max_probe_c(conn, bid)
    return tiers, temps


def cross_book(conn: sqlite3.Connection) -> tuple[list, list]:
    rows = conn.execute(
        "SELECT * FROM cross_event_book ORDER BY seq"
    ).fetchall()
    fu, zhu = [], []
    for r in rows:
        item = {
            "seq": r["seq"],
            "scope": r["scope"],
            "策略": r["policy"],
            "触发板芯": r["trigger_board"],
            "过阈前主芯档名": r["primary_before"],
            "过阈后主芯档名": r["primary_after"],
            "过阈后副芯档名": r["secondary_after"],
            "连坐旁证": r["evidence"],
            "副芯最高温": r["secondary_max_c"],
            "主芯辛载荷长度": r["xin_payload_len"],
        }
        (fu if r["scope"] == SCOPE_SECONDARY else zhu).append(item)
    return fu, zhu
