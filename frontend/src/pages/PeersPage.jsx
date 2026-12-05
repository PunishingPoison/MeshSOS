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
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyPeer(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-[#121C27] border border-[#233347] rounded-xl p-4">
        <h1 className="text-lg font-semibold text-[#EDF2F7]">Peer process management</h1>
        <p className="text-xs text-[#94A3B8] mt-1">
          Each peer runs as an isolated OS process with its own SQLite database, local ports, and X.509 certificate identity.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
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
              className="bg-[#121C27] border border-[#233347] rounded-xl p-4 space-y-3.5 flex flex-col justify-between"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="text-base font-semibold text-[#EDF2F7]">
                    {peer.peer_id.replace("_", " ")}
                  </div>
                  <StatusBadge value={isOnline ? "ONLINE" : "OFFLINE"} />
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs bg-[#0B121B] p-3 rounded-lg border border-[#233347]">
                  <div>
                    <span className="text-[#64748B] block">Bind address</span>
                    <span className="font-mono-tabular text-[#EDF2F7]">{peer.host}</span>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">Transport security</span>
                    <span className="text-teal-300 flex items-center gap-1">
                      <Shield className="w-3 h-3" /> {peer.tls_enabled ? "TLS 1.3 mTLS" : "Plain"}
                    </span>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">TCP port</span>
                    <span className="font-mono-tabular text-[#EDF2F7]">{peer.tcp_port}</span>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">UDP port</span>
                    <span className="font-mono-tabular text-[#EDF2F7]">{peer.udp_port}</span>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">Cert identity</span>
                    <span className="font-mono-tabular text-[#EDF2F7]">
                      {peer.certificate_identity}
                    </span>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">Heartbeats sent</span>
                    <span className="font-mono-tabular text-[#EDF2F7]">{peer.heartbeats_sent}</span>
                  </div>
                </div>

                <div className="text-xs text-[#94A3B8] space-y-1">
                  <div>
                    Last activity:{" "}
                    <span className="font-mono-tabular text-[#EDF2F7]">
                      {latestSeen ? new Date(latestSeen).toLocaleTimeString() : "None"}
                    </span>
                  </div>
                  {peer.certificate_fingerprint && (
                    <div className="font-mono-tabular text-[11px] truncate text-[#64748B]">
                      Fingerprint: {peer.certificate_fingerprint.slice(0, 24)}…
                    </div>
                  )}
                </div>
              </div>

              <div className="space-y-2 pt-2 border-t border-[#233347]">
                <div className="flex gap-2">
                  <button
                    disabled={isBusy || isOnline}
                    onClick={() => runPeerAction(peer.peer_id, api.startPeer)}
                    className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg text-xs font-medium bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-white transition cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5" /> Start
                  </button>
                  <button
                    disabled={isBusy || !isOnline}
                    onClick={() => runPeerAction(peer.peer_id, api.stopPeer)}
                    className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg text-xs font-medium bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-white transition cursor-pointer"
                  >
                    <Square className="w-3.5 h-3.5" /> Stop
                  </button>
                  <button
                    disabled={isBusy}
                    onClick={() => runPeerAction(peer.peer_id, api.restartPeer)}
                    className="flex-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg text-xs font-medium bg-[#172433] hover:bg-[#1E2F42] disabled:opacity-40 text-[#EDF2F7] border border-[#233347] transition cursor-pointer"
                  >
                    <RotateCw className={`w-3.5 h-3.5 ${isBusy ? "animate-spin" : ""}`} /> Restart
                  </button>
                </div>
                <button
                  onClick={() => onSelectStation(peer.peer_id, "messaging")}
                  className="w-full py-1.5 rounded-lg text-xs font-medium text-sky-300 bg-sky-500/10 hover:bg-sky-500/20 border border-sky-500/25 transition cursor-pointer"
                >
                  Open {peer.peer_id.replace("_", " ")} inbox
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
