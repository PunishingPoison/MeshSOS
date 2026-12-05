import React, { useState } from "react";
import { Play, Square, RotateCw, Shield } from "lucide-react";
import { api } from "../services/api.js";
import { StatusBadge } from "../components/StatusBadge.jsx";

export default function PeersPage({ snapshot, onRefresh }) {
  const [busyPeer, setBusyPeer] = useState(null);
  const [error, setError] = useState(null);

  const runPeerAction = async (peerId, actionFn) => {
    setBusyPeer(peerId);
    setError(null);
    try {
      await actionFn(peerId);
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyPeer(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
        <h2 className="text-lg font-semibold text-slate-100">Peer Process Management</h2>
        <p className="text-xs text-slate-400 mt-1">
          Each peer runs as an independent OS process with its own SQLite database, ports, and
          X.509 certificate identity.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {snapshot.peers.map((peer) => {
          const isOnline = Boolean(peer.reachable);
          const isBusy = busyPeer === peer.peer_id;
          const latestSeen =
            peer.known_peers
              ?.map((k) => k.last_seen)
              .filter(Boolean)
              .sort()
              .pop() || peer.started_at;

          return (
            <div
              key={peer.peer_id}
              className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3 flex flex-col justify-between"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="text-base font-semibold text-slate-100">{peer.peer_id}</div>
                  <StatusBadge value={isOnline ? "ONLINE" : "OFFLINE"} />
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs bg-slate-950/70 p-3 rounded-lg border border-slate-800/80">
                  <div>
                    <span className="text-slate-500 block">Bind IP</span>
                    <span className="font-mono text-slate-200">{peer.host}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">TLS Mode</span>
                    <span className="text-cyan-300 flex items-center gap-1">
                      <Shield className="w-3 h-3" /> {peer.tls_enabled ? "TLS 1.3 mTLS" : "Plain"}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">TCP Port</span>
                    <span className="font-mono text-slate-200">{peer.tcp_port}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">UDP Port</span>
                    <span className="font-mono text-slate-200">{peer.udp_port}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Cert Identity</span>
                    <span className="font-mono text-slate-200">{peer.certificate_identity}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Heartbeats Sent</span>
                    <span className="font-mono text-slate-200">{peer.heartbeats_sent}</span>
                  </div>
                </div>

                <div className="text-[11px] text-slate-400 space-y-1">
                  <div>
                    Last Activity:{" "}
                    <span className="text-slate-300">
                      {latestSeen ? new Date(latestSeen).toLocaleTimeString() : "—"}
                    </span>
                  </div>
                  {peer.certificate_fingerprint && (
                    <div className="font-mono truncate text-slate-500">
                      FP: {peer.certificate_fingerprint.slice(0, 24)}…
                    </div>
                  )}
                </div>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-800">
                <button
                  disabled={isBusy || isOnline}
                  onClick={() => runPeerAction(peer.peer_id, api.startPeer)}
                  className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg text-xs font-medium bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white transition"
                >
                  <Play className="w-3.5 h-3.5" /> Start
                </button>
                <button
                  disabled={isBusy || !isOnline}
                  onClick={() => runPeerAction(peer.peer_id, api.stopPeer)}
                  className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg text-xs font-medium bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-white transition"
                >
                  <Square className="w-3.5 h-3.5" /> Stop
                </button>
                <button
                  disabled={isBusy}
                  onClick={() => runPeerAction(peer.peer_id, api.restartPeer)}
                  className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 border border-slate-700 transition"
                >
                  <RotateCw className={`w-3.5 h-3.5 ${isBusy ? "animate-spin" : ""}`} /> Restart
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
