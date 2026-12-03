import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useBoardScope, BoardScope } from "../boardScope";

export default function Trail() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const scopeState = useBoardScope();
  const load = () =>
    api(`/烫迹${scopeState.qs}`).then(setData).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, [scopeState.qs]);
  return (
    <div>
      <h1>烫迹</h1>
      <p className="lead">升档、降档、许写、加压、急冷事件流水。连坐旁证只在听连坐侧可核。</p>
      {err && <div className="err">{err}</div>}
      <BoardScope scopeState={scopeState} />
      <div className="card" style={{ marginTop: 12 }}>
        <table>
          <thead><tr><th>种类</th><th>详情</th><th>时间</th></tr></thead>
          <tbody>
            {(data?.事件 || []).map((r) => (
              <tr
                key={r.id}
                className={r.detail && r.detail.includes("连坐") ? "lianzuo" : ""}
              >
                <td>{r.kind}</td>
                <td>{r.detail}</td>
                <td>{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="row"><button onClick={load}>刷新</button></div>
    </div>
  );
}
