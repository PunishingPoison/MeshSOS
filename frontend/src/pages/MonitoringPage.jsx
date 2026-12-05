import React, { useMemo, useState } from "react";
import { Activity, Radio } from "lucide-react";
import { MetricTile } from "../components/StatusBadge.jsx";

const FILTERS = [
  { id: "ALL", label: "All events" },
  { id: "DISCOVERY", label: "Discovery" },
  { id: "ROUTING", label: "Routing" },
  { id: "MESSAGING", label: "Messaging" },
  { id: "SECURITY", label: "Security" },
];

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
        <MetricTile
          label="Avg delivery latency"
          value={
            metrics?.delivery_latency?.avg_ms != null ? `${metrics.delivery_latency.avg_ms} ms` : "None"
          }
          tone="text-teal-300"
        />
        <MetricTile
          label="Pending relay queue"
          value={metrics?.overview?.pending_queue_count ?? 0}
          tone="text-amber-300"
        />
        <MetricTile
          label="Security failures"
          value={metrics?.security_metrics?.security_failures ?? 0}
          tone="text-rose-300"
        />
        <MetricTile
          label="Rejected messages"
          value={metrics?.security_metrics?.rejected_messages ?? 0}
          tone="text-amber-300"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-[#121C27] border border-[#233347] rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#EDF2F7] flex items-center gap-2">
              <Activity className="w-4 h-4 text-teal-400" /> Network and delivery events
            </h2>
            <div className="flex flex-wrap gap-1.5">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setFilter(f.id)}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                    filter === f.id
                      ? "bg-teal-600 text-white"
                      : "bg-[#0B121B] text-[#94A3B8] border border-[#233347] hover:text-[#EDF2F7]"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-1">
            {filteredEvents.length === 0 ? (
              <div className="text-xs text-[#64748B] py-8 text-center">
                No matching events recorded yet.
              </div>
            ) : (
              filteredEvents.map((ev) => (
                <div
                  key={ev.event_id}
                  className="p-2.5 rounded-lg bg-[#0B121B] border border-[#233347] text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sky-300">{ev.peer_id}</span>
                      <span className="font-mono-tabular text-[#EDF2F7]">{ev.event_type}</span>
                    </div>
                    <span className="font-mono-tabular text-[#64748B]">
                      {new Date(ev.event_timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  {ev.details && Object.keys(ev.details).length > 0 && (
                    <div className="font-mono-tabular text-[11px] text-[#94A3B8] break-all">
                      {JSON.stringify(ev.details)}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-[#121C27] border border-[#233347] rounded-xl p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#EDF2F7] flex items-center gap-2">
            <Radio className="w-4 h-4 text-teal-400" /> Recent UDP heartbeats
          </h2>
          <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-1">
            {(snapshot.udp_packets || []).length === 0 ? (
              <div className="text-xs text-[#64748B] py-8 text-center">
                No UDP discovery or heartbeat datagrams observed yet.
              </div>
            ) : (
              snapshot.udp_packets.slice(0, 40).map((pkt, i) => (
                <div
                  key={`${pkt.timestamp}-${i}`}
                  className="p-2 rounded-lg bg-[#0B121B] border border-[#233347] text-xs flex items-center justify-between gap-2"
                >
                  <div>
                    <span className="text-[#EDF2F7] font-medium">{pkt.from_peer}</span>
                    <span className="text-[#64748B]"> to {pkt.receiver_peer}</span>
                  </div>
                  <span className="font-mono-tabular text-[11px] text-teal-300">
                    {pkt.packet_type}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
