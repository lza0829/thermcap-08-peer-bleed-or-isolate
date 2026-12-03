import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useBoardScope, BoardScope } from "../boardScope";

export default function Budget() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const scopeState = useBoardScope();
  const load = () =>
    api(`/预算${scopeState.qs}`).then(setData).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, [scopeState.qs]);
  const reset = async () => {
    setErr("");
    try {
      await api("/预算/重置", { method: "POST", body: "{}" });
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };
  const left = data?.余量 ?? 0;
  const cap = data?.上限 ?? 1;
  const pct = Math.max(0, Math.min(100, (left / cap) * 100));
  return (
    <div>
      <h1>预算</h1>
      <p className="lead">热预算点数。旁读他芯只看不动；他芯许写绝不扣本芯预算。</p>
      {err && <div className="err">{err}</div>}
      <BoardScope scopeState={scopeState} />
      <div className="card" style={{ marginTop: 12 }}>
        <h2>余量 / 上限（板芯 {data?.板芯 ?? "-"}）</h2>
        <div className="metric">{left} / {cap}</div>
        <div className="bar" style={{ marginTop: 10 }}><i style={{ width: `${pct}%` }} /></div>
      </div>
      <div className="row">
        <button className="primary" disabled={scopeState.isSide} onClick={reset}>重置预算</button>
        <button onClick={load}>刷新</button>
      </div>
      {scopeState.isSide && <div className="muted">侧读中：重置已禁用，旁读前后预算差为〇。</div>}
    </div>
  );
}
