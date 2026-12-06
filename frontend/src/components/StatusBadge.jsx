import React from "react";

const STATUS_STYLES = {
  ONLINE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  OFFLINE: "bg-rose-50 text-rose-700 border-rose-200",
  UNKNOWN: "bg-slate-100 text-slate-600 border-slate-200",
  DELIVERED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  STORED: "bg-amber-50 text-amber-800 border-amber-200",
  FORWARDED: "bg-sky-50 text-sky-700 border-sky-200",
  SENT: "bg-sky-50 text-sky-700 border-sky-200",
  CREATED: "bg-slate-100 text-slate-600 border-slate-200",
  EXPIRED: "bg-orange-50 text-orange-700 border-orange-200",
  FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  HIGH: "bg-amber-50 text-amber-800 border-amber-300",
  NORMAL: "bg-slate-100 text-slate-600 border-slate-200",
  INBOX: "bg-teal-50 text-teal-700 border-teal-200",
  OUTBOX: "bg-sky-50 text-sky-700 border-sky-200",
  RELAY: "bg-amber-50 text-amber-800 border-amber-200",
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
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}
    >
      {text}
    </span>
  );
}

export function MetricTile({ label, value, hint, tone = "text-[#0F172A]" }) {
  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl px-4 py-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className={`mt-1.5 text-2xl font-semibold tracking-tight tabular-nums ${tone}`}>
        {value}
      </div>
      {hint ? <div className="mt-1 text-xs text-slate-400">{hint}</div> : null}
    </div>
  );
}
