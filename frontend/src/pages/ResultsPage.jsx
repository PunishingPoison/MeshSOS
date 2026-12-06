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
import { MetricTile } from "../components/StatusBadge.jsx";

function fmtMs(metricObj) {
  if (!metricObj || metricObj.avg_ms == null) return "No samples";
  return `${metricObj.avg_ms} ms`;
}

export default function ResultsPage({ snapshot }) {
  const m = snapshot.metrics;

  const latencyChartData = (m?.delivery_latency?.samples || []).map((s, idx) => ({
    name: `#${idx + 1} (${s.hop_count}h)`,
    latency: s.value_ms,
  }));

  const discoveryChartData = (m?.discovery_time?.samples || []).map((s) => ({
    name: `${s.observer.replace("PEER_", "")} to ${s.target.replace("PEER_", "")}`,
    ms: s.value_ms,
  }));

  const downloadJson = () => {
    const blob = new Blob(
      [
        JSON.stringify(
          { exported_at: new Date().toISOString(), metrics: m, messages: snapshot.messages },
          null,
          2
        ),
      ],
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
    const header =
      "message_id,sender_id,destination_id,priority,status,hop_count,latency_ms,route_trace";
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
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Measured experiment results</h1>
          <p className="text-xs text-slate-500 mt-1">
            {m?.environment_note ||
              "All metrics are computed strictly from real overlay runs with zero simulated values."}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={downloadJson}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-teal-700 hover:bg-teal-800 text-white transition cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> Export JSON
          </button>
          <button
            onClick={downloadCsv}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-100 hover:bg-slate-200 text-slate-800 transition cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-3 gap-3 sm:gap-4">
        <MetricTile
          label="Avg delivery latency"
          value={fmtMs(m?.delivery_latency)}
          tone="text-teal-700"
          hint={`Samples: ${m?.delivery_latency?.count ?? 0}`}
        />
        <MetricTile
          label="Delivery success rate"
          value={
            m?.delivery_success_rate?.rate_pct != null
              ? `${m.delivery_success_rate.rate_pct}%`
              : "No samples"
          }
          tone="text-emerald-700"
          hint={`${m?.delivery_success_rate?.delivered ?? 0} of ${
            m?.delivery_success_rate?.total ?? 0
          } messages`}
        />
        <MetricTile
          label="Avg recovery time"
          value={fmtMs(m?.recovery_time)}
          tone="text-amber-700"
          hint={`Samples: ${m?.recovery_time?.count ?? 0}`}
        />
        <MetricTile
          label="Avg discovery time"
          value={fmtMs(m?.discovery_time)}
          tone="text-slate-900"
          hint={`Samples: ${m?.discovery_time?.count ?? 0}`}
        />
        <MetricTile
          label="Avg offline delivery"
          value={fmtMs(m?.offline_delivery_time)}
          tone="text-teal-700"
          hint={`Samples: ${m?.offline_delivery_time?.count ?? 0}`}
        />
        <MetricTile
          label="Duplicate processing"
          value={m?.duplicate_metrics?.duplicate_processed_count ?? 0}
          tone="text-slate-900"
          hint={`Suppressed duplicates: ${m?.duplicate_metrics?.duplicate_suppressed_count ?? 0}`}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">
            Message delivery latency (ms)
          </h2>
          {latencyChartData.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-400">
              Send messages to populate real delivery latency measurements.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={latencyChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      background: "#FFFFFF",
                      border: "1px solid #E2E8F0",
                      borderRadius: "10px",
                      color: "#0F172A",
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="latency" fill="#0F766E" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">
            UDP peer discovery time (ms)
          </h2>
          {discoveryChartData.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-400">
              Start peers to populate real UDP discovery timing measurements.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={discoveryChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      background: "#FFFFFF",
                      border: "1px solid #E2E8F0",
                      borderRadius: "10px",
                      color: "#0F172A",
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="ms" fill="#D97706" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
