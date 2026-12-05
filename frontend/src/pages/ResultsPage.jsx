import React from "react";
import { Download } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { StatCard } from "../components/StatusBadge.jsx";

function fmtMs(metricObj) {
  if (!metricObj || metricObj.avg_ms == null) return "No samples yet";
  return `${metricObj.avg_ms} ms`;
}

export default function ResultsPage({ snapshot }) {
  const m = snapshot.metrics;

  const latencyChartData = (m?.delivery_latency?.samples || []).map((s, idx) => ({
    name: `#${idx + 1} (${s.hop_count}h)`,
    latency: s.value_ms,
  }));

  const discoveryChartData = (m?.discovery_time?.samples || []).map((s) => ({
    name: `${s.observer.replace("PEER_", "")}→${s.target.replace("PEER_", "")}`,
    ms: s.value_ms,
  }));

  const downloadJson = () => {
    const blob = new Blob(
      [JSON.stringify({ exported_at: new Date().toISOString(), metrics: m, messages: snapshot.messages }, null, 2)],
      { type: "application/json" }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `meshsos-results-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadCsv = () => {
    const header = "message_id,sender_id,destination_id,priority,status,hop_count,latency_ms,route_trace";
    const rows = (snapshot.messages || []).map((msg) =>
      [
        msg.message_id,
        msg.sender_id,
        msg.destination_id,
        msg.priority,
        msg.status,
        msg.hop_count,
        msg.latency_ms ?? "",
        `"${(msg.route_trace || []).join("->")}"`,
      ].join(",")
    );
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `meshsos-messages-${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-slate-900/70 border border-slate-800 rounded-xl p-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Measured Experiment Results</h2>
          <p className="text-xs text-slate-400 mt-1">
            {m?.environment_note ||
              "All metrics are computed strictly from real overlay runs (zero fabricated values)."}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={downloadJson}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-cyan-600 hover:bg-cyan-500 text-white transition"
          >
            <Download className="w-3.5 h-3.5" /> Export JSON
          </button>
          <button
            onClick={downloadCsv}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-3 gap-3 sm:gap-4">
        <StatCard
          label="Avg Delivery Latency"
          value={fmtMs(m?.delivery_latency)}
          accent="text-cyan-300"
          subtext={`Samples: ${m?.delivery_latency?.count ?? 0}`}
        />
        <StatCard
          label="Delivery Success Rate"
          value={
            m?.delivery_success_rate?.rate_pct != null
              ? `${m.delivery_success_rate.rate_pct}%`
              : "No samples yet"
          }
          accent="text-emerald-400"
          subtext={`${m?.delivery_success_rate?.delivered ?? 0} / ${m?.delivery_success_rate?.total ?? 0} messages`}
        />
        <StatCard
          label="Avg Recovery Time"
          value={fmtMs(m?.recovery_time)}
          accent="text-amber-300"
          subtext={`Samples: ${m?.recovery_time?.count ?? 0}`}
        />
        <StatCard
          label="Avg Discovery Time"
          value={fmtMs(m?.discovery_time)}
          accent="text-cyan-300"
          subtext={`Samples: ${m?.discovery_time?.count ?? 0}`}
        />
        <StatCard
          label="Avg Offline Delivery"
          value={fmtMs(m?.offline_delivery_time)}
          accent="text-emerald-400"
          subtext={`Samples: ${m?.offline_delivery_time?.count ?? 0}`}
        />
        <StatCard
          label="Duplicate Processing"
          value={m?.duplicate_metrics?.duplicate_processed_count ?? 0}
          accent="text-slate-100"
          subtext={`Suppressed duplicates: ${m?.duplicate_metrics?.duplicate_suppressed_count ?? 0}`}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <h3 className="text-sm font-semibold text-slate-200 mb-3">
            Message Delivery Latency (ms)
          </h3>
          {latencyChartData.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500">
              Send messages to populate real delivery latency measurements.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={latencyChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{ background: "#0f172a", border: "1px solid #334155", fontSize: 12 }}
                  />
                  <Bar dataKey="latency" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
          <h3 className="text-sm font-semibold text-slate-200 mb-3">
            UDP Peer Discovery Time (ms)
          </h3>
          {discoveryChartData.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500">
              Start peers to populate real UDP discovery timing measurements.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={discoveryChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{ background: "#0f172a", border: "1px solid #334155", fontSize: 12 }}
                  />
                  <Bar dataKey="ms" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
