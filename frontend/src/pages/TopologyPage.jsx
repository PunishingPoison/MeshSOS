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
              <div className="font-semibold text-xs text-slate-900">
                {n.id.replace("PEER_", "Peer ")}
              </div>
              <div className="text-[11px] font-mono-tabular text-slate-500">
                TCP {n.tcp_port} ({online ? "Online" : "Offline"})
              </div>
              {n.pending_count > 0 && (
                <div className="text-[11px] text-amber-700 mt-0.5 font-semibold">
                  Queued: {n.pending_count}
                </div>
              )}
            </div>
          ),
        },
        style: {
          background: "#FFFFFF",
          color: "#0F172A",
          border: `2px solid ${online ? "#0F766E" : "#E11D48"}`,
          borderRadius: "14px",
          width: 158,
          boxShadow: online
            ? "0 4px 14px rgba(15, 118, 110, 0.12)"
            : "0 2px 8px rgba(225, 29, 72, 0.08)",
        },
      };
    });
  }, [snapshot.topology?.nodes]);

  const edges = useMemo(() => {
    return (snapshot.topology?.links || []).map((lnk) => {
      const isHighlighted = lnk.active && activeForwardEdges.has(lnk.id);
      const stroke = !lnk.enabled
        ? "#94A3B8"
        : lnk.active
        ? isHighlighted
          ? "#D97706"
          : "#0F766E"
        : "#E11D48";
      return {
        id: lnk.id,
        source: lnk.source,
        target: lnk.target,
        animated: Boolean(isHighlighted),
        label: !lnk.enabled ? "Disabled" : lnk.active ? `Cost ${lnk.cost}` : "Offline",
        labelStyle: { fill: "#0F172A", fontSize: 11, fontWeight: 600 },
        labelBgStyle: { fill: "#FFFFFF", fillOpacity: 0.95 },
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
      onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyLink(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <h1 className="text-lg font-semibold text-slate-900">Logical overlay topology</h1>
        <p className="text-xs text-slate-500 mt-1">
          Disabling a logical link forces Dijkstra route recalculation across surviving paths without terminating any peer process.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="h-[340px] sm:h-[400px] w-full bg-[#F1F5F9] border border-slate-200 rounded-2xl overflow-hidden">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          fitViewOptions={{ padding: 0.3 }}
          nodesDraggable={false}
        >
          <Background color="#CBD5E1" gap={22} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-3">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Link2 className="w-4 h-4 text-teal-700" /> Logical link switches
          </h2>
          <div className="space-y-2.5">
            {(snapshot.topology?.links || []).map((lnk) => (
              <div
                key={lnk.id}
                className="flex items-center justify-between gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200/80"
              >
                <div>
                  <div className="text-sm font-medium text-slate-900">
                    {lnk.source.replace("PEER_", "Peer ")} and{" "}
                    {lnk.target.replace("PEER_", "Peer ")}
                  </div>
                  <div className="text-xs text-slate-500">
                    {lnk.enabled
                      ? lnk.active
                        ? "Active link"
                        : "Enabled (waiting for peer)"
                      : "Logically disabled"}
                  </div>
                </div>
                <button
                  disabled={busyLink === lnk.id}
                  onClick={() => toggleLink(lnk)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                    lnk.enabled
                      ? "bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100"
                      : "bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100"
                  }`}
                >
                  {lnk.enabled ? (
                    <>
                      <Link2Off className="w-3.5 h-3.5" /> Disable link
                    </>
                  ) : (
                    <>
                      <Link2 className="w-3.5 h-3.5" /> Enable link
                    </>
                  )}
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-3">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-teal-700" /> Active Dijkstra routes
          </h2>
          {(snapshot.topology?.routes || []).length === 0 ? (
            <div className="text-xs text-slate-400 py-4">
              Start at least two peers to observe UDP discovery and shortest-path computation.
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {snapshot.topology.routes.map((r, idx) => (
                <div
                  key={`${r.source_id}-${r.destination_id}-${idx}`}
                  className="flex items-center justify-between text-xs p-2.5 rounded-xl bg-slate-50 border border-slate-200/80"
                >
                  <div className="flex flex-wrap items-center gap-1.5 font-mono-tabular text-slate-800">
                    {r.path.map((node, i) => (
                      <React.Fragment key={`${node}-${i}`}>
                        <span>{node.replace("PEER_", "Peer ")}</span>
                        {i < r.path.length - 1 && <span className="text-slate-400">/</span>}
                      </React.Fragment>
                    ))}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-slate-500">Next: {r.next_hop.replace("PEER_", "")}</span>
                    <StatusBadge value="NORMAL" label={`Cost ${r.cost}`} />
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
