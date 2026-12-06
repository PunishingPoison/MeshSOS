import React, { useState } from "react";
import {
  Play,
  Square,
  RefreshCw,
  ExternalLink,
  Copy,
  Check,
  Smartphone,
  Laptop,
  CheckCircle2,
  Circle,
  Link2,
  Link2Off,
} from "lucide-react";
import { api } from "../services/api.js";
import { MetricTile, StatusBadge } from "../components/StatusBadge.jsx";

export default function OverviewPage({ snapshot, health, onRefresh, onSelectStation }) {
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [copiedPeer, setCopiedPeer] = useState(null);

  const peers = snapshot.peers || [];
  const messages = snapshot.messages || [];
  const peerMessages = snapshot.peer_messages || {};
  const links = snapshot.topology?.links || [];

  const peersMap = {};
  for (const p of peers) peersMap[p.peer_id] = p;

  const linkAC = links.find(
    (l) =>
      (l.source === "PEER_A" && l.target === "PEER_C") ||
      (l.source === "PEER_C" && l.target === "PEER_A")
  );

  const overview = snapshot.metrics?.overview || {
    total_peers: peers.length || 3,
    active_peers: peers.filter((p) => p.reachable).length,
    offline_peers: peers.filter((p) => !p.reachable).length,
    total_messages: messages.length,
    delivered_messages: messages.filter((m) => m.status === "DELIVERED").length,
    stored_messages: messages.filter((m) => m.status === "STORED").length,
    pending_queue_count: 0,
  };

  const networkHealthy = overview.active_peers >= 2;
  const networkStatusLabel =
    overview.active_peers === 0
      ? "Offline"
      : overview.active_peers === overview.total_peers
      ? "Operational"
      : "Degraded";

  const baseLanUrl = health?.dashboard_url || `http://${window.location.host}`;
  const peerCUri = `${baseLanUrl}/?peer=PEER_C`;

  const handleBulkAction = async (fn) => {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      onRefresh();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const runDemoAction = async (tag, fn) => {
    setDemoBusy(tag);
    setActionError(null);
    try {
      await fn();
      onRefresh();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setDemoBusy(null);
    }
  };

  const copyText = async (text, tag) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedPeer(tag);
      setTimeout(() => setCopiedPeer(null), 1800);
    } catch {
      // Clipboard may require HTTPS on some mobile browsers
    }
  };

  const hasDirectDelivered = messages.some(
    (m) => m.status === "DELIVERED" && Number(m.hop_count) <= 1
  );
  const hasMultiHopDelivered = messages.some(
    (m) => m.status === "DELIVERED" && Number(m.hop_count) >= 2
  );
  const hasOfflineFlushed = (snapshot.metrics?.offline_delivery_time?.count ?? 0) > 0;
  const hasRecoveredRoute = (snapshot.metrics?.recovery_time?.count ?? 0) > 0;

  return (
    <div className="space-y-6">
      {/* Command Header */}
      <section className="bg-[#121C27] border border-[#233347] rounded-xl p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="space-y-1 max-w-xl">
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-semibold tracking-tight text-[#EDF2F7]">
              Emergency overlay command
            </h1>
            <StatusBadge
              value={overview.active_peers === 0 ? "OFFLINE" : networkHealthy ? "ONLINE" : "STORED"}
              label={networkStatusLabel}
            />
          </div>
          <p className="text-sm text-[#94A3B8]">
            Control three independent peer processes, open dedicated chats on laptop and phone, and walk through live self-healing scenarios.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            disabled={busy}
            onClick={() => handleBulkAction(api.startAllPeers)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white transition cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" /> Start all peers
          </button>
          <button
            disabled={busy}
            onClick={() => handleBulkAction(api.stopAllPeers)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium bg-rose-600/90 hover:bg-rose-500 disabled:opacity-50 text-white transition cursor-pointer"
          >
            <Square className="w-3.5 h-3.5" /> Stop all
          </button>
          <button
            disabled={busy}
            onClick={() => handleBulkAction(onRefresh)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium bg-[#172433] hover:bg-[#1E2F42] text-[#EDF2F7] border border-[#233347] transition cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busy ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>
      </section>

      {actionError && (
        <div className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-500/40 text-xs text-rose-200">
          {actionError}
        </div>
      )}

      {/* Multi-Device Station Launcher: 2 Laptop Tabs + 1 Phone */}
      <section className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-1">
          <h2 className="text-sm font-semibold text-[#EDF2F7]">
            Open peer chats (two on laptop, one on phone)
          </h2>
          <span className="text-xs text-[#94A3B8]">
            Each station shows only the messages persisted in that peer&apos;s SQLite database.
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {peers.map((peer) => {
            const isMobileStation = peer.peer_id === "PEER_C";
            const stationMsgs = Array.isArray(peerMessages[peer.peer_id])
              ? peerMessages[peer.peer_id]
              : messages.filter(
                  (m) =>
                    m.sender_id === peer.peer_id ||
                    m.destination_id === peer.peer_id ||
                    (m.route_trace || []).includes(peer.peer_id)
                );
            const inboxCount = stationMsgs.filter((m) => m.destination_id === peer.peer_id).length;
            const localUrl = `/?peer=${peer.peer_id}`;

            return (
              <div
                key={peer.peer_id}
                className="bg-[#121C27] border border-[#233347] rounded-xl p-4 flex flex-col justify-between gap-4"
              >
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {isMobileStation ? (
                        <Smartphone className="w-4 h-4 text-amber-400" />
                      ) : (
                        <Laptop className="w-4 h-4 text-teal-400" />
                      )}
                      <span className="font-semibold text-sm text-[#EDF2F7]">
                        {peer.peer_id.replace("PEER_", "Peer ")}
                      </span>
                    </div>
                    <StatusBadge value={peer.reachable ? "ONLINE" : "OFFLINE"} />
                  </div>

                  <div className="text-xs text-[#94A3B8]">
                    {isMobileStation ? "Open this station on your mobile phone" : "Open in a laptop browser tab"}
                  </div>

                  <div className="grid grid-cols-3 gap-2 pt-1 text-xs">
                    <div className="bg-[#0B121B] border border-[#233347] rounded-lg px-2.5 py-1.5">
                      <div className="text-[#64748B]">TCP</div>
                      <div className="font-mono-tabular text-[#EDF2F7]">{peer.tcp_port}</div>
                    </div>
                    <div className="bg-[#0B121B] border border-[#233347] rounded-lg px-2.5 py-1.5">
                      <div className="text-[#64748B]">Inbox</div>
                      <div className="font-mono-tabular text-teal-300">{inboxCount}</div>
                    </div>
                    <div className="bg-[#0B121B] border border-[#233347] rounded-lg px-2.5 py-1.5">
                      <div className="text-[#64748B]">Queued</div>
                      <div className="font-mono-tabular text-amber-300">{peer.pending_count}</div>
                    </div>
                  </div>

                  {isMobileStation && (
                    <div className="bg-[#0B121B] border border-[#233347] rounded-lg px-2.5 py-2 flex items-center justify-between gap-2">
                      <span className="font-mono-tabular text-[11px] text-sky-300 truncate">
                        {peerCUri}
                      </span>
                      <button
                        onClick={() => copyText(peerCUri, "PEER_C")}
                        className="shrink-0 inline-flex items-center gap-1 text-[11px] text-[#94A3B8] hover:text-[#EDF2F7] cursor-pointer"
                      >
                        {copiedPeer === "PEER_C" ? (
                          <>
                            <Check className="w-3.5 h-3.5 text-teal-400" /> Copied
                          </>
                        ) : (
                          <>
                            <Copy className="w-3.5 h-3.5" /> Copy
                          </>
                        )}
                      </button>
                    </div>
                  )}
                </div>

                <div className="flex gap-2">
                  <button
                    onClick={() => onSelectStation(peer.peer_id, "messaging")}
                    className="flex-1 py-2 px-3 rounded-lg text-xs font-medium bg-[#172433] hover:bg-[#1E2F42] text-[#EDF2F7] border border-[#233347] transition cursor-pointer"
                  >
                    Open chat here
                  </button>
                  <a
                    href={localUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center gap-1 py-2 px-3 rounded-lg text-xs font-medium bg-teal-600/20 hover:bg-teal-600/30 text-teal-300 border border-teal-500/30 transition"
                  >
                    New tab <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Interactive Live Demo Guide */}
      <section className="bg-[#121C27] border border-[#233347] rounded-xl p-4 sm:p-5 space-y-3.5">
        <div>
          <h2 className="text-base font-semibold text-[#EDF2F7]">Guided live demonstration</h2>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Follow these five steps with Peer A and Peer B open on laptop tabs and Peer C open on your phone.
          </p>
        </div>

        <div className="space-y-2.5">
          {/* Step 1 */}
          <div className="p-3 rounded-xl bg-[#0B121B] border border-[#233347] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              {overview.active_peers === 3 ? (
                <CheckCircle2 className="w-4 h-4 text-teal-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="w-4 h-4 text-[#64748B] mt-0.5 shrink-0" />
              )}
              <div>
                <div className="text-sm font-medium text-[#EDF2F7]">
                  1. Start peers &amp; UDP discovery
                </div>
                <div className="text-xs text-[#94A3B8]">
                  Launch Peer A, B, and C processes and let them discover each other via UDP.
                </div>
              </div>
            </div>
            <button
              disabled={demoBusy !== null}
              onClick={() => runDemoAction("start", api.startAllPeers)}
              className="shrink-0 px-3 py-1.5 rounded-lg text-xs font-medium bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white cursor-pointer"
            >
              {demoBusy === "start" ? "Starting..." : "Start all 3"}
            </button>
          </div>

          {/* Step 2 */}
          <div className="p-3 rounded-xl bg-[#0B121B] border border-[#233347] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              {hasDirectDelivered ? (
                <CheckCircle2 className="w-4 h-4 text-teal-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="w-4 h-4 text-[#64748B] mt-0.5 shrink-0" />
              )}
              <div>
                <div className="text-sm font-medium text-[#EDF2F7]">
                  2. Direct TLS 1.3 chat (Peer A to Peer C)
                </div>
                <div className="text-xs text-[#94A3B8]">
                  In the Peer A tab, send a message to Peer C. Watch it arrive live on your phone in 1 hop (Peer B will not see it).
                </div>
              </div>
            </div>
            <button
              onClick={() => onSelectStation("PEER_A", "messaging")}
              className="shrink-0 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#172433] hover:bg-[#1E2F42] text-[#EDF2F7] border border-[#233347] cursor-pointer"
            >
              Go to Peer A chat
            </button>
          </div>

          {/* Step 3 */}
          <div className="p-3 rounded-xl bg-[#0B121B] border border-[#233347] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              {hasMultiHopDelivered ? (
                <CheckCircle2 className="w-4 h-4 text-teal-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="w-4 h-4 text-[#64748B] mt-0.5 shrink-0" />
              )}
              <div>
                <div className="text-sm font-medium text-[#EDF2F7]">
                  3. Multi-hop forwarding via Peer B
                </div>
                <div className="text-xs text-[#94A3B8]">
                  Disable the direct Peer A–C link, then send a message from Peer A to Peer C. Peer B will relay it (2 hops).
                </div>
              </div>
            </div>
            <button
              disabled={demoBusy !== null}
              onClick={() =>
                runDemoAction("link-ac", () =>
                  linkAC?.enabled === false
                    ? api.enableLink("PEER_A", "PEER_C")
                    : api.disableLink("PEER_A", "PEER_C")
                )
              }
              className={`shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border cursor-pointer ${
                linkAC?.enabled === false
                  ? "bg-teal-500/15 text-teal-300 border-teal-500/30"
                  : "bg-rose-500/15 text-rose-300 border-rose-500/30"
              }`}
            >
              {linkAC?.enabled === false ? (
                <>
                  <Link2 className="w-3.5 h-3.5" /> Enable A–C link
                </>
              ) : (
                <>
                  <Link2Off className="w-3.5 h-3.5" /> Disable A–C link
                </>
              )}
            </button>
          </div>

          {/* Step 4 */}
          <div className="p-3 rounded-xl bg-[#0B121B] border border-[#233347] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              {hasOfflineFlushed ? (
                <CheckCircle2 className="w-4 h-4 text-teal-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="w-4 h-4 text-[#64748B] mt-0.5 shrink-0" />
              )}
              <div>
                <div className="text-sm font-medium text-[#EDF2F7]">
                  4. Store-and-forward when Peer C goes offline
                </div>
                <div className="text-xs text-[#94A3B8]">
                  Stop Peer C, send a message from Peer A (see Peer B hold it in SQLite), then start Peer C again to watch automatic delivery.
                </div>
              </div>
            </div>
            <button
              disabled={demoBusy !== null}
              onClick={() =>
                runDemoAction("toggle-c", () =>
                  peersMap.PEER_C?.reachable ? api.stopPeer("PEER_C") : api.startPeer("PEER_C")
                )
              }
              className={`shrink-0 px-3 py-1.5 rounded-lg text-xs font-medium text-white cursor-pointer ${
                peersMap.PEER_C?.reachable
                  ? "bg-rose-600 hover:bg-rose-500"
                  : "bg-teal-600 hover:bg-teal-500"
              }`}
            >
              {demoBusy === "toggle-c"
                ? "Updating..."
                : peersMap.PEER_C?.reachable
                ? "Stop Peer C"
                : "Start Peer C"}
            </button>
          </div>

          {/* Step 5 */}
          <div className="p-3 rounded-xl bg-[#0B121B] border border-[#233347] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              {hasRecoveredRoute ? (
                <CheckCircle2 className="w-4 h-4 text-teal-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="w-4 h-4 text-[#64748B] mt-0.5 shrink-0" />
              )}
              <div>
                <div className="text-sm font-medium text-[#EDF2F7]">
                  5. Self-healing route recovery (Stop Peer B)
                </div>
                <div className="text-xs text-[#94A3B8]">
                  With A–C enabled, stop Peer B and wait ~6s. Peer A detects the timeout and automatically reroutes directly to Peer C.
                </div>
              </div>
            </div>
            <button
              disabled={demoBusy !== null}
              onClick={() =>
                runDemoAction("toggle-b", () =>
                  peersMap.PEER_B?.reachable ? api.stopPeer("PEER_B") : api.startPeer("PEER_B")
                )
              }
              className={`shrink-0 px-3 py-1.5 rounded-lg text-xs font-medium text-white cursor-pointer ${
                peersMap.PEER_B?.reachable
                  ? "bg-rose-600 hover:bg-rose-500"
                  : "bg-teal-600 hover:bg-teal-500"
              }`}
            >
              {demoBusy === "toggle-b"
                ? "Updating..."
                : peersMap.PEER_B?.reachable
                ? "Stop Peer B"
                : "Start Peer B"}
            </button>
          </div>
        </div>
      </section>

      {/* Core Metrics Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <MetricTile
          label="Active peers"
          value={`${overview.active_peers} / ${overview.total_peers}`}
          tone="text-teal-300"
          hint={`${overview.offline_peers} offline`}
        />
        <MetricTile
          label="Messages delivered"
          value={overview.delivered_messages}
          tone="text-teal-300"
          hint={`${overview.total_messages} unique messages sent`}
        />
        <MetricTile
          label="Held in relay storage"
          value={overview.stored_messages}
          tone={overview.stored_messages > 0 ? "text-amber-300" : "text-[#EDF2F7]"}
          hint={`${overview.pending_queue_count} active queue entries`}
        />
        <MetricTile
          label="TLS 1.3 mutual auth"
          value={`${snapshot.metrics?.security_metrics?.tls_enabled_peers ?? 0} peers`}
          tone="text-sky-300"
          hint={`Security failures: ${snapshot.metrics?.security_metrics?.security_failures ?? 0}`}
        />
      </section>
    </div>
  );
}
