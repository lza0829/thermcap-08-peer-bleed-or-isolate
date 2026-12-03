import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

/**
 * 板芯旁读控件：null=跟当前板（可写口径），1/2=指定侧读（只读，不产生任何写入）。
 * 侧读只用于核对另一芯的探温、档位、预算、烫迹，绝不在该芯许写。
 */
export function useBoardScope() {
  const [boards, setBoards] = useState([]);
  const [scope, setScope] = useState(null);

  const loadBoards = useCallback(() => {
    api("/板芯").then((d) => setBoards(d.板芯 || [])).catch(() => {});
  }, []);
  useEffect(() => { loadBoards(); }, [loadBoards]);

  const activeId = boards.find((b) => b.active === "是")?.id ?? null;
  const viewId = scope ?? activeId;
  const isSide = scope !== null && scope !== activeId;
  const qs = scope === null ? "" : `?board_id=${scope}`;

  return { boards, scope, setScope, activeId, viewId, isSide, qs, reloadBoards: loadBoards };
}

export function BoardScope({ scopeState }) {
  const { boards, scope, setScope, activeId } = scopeState;
  return (
    <div className="card scope-card">
      <h2>板芯旁读</h2>
      <div className="row" style={{ margin: 0 }}>
        <button className={scope === null ? "primary" : ""} onClick={() => setScope(null)}>
          当前板（可写）{activeId !== null ? ` · 芯${activeId}` : ""}
        </button>
        {boards.map((b) => (
          <button
            key={b.id}
            className={scope === b.id ? "primary" : ""}
            onClick={() => setScope(b.id)}
          >
            {b.name}
            {b.active === "是" ? "（当前）" : "（侧读）"}
          </button>
        ))}
      </div>
      {scopeState.isSide && (
        <div className="muted" style={{ marginTop: 8 }}>
          侧读只读：此芯的探温/档位/预算/烫迹可核对，许写与加压仍只走当前板。
        </div>
      )}
    </div>
  );
}
