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
              <div className="font-semibold text-xs text-[#EDF2F7]">{n.id.replace("_", " ")}</div>
              <div className="text-[11px] font-mono-tabular text-[#94A3B8]">
                TCP {n.tcp_port} ({online ? "Online" : "Offline"})
              </div>
              {n.pending_count > 0 && (
                <div className="text-[11px] text-amber-300 mt-0.5 font-medium">
                  Queued: {n.pending_count}
                </div>
              )}
            </div>
          ),
        },
        style: {
          background: online ? "#122929" : "#28141C",
          color: "#EDF2F7",
          border: `2px solid ${online ? "#14B8A6" : "#F43F5E"}`,
          borderRadius: "12px",
          width: 156,
          boxShadow: online ? "0 0 20px rgba(20, 184, 166, 0.16)" : "none",
        },
      };
    });
  }, [snapshot.topology?.nodes]);

  const edges = useMemo(() => {
    return (snapshot.topology?.links || []).map((lnk) => {
      const isHighlighted = lnk.active && activeForwardEdges.has(lnk.id);
      const stroke = !lnk.enabled
        ? "#475569"
        : lnk.active
        ? isHighlighted
          ? "#F59E0B"
          : "#14B8A6"
        : "#F43F5E";
      return {
        id: lnk.id,
        source: lnk.source,
        target: lnk.target,
        animated: Boolean(isHighlighted),
        label: !lnk.enabled ? "Disabled" : lnk.active ? `Cost ${lnk.cost}` : "Offline",
        labelStyle: { fill: "#EDF2F7", fontSize: 11, fontWeight: 500 },
        labelBgStyle: { fill: "#0B121B", fillOpacity: 0.92 },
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
    <div className="space-y-5">
      <div className="bg-[#121C27] border border-[#233347] rounded-xl p-4">
        <h1 className="text-lg font-semibold text-[#EDF2F7]">Logical overlay topology</h1>
        <p className="text-xs text-[#94A3B8] mt-1">
          Disabling a logical link forces Dijkstra route recalculation across surviving paths without shutting down any peer process.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="h-[340px] sm:h-[400px] w-full bg-[#121C27] border border-[#233347] rounded-xl overflow-hidden">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          fitViewOptions={{ padding: 0.3 }}
          nodesDraggable={false}
        >
          <Background color="#1E2B3A" gap={22} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#121C27] border border-[#233347] rounded-xl p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#EDF2F7] flex items-center gap-2">
            <Link2 className="w-4 h-4 text-teal-400" /> Logical link switches
          </h2>
          <div className="space-y-2.5">
            {(snapshot.topology?.links || []).map((lnk) => (
              <div
                key={lnk.id}
                className="flex items-center justify-between gap-3 p-3 rounded-lg bg-[#0B121B] border border-[#233347]"
              >
                <div>
                  <div className="text-sm font-medium text-[#EDF2F7]">
                    {lnk.source.replace("_", " ")} and {lnk.target.replace("_", " ")}
                  </div>
                  <div className="text-xs text-[#94A3B8]">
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
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition cursor-pointer ${
                    lnk.enabled
                      ? "bg-rose-500/15 text-rose-300 border-rose-500/30 hover:bg-rose-500/25"
                      : "bg-teal-500/15 text-teal-300 border-teal-500/30 hover:bg-teal-500/25"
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

        <div className="bg-[#121C27] border border-[#233347] rounded-xl p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#EDF2F7] flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-sky-400" /> Active Dijkstra routes
          </h2>
          {(snapshot.topology?.routes || []).length === 0 ? (
            <div className="text-xs text-[#64748B] py-4">
              Start at least two peers to observe UDP discovery and shortest-path computation.
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {snapshot.topology.routes.map((r, idx) => (
                <div
                  key={`${r.source_id}-${r.destination_id}-${idx}`}
                  className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-[#0B121B] border border-[#233347]"
                >
                  <div className="flex flex-wrap items-center gap-1.5 font-mono-tabular text-[#EDF2F7]">
                    {r.path.map((node, i) => (
                      <React.Fragment key={`${node}-${i}`}>
                        <span>{node.replace("PEER_", "Peer ")}</span>
                        {i < r.path.length - 1 && <span className="text-[#64748B]">/</span>}
                      </React.Fragment>
                    ))}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[#94A3B8]">Next: {r.next_hop.replace("PEER_", "")}</span>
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
