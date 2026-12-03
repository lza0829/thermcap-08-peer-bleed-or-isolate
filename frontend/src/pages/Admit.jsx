import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Admit() {
  const [data, setData] = useState(null);
  const [duals, setDuals] = useState(null);
  const [payload, setPayload] = useState("主芯辛");
  const [last, setLast] = useState(null);
  const [err, setErr] = useState("");
  const load = () =>
    Promise.all([api("/许写"), api("/板芯")])
      .then(([w, b]) => { setData(w); setDuals({ 档名: b.双芯档名, 探温: b.双芯探温 }); })
      .catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  const submit = async () => {
    setErr("");
    try {
      const r = await api("/许写", { method: "POST", body: JSON.stringify({ payload }) });
      setLast(r);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };
  return (
    <div>
      <h1>许写</h1>
      <p className="lead">按当前板的档位与预算申请业务写。先核对双芯档名再许写；他芯预算旁读不扣点。</p>
      {err && <div className="err">{err}</div>}

      <div className="grid">
        {(["1", "2"]).map((bid) => (
          <div className="card" key={bid}>
            <h2>{bid === "1" ? "主芯" : "副芯"}档名</h2>
            <div className="metric">{duals?.档名?.[bid] ?? "-"}</div>
            <div className="muted">探温 {duals?.探温?.[bid]?.toFixed?.(1) ?? "-"}℃</div>
          </div>
        ))}
      </div>

      <div className="row" style={{ marginTop: 12 }}>
        <input value={payload} onChange={(e) => setPayload(e.target.value)} />
        <button className="primary" onClick={submit}>申请许写（仅当前板 {data?.板芯 ?? "-"}）</button>
        <button onClick={load}>刷新</button>
      </div>
      {last && (
        <div className="card">
          <h2>最近回执</h2>
          <div className={String(last.结果).startsWith("成功") ? "ok" : "bad"}>{last.结果}</div>
          <div className="muted">
            档位 {last.档位} · 预算余 {last.预算余} · 载荷长度 {last.结果 ? payload.length : ""}
          </div>
        </div>
      )}
      <div className="card" style={{ marginTop: 12 }}>
        <h2>落点</h2>
        <table>
          <thead><tr><th>键</th><th>值</th></tr></thead>
          <tbody>
            {(data?.落点 || []).map((r) => <tr key={r.key}><td>{r.key}</td><td>{r.value}</td></tr>)}
          </tbody>
        </table>
      </div>
      <div className="card" style={{ marginTop: 12 }}>
        <h2>回执列表</h2>
        <table>
          <thead><tr><th>结果</th><th>载荷</th><th>所见档</th><th>预算后</th><th>时间</th></tr></thead>
          <tbody>
            {(data?.回执 || []).map((r) => (
              <tr key={r.id}><td>{r.result}</td><td>{r.payload}</td><td>{r.tier_seen}</td><td>{r.budget_after}</td><td>{r.at}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
