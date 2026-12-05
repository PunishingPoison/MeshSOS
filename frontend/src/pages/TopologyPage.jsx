import React, { useMemo, useState } from "react";
import { ReactFlow, Background, Controls } from "@xyflow/react";
import { GitBranch, Link2, Link2Off } from "lucide-react";
import { api } from "../services/api.js";
import { StatusBadge } from "../components/StatusBadge.jsx";

export default function TopologyPage({ snapshot, onRefresh }) {
  const [busyLink, setBusyLink] = useState(null);
  const [error, setError] = useState(null);

  const activeForwardEdges = useMemo(() => {
    const pairs = new Set();
    const latest = snapshot.messages?.[0];
    if (latest?.route_trace && latest.route_trace.length >= 2) {
      for (let i = 0; i < latest.route_trace.length - 1; i++) {
        const pair = [latest.route_trace[i], latest.route_trace[i + 1]].sort().join("-");
        pairs.add(pair);
      }
    }
    return pairs;
  }, [snapshot.messages]);

  const nodes = useMemo(() => {
    return (snapshot.topology?.nodes || []).map((n) => {
      const online = n.status === "ONLINE";
      return {
        id: n.id,
        position: n.position || { x: 200, y: 150 },
        data: {
          label: (
            <div className="text-center px-2 py-1">
              <div className="font-semibold text-xs tracking-wide">{n.id}</div>
              <div className="text-[10px] opacity-80">
                TCP {n.tcp_port} · {n.status}
              </div>
              {n.pending_count > 0 && (
                <div className="text-[10px] text-amber-300 mt-0.5">
                  Queued: {n.pending_count}
                </div>
              )}
            </div>
          ),
        },
        style: {
          background: online ? "#062c24" : "#2a1219",
          color: "#f8fafc",
          border: `2px solid ${online ? "#10b981" : "#f43f5e"}`,
          borderRadius: "12px",
          width: 145,
          boxShadow: online ? "0 0 18px rgba(16, 185, 129, 0.2)" : "none",
        },
      };
    });
  }, [snapshot.topology?.nodes]);

  const edges = useMemo(() => {
    return (snapshot.topology?.links || []).map((lnk) => {
      const isHighlighted = lnk.active && activeForwardEdges.has(lnk.id);
      const stroke = !lnk.enabled ? "#475569" : lnk.active ? (isHighlighted ? "#22d3ee" : "#10b981") : "#f43f5e";
      return {
        id: lnk.id,
        source: lnk.source,
        target: lnk.target,
        animated: Boolean(isHighlighted),
        label: !lnk.enabled ? "DISABLED" : lnk.active ? `cost ${lnk.cost}` : "DOWN",
        labelStyle: { fill: "#cbd5e1", fontSize: 10, fontWeight: 600 },
        labelBgStyle: { fill: "#0f172a", fillOpacity: 0.9 },
        style: {
          stroke,
          strokeWidth: isHighlighted ? 3 : 2,
          strokeDasharray: lnk.enabled ? undefined : "6 4",
        },
      };
    });
  }, [snapshot.topology?.links, activeForwardEdges]);

  const toggleLink = async (link) => {
    setBusyLink(link.id);
    setError(null);
    try {
      if (link.enabled) {
        await api.disableLink(link.source, link.target);
      } else {
        await api.enableLink(link.source, link.target);
      }
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyLink(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
        <h2 className="text-lg font-semibold text-slate-100">Logical Network Topology</h2>
        <p className="text-xs text-slate-400 mt-1">
          Interactive overlay graph (React Flow). Disabling a logical link forces Dijkstra route
          recalculation without disconnecting physical devices.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="h-[340px] sm:h-[400px] w-full bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          fitViewOptions={{ padding: 0.3 }}
          nodesDraggable={false}
        >
          <Background color="#1e293b" gap={20} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Link2 className="w-4 h-4 text-cyan-400" /> Logical Link Controls
          </h3>
          <div className="space-y-2.5">
            {(snapshot.topology?.links || []).map((lnk) => (
              <div
                key={lnk.id}
                className="flex items-center justify-between gap-3 p-3 rounded-lg bg-slate-950/70 border border-slate-800"
              >
                <div>
                  <div className="text-sm font-medium text-slate-100">
                    {lnk.source} ↔ {lnk.target}
                  </div>
                  <div className="text-xs text-slate-400">
                    {lnk.enabled ? (lnk.active ? "Active & Connected" : "Enabled (Peer Offline)") : "Logically Disabled"}
                  </div>
                </div>
                <button
                  disabled={busyLink === lnk.id}
                  onClick={() => toggleLink(lnk)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                    lnk.enabled
                      ? "bg-rose-500/15 text-rose-300 border-rose-500/30 hover:bg-rose-500/25"
                      : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30 hover:bg-emerald-500/25"
                  }`}
                >
                  {lnk.enabled ? (
                    <>
                      <Link2Off className="w-3.5 h-3.5" /> Disable
                    </>
                  ) : (
                    <>
                      <Link2 className="w-3.5 h-3.5" /> Enable
                    </>
                  )}
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-cyan-400" /> Active Dijkstra Routes
          </h3>
          {(snapshot.topology?.routes || []).length === 0 ? (
            <div className="text-xs text-slate-500 py-4">
              No active routes yet. Start at least two peers to observe UDP discovery and routing.
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {snapshot.topology.routes.map((r, idx) => (
                <div
                  key={`${r.source_id}-${r.destination_id}-${idx}`}
                  className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-slate-950/70 border border-slate-800"
                >
                  <div className="font-mono text-slate-200">{r.path.join(" → ")}</div>
                  <div className="flex items-center gap-2">
                    <span className="text-slate-400">next: {r.next_hop}</span>
                    <StatusBadge value={`COST ${r.cost}`} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
