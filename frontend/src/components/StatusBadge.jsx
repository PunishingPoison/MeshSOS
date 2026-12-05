import React from "react";

const STATUS_STYLES = {
  ONLINE: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  OFFLINE: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  UNKNOWN: "bg-slate-700/40 text-slate-300 border-slate-600/40",
  DELIVERED: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  STORED: "bg-amber-500/15 text-amber-300 border-amber-500/35",
  FORWARDED: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  SENT: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  CREATED: "bg-slate-700/40 text-slate-300 border-slate-600/40",
  EXPIRED: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  FAILED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  HIGH: "bg-amber-500/20 text-amber-200 border-amber-500/40",
  NORMAL: "bg-slate-800 text-slate-300 border-slate-700",
  INBOX: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  OUTBOX: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  RELAY: "bg-amber-500/15 text-amber-300 border-amber-500/30",
};

const LABELS = {
  ONLINE: "Online",
  OFFLINE: "Offline",
  UNKNOWN: "Unknown",
  DELIVERED: "Delivered",
  STORED: "Stored in relay",
  FORWARDED: "Forwarded",
  SENT: "Sent",
  CREATED: "Created",
  EXPIRED: "Expired",
  FAILED: "Failed",
  HIGH: "High priority",
  NORMAL: "Normal",
  INBOX: "Received",
  OUTBOX: "Sent",
  RELAY: "Relayed",
};

export function StatusBadge({ value, label }) {
  const key = String(value || "UNKNOWN").toUpperCase();
  const cls = STATUS_STYLES[key] || STATUS_STYLES.UNKNOWN;
  const text = label || LABELS[key] || String(value);
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium border ${cls}`}
    >
      {text}
    </span>
  );
}

export function MetricTile({ label, value, hint, tone = "text-[#EDF2F7]" }) {
  return (
    <div className="bg-[#121C27] border border-[#233347] rounded-xl px-4 py-3.5">
      <div className="text-xs font-medium text-[#94A3B8]">{label}</div>
      <div className={`mt-1 text-2xl font-semibold tabular-nums ${tone}`}>{value}</div>
      {hint ? <div className="mt-1 text-xs text-[#64748B]">{hint}</div> : null}
    </div>
  );
}
