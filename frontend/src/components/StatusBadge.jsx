import React from "react";

const STATUS_STYLES = {
  ONLINE: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  OFFLINE: "bg-rose-500/15 text-rose-400 border-rose-500/30",
  UNKNOWN: "bg-slate-500/15 text-slate-400 border-slate-500/30",
  DELIVERED: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  STORED: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  FORWARDED: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  SENT: "bg-blue-500/15 text-blue-300 border-blue-500/30",
  CREATED: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  EXPIRED: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  FAILED: "bg-rose-500/15 text-rose-400 border-rose-500/30",
  HIGH: "bg-rose-500/20 text-rose-300 border-rose-500/40",
  NORMAL: "bg-slate-700/40 text-slate-300 border-slate-600/50",
};

export function StatusBadge({ value }) {
  const key = String(value || "UNKNOWN").toUpperCase();
  const cls = STATUS_STYLES[key] || STATUS_STYLES.UNKNOWN;
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${cls}`}
    >
      {key}
    </span>
  );
}

export function StatCard({ label, value, subtext, accent = "text-slate-100" }) {
  return (
    <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
      <div className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`mt-1.5 text-2xl font-semibold ${accent}`}>{value}</div>
      {subtext ? <div className="mt-1 text-xs text-slate-500">{subtext}</div> : null}
    </div>
  );
}
