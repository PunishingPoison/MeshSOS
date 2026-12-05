import React, { useState } from "react";
import { Play, Square, Smartphone, ShieldCheck, RefreshCw } from "lucide-react";
import { api } from "../services/api.js";
import { StatCard, StatusBadge } from "../components/StatusBadge.jsx";

export default function OverviewPage({ snapshot, health, onRefresh }) {
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState(null);

  const overview = snapshot.metrics?.overview || {
    total_peers: snapshot.peers.length || 3,
    active_peers: snapshot.peers.filter((p) => p.reachable).length,
    offline_peers: snapshot.peers.filter((p) => !p.reachable).length,
    total_messages: snapshot.messages.length,
    delivered_messages: snapshot.messages.filter((m) => m.status === "DELIVERED").length,
    stored_messages: snapshot.messages.filter((m) => m.status === "STORED").length,
    pending_queue_count: 0,
  };

  const networkHealthy = overview.active_peers >= 2;
  const networkStatusLabel =
    overview.active_peers === 0
      ? "OFFLINE"
      : overview.active_peers === overview.total_peers
      ? "HEALTHY"
      : "DEGRADED";

  const handleBulkAction = async (fn) => {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      await onRefresh();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 bg-slate-900/70 border border-slate-800 rounded-xl p-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-lg font-semibold text-slate-100">Network Overview</h2>
            <span
              className={`px-2.5 py-0.5 text-xs font-medium rounded-full border ${
                networkHealthy
                  ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                  : "bg-rose-500/15 text-rose-400 border-rose-500/30"
              }`}
            >
              {networkStatusLabel}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Application-layer P2P emergency overlay (TLS 1.3 mTLS · UDP Discovery · SQLite Store-and-Forward)
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            disabled={busy}
            onClick={() => handleBulkAction(api.startAllPeers)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white transition"
          >
            <Play className="w-3.5 h-3.5" /> Start All Peers
          </button>
          <button
            disabled={busy}
            onClick={() => handleBulkAction(api.stopAllPeers)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-rose-600/90 hover:bg-rose-500 disabled:opacity-50 text-white transition"
          >
            <Square className="w-3.5 h-3.5" /> Stop All
          </button>
          <button
            disabled={busy}
            onClick={() => handleBulkAction(onRefresh)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busy ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>
      </div>

      {actionError && (
        <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-300">
          {actionError}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <StatCard label="Total Peers" value={overview.total_peers} subtext="Configured overlay nodes" />
        <StatCard
          label="Active Peers"
          value={overview.active_peers}
          accent="text-emerald-400"
          subtext="Reachable via control API"
        />
        <StatCard
          label="Offline Peers"
          value={overview.offline_peers}
          accent={overview.offline_peers > 0 ? "text-rose-400" : "text-slate-300"}
          subtext="Stopped or timed out"
        />
        <StatCard
          label="Pending Queue"
          value={overview.pending_queue_count}
          accent={overview.pending_queue_count > 0 ? "text-amber-300" : "text-slate-200"}
          subtext="Queued in SQLite relays"
        />
        <StatCard label="Messages Sent" value={overview.total_messages} subtext="Unique message UUIDs" />
        <StatCard
          label="Delivered"
          value={overview.delivered_messages}
          accent="text-emerald-400"
          subtext="Destination confirmed"
        />
        <StatCard
          label="Stored (Relay)"
          value={overview.stored_messages}
          accent="text-amber-300"
          subtext="Awaiting destination"
        />
        <StatCard
          label="TLS 1.3 Peers"
          value={snapshot.metrics?.security_metrics?.tls_enabled_peers ?? 0}
          accent="text-cyan-400"
          subtext="Mutual certificate auth"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-cyan-400" /> Peer Node Status
            </h3>
            <span className="text-xs text-slate-500">127.0.0.1 Overlay</span>
          </div>
          <div className="divide-y divide-slate-800">
            {snapshot.peers.map((peer) => (
              <div key={peer.peer_id} className="py-2.5 flex items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-medium text-slate-100">{peer.peer_id}</div>
                  <div className="text-xs text-slate-400">
                    TCP {peer.tcp_port} · UDP {peer.udp_port} · Pending {peer.pending_count}
                  </div>
                </div>
                <StatusBadge value={peer.reachable ? "ONLINE" : "OFFLINE"} />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Smartphone className="w-4 h-4 text-cyan-400" /> Mobile Dashboard Access
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Open this URL in your phone&apos;s browser on the same Wi-Fi network. Peer sockets remain
            isolated on <code className="text-slate-200">127.0.0.1</code> while the dashboard binds
            to <code className="text-slate-200">0.0.0.0</code>.
          </p>
          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 font-mono text-sm text-cyan-300 break-all">
            {health?.dashboard_url || `http://${window.location.host}`}
          </div>
          <div className="text-xs text-slate-500">
            Detected Laptop LAN IP: <span className="text-slate-300">{health?.lan_ip || "Detecting..."}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
