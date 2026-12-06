import React, { useState } from "react";
import { Play, Square, RotateCw, Shield } from "lucide-react";
import { api } from "../services/api.js";
import { StatusBadge } from "../components/StatusBadge.jsx";

export default function PeersPage({ snapshot, onRefresh, onSelectStation }) {
  const [busyPeer, setBusyPeer] = useState(null);
  const [error, setError] = useState(null);

  const runPeerAction = async (peerId, actionFn) => {
    setBusyPeer(peerId);
    setError(null);
    try {
      await actionFn(peerId);
      onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyPeer(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <h1 className="text-lg font-semibold text-slate-900">Peer process management</h1>
        <p className="text-xs text-slate-500 mt-1">
          Each peer runs as an isolated OS process with its own SQLite database, local ports, and X.509 certificate identity.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {(snapshot.peers || []).map((peer) => {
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
              className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-3.5 flex flex-col justify-between"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="text-base font-semibold text-slate-900">
                    {peer.peer_id.replace("PEER_", "Peer ")}
                  </div>
                  <StatusBadge value={isOnline ? "ONLINE" : "OFFLINE"} />
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 p-3 rounded-xl border border-slate-200/80">
                  <div>
                    <span className="text-slate-400 block">Bind address</span>
                    <span className="font-mono-tabular font-medium text-slate-800">{peer.host}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Transport security</span>
                    <span className="text-teal-700 font-medium flex items-center gap-1">
                      <Shield className="w-3 h-3" /> {peer.tls_enabled ? "TLS 1.3 mTLS" : "Plain"}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">TCP port</span>
                    <span className="font-mono-tabular font-medium text-slate-800">
                      {peer.tcp_port}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">UDP port</span>
                    <span className="font-mono-tabular font-medium text-slate-800">
                      {peer.udp_port}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Cert identity</span>
                    <span className="font-mono-tabular font-medium text-slate-800">
                      {peer.certificate_identity}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Heartbeats sent</span>
                    <span className="font-mono-tabular font-medium text-slate-800">
                      {peer.heartbeats_sent}
                    </span>
                  </div>
                </div>

                <div className="text-xs text-slate-500 space-y-1">
                  <div>
                    Last activity:{" "}
                    <span className="font-mono-tabular text-slate-800">
                      {latestSeen ? new Date(latestSeen).toLocaleTimeString() : "None"}
                    </span>
                  </div>
                  {peer.certificate_fingerprint && (
                    <div className="font-mono-tabular text-[11px] truncate text-slate-400">
                      Fingerprint: {peer.certificate_fingerprint.slice(0, 24)}…
                    </div>
                  )}
                </div>
              </div>

              <div className="space-y-2 pt-3 border-t border-slate-100">
                <div className="flex gap-2">
                  <button
                    disabled={isBusy || isOnline}
                    onClick={() => runPeerAction(peer.peer_id, api.startPeer)}
                    className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-xl text-xs font-semibold bg-teal-700 hover:bg-teal-800 disabled:opacity-40 text-white transition cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5" /> Start
                  </button>
                  <button
                    disabled={isBusy || !isOnline}
                    onClick={() => runPeerAction(peer.peer_id, api.stopPeer)}
                    className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-xl text-xs font-semibold bg-rose-50 hover:bg-rose-100 disabled:opacity-40 text-rose-700 border border-rose-200 transition cursor-pointer"
                  >
                    <Square className="w-3.5 h-3.5" /> Stop
                  </button>
                  <button
                    disabled={isBusy}
                    onClick={() => runPeerAction(peer.peer_id, api.restartPeer)}
                    className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-xl text-xs font-semibold bg-slate-100 hover:bg-slate-200 disabled:opacity-40 text-slate-800 transition cursor-pointer"
                  >
                    <RotateCw className={`w-3.5 h-3.5 ${isBusy ? "animate-spin" : ""}`} /> Restart
                  </button>
                </div>
                <button
                  onClick={() => onSelectStation(peer.peer_id, "messaging")}
                  className="w-full py-2 rounded-xl text-xs font-semibold text-teal-800 bg-teal-50 hover:bg-teal-100 border border-teal-200 transition cursor-pointer"
                >
                  Open {peer.peer_id.replace("PEER_", "Peer ")} chat
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
