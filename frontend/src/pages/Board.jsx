import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const POLICIES = ["隔离", "连坐"];

function BookTable({ rows, emptyHint, withScope }) {
  if (!rows || rows.length === 0) return <div className="muted">{emptyHint}</div>;
  return (
    <table>
      <thead>
        <tr>
          <th>序</th>
          {withScope && <th>袋</th>}
          <th>口径</th>
          <th>过阈前主芯档名</th>
          <th>过阈后主芯档名</th>
          <th>过阈后副芯档名</th>
          <th>副芯最高温</th>
          <th>连坐旁证</th>
          <th>主芯辛载荷长度</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.seq}>
            <td>{r.seq}</td>
            {withScope && <td>{r.scope}</td>}
            <td>{r.策略}</td>
            <td>{r.过阈前主芯档名}</td>
            <td className={r.过阈前主芯档名 === r.过阈后主芯档名 ? "ok" : "bad"}>
              {r.过阈后主芯档名}
            </td>
            <td>{r.过阈后副芯档名}</td>
            <td>{Number(r.副芯最高温).toFixed(1)}</td>
            <td className={r.连坐旁证 === "无旁证" ? "muted" : "ok"}>{r.连坐旁证}</td>
            <td>{r.主芯辛载荷长度 ?? "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Board() {
  const [data, setData] = useState(null);
  const [rules, setRules] = useState(null);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    Promise.all([api("/板芯"), api("/对拍"), api("/温规")])
      .then(([b, d, r]) => { setData({ ...b, ...d }); setRules(r.温规); })
      .catch((e) => setErr(String(e.message || e)));
  }, []);
  useEffect(() => { load(); }, [load]);

  const sw = async (id) => {
    setErr("");
    try {
      const r = await api("/板芯/切换", { method: "POST", body: JSON.stringify({ board_id: id }) });
      // 先核对双芯档名/双芯探温再落屏
      if (!r.双芯档名 || !r.双芯探温) throw new Error("切板未回双芯对拍");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const setPolicy = async (cross_policy) => {
    setErr("");
    try {
      const r = await api("/温规", { method: "POST", body: JSON.stringify({ cross_policy }) });
      setRules(r.温规);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const policy = rules?.cross_policy || "隔离";
  return (
    <div>
      <h1>板芯</h1>
      <p className="lead">
        主芯副芯各有探温与档位。跨芯热事件一次只听一种口径：隔离只收口副芯，连坐必须在主芯烫迹留旁证。
      </p>
      {err && <div className="err">{err}</div>}

      <div className="card" style={{ marginBottom: 12 }}>
        <h2>跨芯口径（一次只听一种）</h2>
        <div className="row" style={{ margin: 0 }}>
          {POLICIES.map((p) => (
            <button key={p} className={policy === p ? "primary" : ""} onClick={() => setPolicy(p)}>
              听{p}
            </button>
          ))}
          <span className="muted" style={{ alignSelf: "center" }}>
            当前：{policy}
            {policy === "隔离"
              ? " · 副芯过阈主芯档位/预算/烫迹不动"
              : " · 副芯过阈主芯必须升非全速且留连坐旁证"}
          </span>
        </div>
      </div>

      <div className="grid">
        {(data?.板芯 || []).map((b) => (
          <div className="card" key={b.id}>
            <h2>{b.name}</h2>
            <div className="metric">{data?.双芯档名?.[String(b.id)] ?? "-"}</div>
            <div className="muted">
              探温 {data?.双芯探温?.[String(b.id)]?.toFixed?.(1) ?? "-"}℃ ·{" "}
              {b.active === "是" ? "当前" : "待命"}
            </div>
            <div className="row">
              <button className="primary" disabled={b.active === "是"} onClick={() => sw(b.id)}>
                切到此芯
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="card" style={{ marginTop: 12 }}>
        <h2>副芯过阈册（跨芯册 · 四格同窗）</h2>
        <BookTable rows={data?.副芯册} emptyHint="尚无副芯过阈记录" withScope={false} />
      </div>

      <div className="card" style={{ marginTop: 12 }}>
        <h2>主过袋（主芯过阈对照，与副芯入口分袋）</h2>
        <BookTable rows={data?.主过册} emptyHint="尚无主芯过阈记录" withScope={false} />
      </div>

      <div className="row"><button onClick={load}>刷新对拍</button></div>
    </div>
  );
}
