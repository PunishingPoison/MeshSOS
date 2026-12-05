import React, { useEffect, useMemo, useState } from "react";
import { Send, ChevronDown, ChevronUp, Inbox, ArrowUpRight, Repeat } from "lucide-react";
import { api } from "../services/api.js";
import { StatusBadge } from "../components/StatusBadge.jsx";

const PEER_OPTIONS = ["PEER_A", "PEER_B", "PEER_C"];

function classifyRole(msg, stationPeer) {
  if (stationPeer === "ALL") return null;
  if (msg.destination_id === stationPeer) return "INBOX";
  if (msg.sender_id === stationPeer) return "OUTBOX";
  return "RELAY";
}

export default function MessagingPage({ snapshot, activeStation, onRefresh }) {
  const isSingleStation = activeStation !== "ALL";
  const [sourceId, setSourceId] = useState(isSingleStation ? activeStation : "PEER_A");
  const [destinationId, setDestinationId] = useState(
    activeStation === "PEER_C" ? "PEER_A" : "PEER_C"
  );
  const [payload, setPayload] = useState("");
  const [priority, setPriority] = useState("NORMAL");
  const [ttlSeconds, setTtlSeconds] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [lastSent, setLastSent] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const [roleFilter, setRoleFilter] = useState("ALL");

  useEffect(() => {
    if (isSingleStation) {
      setSourceId(activeStation);
      if (destinationId === activeStation) {
        setDestinationId(activeStation === "PEER_C" ? "PEER_A" : "PEER_C");
      }
      setRoleFilter("ALL");
    }
  }, [activeStation, isSingleStation]);

  const activePeerInfo = useMemo(
    () => (snapshot.peers || []).find((p) => p.peer_id === activeStation) || null,
    [snapshot.peers, activeStation]
  );

  // Use each peer's own SQLite ledger when a specific station is open
  const rawStationMessages = useMemo(() => {
    let list;
    if (!isSingleStation) {
      list = snapshot.messages || [];
    } else {
      const perPeer = snapshot.peer_messages?.[activeStation];
      if (Array.isArray(perPeer)) {
        list = perPeer;
      } else {
        list = (snapshot.messages || []).filter(
          (m) =>
            m.sender_id === activeStation ||
            m.destination_id === activeStation ||
            (m.route_trace || []).includes(activeStation)
        );
      }
    }
    return [...list].sort((a, b) =>
      String(b.created_at || "").localeCompare(String(a.created_at || ""))
    );
  }, [isSingleStation, activeStation, snapshot.messages, snapshot.peer_messages]);

  const filteredMessages = useMemo(() => {
    if (!isSingleStation || roleFilter === "ALL") return rawStationMessages;
    return rawStationMessages.filter((m) => classifyRole(m, activeStation) === roleFilter);
  }, [rawStationMessages, isSingleStation, roleFilter, activeStation]);

  const counts = useMemo(() => {
    if (!isSingleStation) return {};
    return {
      ALL: rawStationMessages.length,
      INBOX: rawStationMessages.filter((m) => m.destination_id === activeStation).length,
      OUTBOX: rawStationMessages.filter((m) => m.sender_id === activeStation).length,
      RELAY: rawStationMessages.filter(
        (m) => m.sender_id !== activeStation && m.destination_id !== activeStation
      ).length,
    };
  }, [rawStationMessages, isSingleStation, activeStation]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!payload.trim()) return;
    setSending(true);
    setError(null);
    try {
      const body = {
        source_id: isSingleStation ? activeStation : sourceId,
        destination_id: destinationId,
        payload: payload.trim(),
        priority,
      };
      if (ttlSeconds.trim()) {
        body.ttl_seconds = Number(ttlSeconds);
      }
      const res = await api.sendMessage(body);
      setLastSent(res);
      setPayload("");
      onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  const destinationChoices = PEER_OPTIONS.filter(
    (p) => p !== (isSingleStation ? activeStation : sourceId)
  );

  return (
    <div className="space-y-5">
      {/* Station Banner when viewing Peer A / B / C */}
      {isSingleStation && (
        <div className="bg-[#121C27] border border-[#233347] rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-lg font-semibold text-[#EDF2F7]">
                {activeStation.replace("_", " ")} station
              </h1>
              <StatusBadge value={activePeerInfo?.reachable ? "ONLINE" : "OFFLINE"} />
            </div>
            <p className="text-xs text-[#94A3B8] mt-1">
              Showing messages stored in {activeStation}&apos;s own SQLite database (inbox, sent dispatches, and relayed packets).
            </p>
          </div>
          {activePeerInfo && (
            <div className="flex items-center gap-3 text-xs font-mono-tabular text-[#94A3B8]">
              <span>TCP {activePeerInfo.tcp_port}</span>
              <span>UDP {activePeerInfo.udp_port}</span>
              <span className="text-amber-300">Pending {activePeerInfo.pending_count}</span>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left: Dispatch Composer */}
        <section className="lg:col-span-5 bg-[#121C27] border border-[#233347] rounded-xl p-4 sm:p-5 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-[#EDF2F7]">
              {isSingleStation ? `Dispatch from ${activeStation.replace("_", " ")}` : "Dispatch message"}
            </h2>
            <p className="text-xs text-[#94A3B8] mt-1">
              Messages enter the source peer&apos;s TLS 1.3 socket engine and route over the active Dijkstra path.
            </p>
          </div>

          <form onSubmit={handleSend} className="space-y-3.5">
            {!isSingleStation && (
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">
                  Source peer
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {PEER_OPTIONS.map((p) => (
                    <button
                      type="button"
                      key={p}
                      onClick={() => {
                        setSourceId(p);
                        if (destinationId === p) {
                          setDestinationId(p === "PEER_C" ? "PEER_A" : "PEER_C");
                        }
                      }}
                      className={`py-2 rounded-lg text-xs font-medium border transition cursor-pointer ${
                        sourceId === p
                          ? "bg-teal-600/20 text-teal-300 border-teal-500/40"
                          : "bg-[#0B121B] text-[#94A3B8] border-[#233347] hover:text-[#EDF2F7]"
                      }`}
                    >
                      {p.replace("_", " ")}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">
                Destination peer
              </label>
              <div className="grid grid-cols-2 gap-2">
                {destinationChoices.map((p) => (
                  <button
                    type="button"
                    key={p}
                    onClick={() => setDestinationId(p)}
                    className={`py-2 rounded-lg text-xs font-medium border transition cursor-pointer ${
                      destinationId === p
                        ? "bg-sky-500/20 text-sky-300 border-sky-500/40"
                        : "bg-[#0B121B] text-[#94A3B8] border-[#233347] hover:text-[#EDF2F7]"
                    }`}
                  >
                    {p.replace("_", " ")}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">Priority</label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="w-full bg-[#0B121B] border border-[#233347] rounded-lg px-3 py-2 text-sm text-[#EDF2F7]"
                >
                  <option value="NORMAL">Normal</option>
                  <option value="HIGH">High priority</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">
                  Expiry TTL (sec)
                </label>
                <input
                  type="number"
                  min="1"
                  placeholder="Optional"
                  value={ttlSeconds}
                  onChange={(e) => setTtlSeconds(e.target.value)}
                  className="w-full bg-[#0B121B] border border-[#233347] rounded-lg px-3 py-2 text-sm text-[#EDF2F7] placeholder:text-[#64748B]"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">
                Emergency message
              </label>
              <textarea
                rows={3}
                placeholder="Type location, medical status, or dispatch instructions..."
                value={payload}
                onChange={(e) => setPayload(e.target.value)}
                className="w-full bg-[#0B121B] border border-[#233347] rounded-lg px-3 py-2.5 text-sm text-[#EDF2F7] placeholder:text-[#64748B] resize-none"
              />
            </div>

            <button
              type="submit"
              disabled={sending || !payload.trim()}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white transition cursor-pointer"
            >
              <Send className="w-4 h-4" />
              {sending ? "Transmitting..." : "Send message"}
            </button>
          </form>

          {error && (
            <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
              {error}
            </div>
          )}

          {lastSent && (
            <div className="p-3 rounded-lg bg-[#0B121B] border border-[#233347] text-xs flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono-tabular text-[#94A3B8] truncate">
                {lastSent.message_id}
              </span>
              <StatusBadge value={lastSent.status} />
            </div>
          )}
        </section>

        {/* Right: Station Inbox / Outbox / Network Ledger */}
        <section className="lg:col-span-7 bg-[#121C27] border border-[#233347] rounded-xl p-4 sm:p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[#EDF2F7]">
                {isSingleStation
                  ? `${activeStation.replace("_", " ")} message log`
                  : "Network message ledger"}
              </h2>
              <p className="text-xs text-[#94A3B8]">
                {filteredMessages.length} {filteredMessages.length === 1 ? "message" : "messages"}
              </p>
            </div>

            {isSingleStation && (
              <div className="flex flex-wrap gap-1.5">
                {[
                  { id: "ALL", label: `All (${counts.ALL ?? 0})` },
                  { id: "INBOX", label: `Inbox (${counts.INBOX ?? 0})` },
                  { id: "OUTBOX", label: `Sent (${counts.OUTBOX ?? 0})` },
                  { id: "RELAY", label: `Relayed (${counts.RELAY ?? 0})` },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    onClick={() => setRoleFilter(tab.id)}
                    className={`px-2.5 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                      roleFilter === tab.id
                        ? "bg-teal-600 text-white"
                        : "bg-[#0B121B] text-[#94A3B8] border border-[#233347] hover:text-[#EDF2F7]"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {filteredMessages.length === 0 ? (
            <div className="py-12 px-4 text-center rounded-xl bg-[#0B121B] border border-dashed border-[#233347] space-y-2">
              <Inbox className="w-6 h-6 text-[#64748B] mx-auto" />
              <div className="text-sm font-medium text-[#EDF2F7]">
                {isSingleStation
                  ? `No messages stored on ${activeStation.replace("_", " ")} yet`
                  : "No dispatches recorded yet"}
              </div>
              <p className="text-xs text-[#94A3B8] max-w-sm mx-auto">
                {isSingleStation
                  ? `Send a message from another peer to ${activeStation.replace("_", " ")} or dispatch one using the composer.`
                  : "Send an emergency dispatch from any peer to watch direct, multi-hop, or store-and-forward delivery."}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredMessages.map((msg) => {
                const isOpen = expandedId === msg.message_id;
                const role = classifyRole(msg, activeStation);

                return (
                  <div
                    key={msg.message_id}
                    className="rounded-xl bg-[#0B121B] border border-[#233347] p-3.5 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        {role === "INBOX" && <Inbox className="w-3.5 h-3.5 text-teal-400" />}
                        {role === "OUTBOX" && <ArrowUpRight className="w-3.5 h-3.5 text-sky-400" />}
                        {role === "RELAY" && <Repeat className="w-3.5 h-3.5 text-amber-400" />}
                        <span className="text-xs font-semibold text-[#EDF2F7]">
                          {msg.sender_id.replace("_", " ")} to {msg.destination_id.replace("_", " ")}
                        </span>
                        {role && <StatusBadge value={role} />}
                        <StatusBadge value={msg.status} />
                        {msg.priority === "HIGH" && <StatusBadge value="HIGH" />}
                      </div>

                      <button
                        onClick={() => setExpandedId(isOpen ? null : msg.message_id)}
                        className="text-xs text-[#94A3B8] hover:text-[#EDF2F7] inline-flex items-center gap-1 cursor-pointer"
                      >
                        {isOpen ? (
                          <ChevronUp className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronDown className="w-3.5 h-3.5" />
                        )}
                        Inspect
                      </button>
                    </div>

                    <p className="text-sm text-[#EDF2F7] leading-relaxed break-words">
                      {msg.payload}
                    </p>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#94A3B8]">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono-tabular">Hops: {msg.hop_count}</span>
                        {msg.latency_ms != null && (
                          <span className="font-mono-tabular text-teal-300">
                            {msg.latency_ms} ms
                          </span>
                        )}
                        {msg.route_trace?.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1">
                            {msg.route_trace.map((hop, idx) => (
                              <span
                                key={`${hop}-${idx}`}
                                className="px-1.5 py-0.5 rounded bg-[#172433] border border-[#233347] text-[11px] font-mono-tabular text-sky-300"
                              >
                                {hop.replace("PEER_", "")}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      {!isSingleStation && msg.observed_on?.length > 0 && (
                        <div className="flex items-center gap-1 text-[11px]">
                          <span className="text-[#64748B]">Stored on:</span>
                          {msg.observed_on.map((p) => (
                            <span
                              key={p}
                              className="px-1.5 py-0.5 rounded bg-[#121C27] border border-[#233347] text-[#EDF2F7]"
                            >
                              {p.replace("PEER_", "")}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {isOpen && (
                      <div className="pt-2.5 border-t border-[#233347] space-y-1.5 text-xs">
                        <div className="font-mono-tabular text-[#94A3B8] break-all">
                          Message ID: {msg.message_id}
                        </div>
                        <div className="font-mono-tabular text-[#64748B] break-all">
                          SHA-256: {msg.checksum}
                        </div>
                        {msg.last_error && (
                          <div className="text-rose-300">Error: {msg.last_error}</div>
                        )}
                        <div className="space-y-1 pt-1">
                          {(msg.events || []).map((ev) => (
                            <div
                              key={ev.event_id}
                              className="flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8]"
                            >
                              <span className="font-mono-tabular text-[#64748B]">
                                {new Date(ev.event_timestamp).toLocaleTimeString()}
                              </span>
                              <span className="text-sky-300 font-medium">{ev.peer_id}</span>
                              <span className="font-mono-tabular text-[#EDF2F7]">
                                {ev.event_type}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
