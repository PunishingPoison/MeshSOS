import React, { useMemo, useState } from "react";
import { Activity, Radio } from "lucide-react";
import { StatCard } from "../components/StatusBadge.jsx";

const FILTERS = ["ALL", "DISCOVERY", "ROUTING", "MESSAGING", "SECURITY"];

function matchesCategory(eventType, filter) {
  if (filter === "ALL") return true;
  if (filter === "DISCOVERY") return eventType.includes("PEER_") || eventType.includes("DISCOVER");
  if (filter === "ROUTING") return eventType.includes("ROUTE") || eventType.includes("LINK_");
  if (filter === "MESSAGING")
    return (
      eventType.includes("MESSAGE") ||
      eventType.includes("ACK") ||
      eventType.includes("PENDING") ||
      eventType.includes("DUPLICATE")
    );
  if (filter === "SECURITY") return eventType.includes("SECURITY") || eventType.includes("REJECT");
  return true;
}

export default function MonitoringPage({ snapshot }) {
  const [filter, setFilter] = useState("ALL");

  const filteredEvents = useMemo(
    () => (snapshot.events || []).filter((e) => matchesCategory(e.event_type || "", filter)),
    [snapshot.events, filter]
  );

  const metrics = snapshot.metrics;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard
          label="Avg Delivery Latency"
          value={
            metrics?.delivery_latency?.avg_ms != null ? `${metrics.delivery_latency.avg_ms} ms` : "—"
          }
          accent="text-cyan-300"
        />
        <StatCard
          label="Pending Queue"
          value={metrics?.overview?.pending_queue_count ?? 0}
          accent="text-amber-300"
        />
        <StatCard
          label="Security Failures"
          value={metrics?.security_metrics?.security_failures ?? 0}
          accent="text-rose-400"
        />
        <StatCard
          label="Rejected Messages"
          value={metrics?.security_metrics?.rejected_messages ?? 0}
          accent="text-orange-300"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <Activity className="w-4 h-4 text-cyan-400" /> Network &amp; Delivery Event Stream
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {FILTERS.map((f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition ${
                    filter === f
                      ? "bg-cyan-600 text-white"
                      : "bg-slate-800 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-1">
            {filteredEvents.length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">No matching events recorded.</div>
            ) : (
              filteredEvents.map((ev) => (
                <div
                  key={ev.event_id}
                  className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800/80 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-cyan-300">{ev.peer_id}</span>
                      <span className="font-mono text-slate-100">{ev.event_type}</span>
                    </div>
                    <span className="text-slate-500">
                      {new Date(ev.event_timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  {ev.details && Object.keys(ev.details).length > 0 && (
                    <div className="font-mono text-[11px] text-slate-400 break-all">
                      {JSON.stringify(ev.details)}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Radio className="w-4 h-4 text-emerald-400" /> Recent UDP Heartbeats
          </h3>
          <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-1">
            {(snapshot.udp_packets || []).length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">
                No UDP discovery or heartbeat datagrams observed yet.
              </div>
            ) : (
              snapshot.udp_packets.slice(0, 40).map((pkt, i) => (
                <div
                  key={`${pkt.timestamp}-${i}`}
                  className="p-2 rounded-lg bg-slate-950/70 border border-slate-800/80 text-[11px] flex items-center justify-between gap-2"
                >
                  <div>
                    <span className="text-slate-200 font-medium">{pkt.from_peer}</span>
                    <span className="text-slate-500"> → {pkt.receiver_peer}</span>
                  </div>
                  <span className="font-mono text-emerald-400">{pkt.packet_type}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
