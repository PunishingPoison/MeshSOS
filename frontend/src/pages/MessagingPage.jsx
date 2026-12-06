import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Send,
  ShieldCheck,
  Repeat,
  Clock,
  ChevronDown,
  ChevronUp,
  MessageSquare,
  AlertCircle,
} from "lucide-react";
import { api } from "../services/api.js";
import { StatusBadge } from "../components/StatusBadge.jsx";

const PEER_OPTIONS = ["PEER_A", "PEER_B", "PEER_C"];

function peerDisplayName(pid) {
  return String(pid || "").replace("PEER_", "Peer ");
}

export default function MessagingPage({ snapshot, activeStation, onSelectStation, onRefresh }) {
  const selfPeer = activeStation === "ALL" ? "PEER_A" : activeStation;
  const otherPeers = useMemo(
    () => PEER_OPTIONS.filter((p) => p !== selfPeer),
    [selfPeer]
  );

  const [chatPartner, setChatPartner] = useState(() =>
    selfPeer === "PEER_C" ? "PEER_A" : "PEER_C"
  );
  const [payload, setPayload] = useState("");
  const [priority, setPriority] = useState("NORMAL");
  const [ttlSeconds, setTtlSeconds] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const threadEndRef = useRef(null);

  useEffect(() => {
    if (!otherPeers.includes(chatPartner)) {
      setChatPartner(selfPeer === "PEER_C" ? "PEER_A" : "PEER_C");
    }
  }, [selfPeer, otherPeers, chatPartner]);

  const peersById = useMemo(() => {
    const map = {};
    for (const p of snapshot.peers || []) {
      map[p.peer_id] = p;
    }
    return map;
  }, [snapshot.peers]);

  const selfDbMessages = useMemo(() => {
    const perPeer = snapshot.peer_messages?.[selfPeer];
    if (Array.isArray(perPeer)) {
      return perPeer;
    }
    return (snapshot.messages || []).filter(
      (m) =>
        m.sender_id === selfPeer ||
        m.destination_id === selfPeer ||
        (m.route_trace || []).includes(selfPeer)
    );
  }, [snapshot.peer_messages, snapshot.messages, selfPeer]);

  const chatThread = useMemo(() => {
    return selfDbMessages
      .filter(
        (m) =>
          (m.sender_id === selfPeer && m.destination_id === chatPartner) ||
          (m.sender_id === chatPartner && m.destination_id === selfPeer)
      )
      .sort((a, b) => String(a.created_at || "").localeCompare(String(b.created_at || "")));
  }, [selfDbMessages, selfPeer, chatPartner]);

  const relayedMessages = useMemo(() => {
    return selfDbMessages
      .filter((m) => m.sender_id !== selfPeer && m.destination_id !== selfPeer)
      .sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
  }, [selfDbMessages, selfPeer]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatThread.length, chatPartner, selfPeer]);

  const activeRoute = useMemo(() => {
    return (snapshot.topology?.routes || []).find(
      (r) => r.source_id === selfPeer && r.destination_id === chatPartner
    );
  }, [snapshot.topology?.routes, selfPeer, chatPartner]);

  const selfInfo = peersById[selfPeer];
  const partnerInfo = peersById[chatPartner];

  const routeHint = useMemo(() => {
    if (!selfInfo?.reachable) {
      return `${peerDisplayName(selfPeer)} is offline — start it to send or receive messages.`;
    }
    if (!partnerInfo?.reachable) {
      return `${peerDisplayName(chatPartner)} is offline — messages are held in relay storage until it reconnects.`;
    }
    if (!activeRoute) {
      return `No active route between ${peerDisplayName(selfPeer)} and ${peerDisplayName(
        chatPartner
      )} — message will queue until a link or relay recovers.`;
    }
    if (activeRoute.path.length === 2) {
      return `Direct TLS 1.3 path (${peerDisplayName(selfPeer)} to ${peerDisplayName(
        chatPartner
      )})`;
    }
    return `Multi-hop TLS 1.3 path via ${activeRoute.path
      .slice(1, -1)
      .map(peerDisplayName)
      .join(", ")} (${activeRoute.path.length - 1} hops)`;
  }, [selfInfo, partnerInfo, activeRoute, selfPeer, chatPartner]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!payload.trim() || sending) return;
    setSending(true);
    setError(null);
    try {
      const body = {
        source_id: selfPeer,
        destination_id: chatPartner,
        payload: payload.trim(),
        priority,
      };
      if (ttlSeconds.trim()) {
        body.ttl_seconds = Number(ttlSeconds);
      }
      await api.sendMessage(body);
      setPayload("");
      onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Station Identity Bar */}
      <div className="bg-white border border-slate-200/90 rounded-2xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div
            className={`w-2.5 h-2.5 rounded-full ${
              selfInfo?.reachable ? "bg-emerald-500" : "bg-rose-500"
            }`}
          />
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-base sm:text-lg font-semibold text-slate-900">
                {peerDisplayName(selfPeer)} Messenger
              </h1>
              <StatusBadge value={selfInfo?.reachable ? "ONLINE" : "OFFLINE"} />
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {activeStation === "ALL"
                ? "Command view defaults chat to Peer A. Select Peer A, B, or C in the top bar for each device."
                : `Isolated SQLite inbox & outbox for ${peerDisplayName(selfPeer)} (TCP ${
                    selfInfo?.tcp_port ?? "—"
                  })`}
            </p>
          </div>
        </div>

        {activeStation === "ALL" && onSelectStation && (
          <div className="flex items-center gap-1.5">
            {PEER_OPTIONS.map((p) => (
              <button
                key={p}
                onClick={() => onSelectStation(p, "messaging")}
                className="px-3 py-1.5 rounded-xl text-xs font-medium bg-slate-100 hover:bg-slate-200 text-slate-700 transition cursor-pointer"
              >
                Open {peerDisplayName(p)}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Main Split: Left Contacts + Relay Queue | Right Chat Window */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-4 space-y-4">
          <div className="bg-white border border-slate-200/90 rounded-2xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-3">
            <div className="text-xs font-semibold text-slate-500">Conversations</div>
            <div className="space-y-2">
              {otherPeers.map((targetId) => {
                const target = peersById[targetId];
                const isSelected = chatPartner === targetId;
                const convMsgs = selfDbMessages.filter(
                  (m) =>
                    (m.sender_id === selfPeer && m.destination_id === targetId) ||
                    (m.sender_id === targetId && m.destination_id === selfPeer)
                );
                const route = (snapshot.topology?.routes || []).find(
                  (r) => r.source_id === selfPeer && r.destination_id === targetId
                );

                return (
                  <button
                    key={targetId}
                    onClick={() => setChatPartner(targetId)}
                    className={`w-full text-left p-3 rounded-xl border transition cursor-pointer ${
                      isSelected
                        ? "bg-teal-50/70 border-teal-300 shadow-2xs"
                        : "bg-slate-50/60 border-slate-200/80 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`w-2 h-2 rounded-full ${
                            target?.reachable ? "bg-emerald-500" : "bg-rose-500"
                          }`}
                        />
                        <span className="font-semibold text-sm text-slate-900">
                          {peerDisplayName(targetId)}
                        </span>
                      </div>
                      <span className="font-mono-tabular text-[11px] px-2 py-0.5 rounded-full bg-white text-slate-600 border border-slate-200">
                        {convMsgs.length}
                      </span>
                    </div>
                    <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                      <span>{target?.reachable ? "Online" : "Offline"}</span>
                      <span className="font-mono-tabular text-teal-700 font-medium">
                        {route
                          ? route.path.length === 2
                            ? "Direct (1 hop)"
                            : `Via ${peerDisplayName(route.next_hop)} (${route.path.length - 1}h)`
                          : "Store & forward"}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Relay & Hold Queue Card */}
          <div className="bg-white border border-slate-200/90 rounded-2xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                <Repeat className="w-3.5 h-3.5 text-amber-600" />
                {peerDisplayName(selfPeer)} relay &amp; hold queue
              </div>
              <span className="font-mono-tabular text-xs font-semibold text-amber-700">
                {relayedMessages.length}
              </span>
            </div>

            {relayedMessages.length === 0 ? (
              <p className="text-xs text-slate-400 leading-relaxed">
                No relayed packets on {peerDisplayName(selfPeer)}. Disable a direct link or stop a destination to observe store-and-forward relaying here.
              </p>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {relayedMessages.map((msg) => (
                  <div
                    key={msg.message_id}
                    className={`p-2.5 rounded-xl border space-y-1 text-xs ${
                      msg.status === "STORED"
                        ? "bg-amber-50/70 border-amber-200"
                        : "bg-slate-50 border-slate-200"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-900">
                        {peerDisplayName(msg.sender_id)} to {peerDisplayName(msg.destination_id)}
                      </span>
                      <StatusBadge value={msg.status} />
                    </div>
                    <div className="text-slate-600 truncate">{msg.payload}</div>
                    {msg.status === "STORED" && (
                      <div className="text-[11px] text-amber-800 flex items-center gap-1">
                        <Clock className="w-3 h-3" /> Held in SQLite until{" "}
                        {peerDisplayName(msg.destination_id)} reconnects
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Dedicated Chat Window */}
        <div className="lg:col-span-8 bg-white border border-slate-200/90 rounded-2xl shadow-[0_1px_2px_rgba(15,23,42,0.03)] flex flex-col min-h-[490px] max-h-[680px] overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 bg-white">
            <div>
              <div className="flex items-center gap-2.5">
                <span className="font-semibold text-sm text-slate-900">
                  Chat with {peerDisplayName(chatPartner)}
                </span>
                <StatusBadge value={partnerInfo?.reachable ? "ONLINE" : "OFFLINE"} />
              </div>
              <div className="text-xs text-slate-500 mt-0.5 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                <span>{routeHint}</span>
              </div>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3 bg-[#F1F5F9]/75">
            {chatThread.length === 0 ? (
              <div className="h-full min-h-[260px] flex flex-col items-center justify-center text-center px-4 space-y-2">
                <div className="w-11 h-11 rounded-2xl bg-white border border-slate-200 flex items-center justify-center">
                  <MessageSquare className="w-5 h-5 text-slate-400" />
                </div>
                <div className="text-sm font-semibold text-slate-800">
                  No messages with {peerDisplayName(chatPartner)} yet
                </div>
                <p className="text-xs text-slate-500 max-w-sm leading-relaxed">
                  Send a message below from {peerDisplayName(selfPeer)} to{" "}
                  {peerDisplayName(chatPartner)}. It travels encrypted over TLS 1.3 and appears live on both stations.
                </p>
              </div>
            ) : (
              chatThread.map((msg) => {
                const isMine = msg.sender_id === selfPeer;
                const isOpen = expandedId === msg.message_id;

                return (
                  <div
                    key={msg.message_id}
                    className={`flex flex-col ${isMine ? "items-end" : "items-start"}`}
                  >
                    <div
                      className={`max-w-[85%] sm:max-w-[75%] rounded-2xl px-4 py-3 border space-y-1.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] ${
                        isMine
                          ? "bg-[#0F766E] text-white border-[#0F766E] rounded-br-sm"
                          : "bg-white text-slate-900 border-slate-200 rounded-bl-sm"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3 text-[11px]">
                        <span className={`font-semibold ${isMine ? "text-teal-50" : "text-slate-700"}`}>
                          {isMine ? "You" : peerDisplayName(msg.sender_id)}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {msg.priority === "HIGH" && (
                            <span
                              className={`px-1.5 py-0.5 rounded-full text-[10px] font-semibold ${
                                isMine
                                  ? "bg-amber-400/25 text-amber-100"
                                  : "bg-amber-50 text-amber-800 border border-amber-200"
                              }`}
                            >
                              SOS High
                            </span>
                          )}
                          <span
                            className={`font-mono-tabular ${
                              isMine ? "text-teal-100/80" : "text-slate-400"
                            }`}
                          >
                            {new Date(msg.created_at).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                              second: "2-digit",
                            })}
                          </span>
                        </div>
                      </div>

                      <p
                        className={`text-sm leading-relaxed break-words ${
                          isMine ? "text-white" : "text-slate-800"
                        }`}
                      >
                        {msg.payload}
                      </p>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px]">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {isMine ? (
                            <span className="px-2 py-0.5 rounded-full bg-white/15 text-white font-medium">
                              {msg.status === "DELIVERED"
                                ? "Delivered"
                                : msg.status === "STORED"
                                ? "Held in relay"
                                : msg.status}
                            </span>
                          ) : (
                            <StatusBadge value={msg.status} />
                          )}
                          <span
                            className={`font-mono-tabular ${
                              isMine ? "text-teal-100/90" : "text-slate-500"
                            }`}
                          >
                            {msg.hop_count <= 1 ? "Direct" : `${msg.hop_count} hops`}
                          </span>
                          {msg.latency_ms != null && (
                            <span
                              className={`font-mono-tabular font-medium ${
                                isMine ? "text-teal-100" : "text-teal-700"
                              }`}
                            >
                              {msg.latency_ms} ms
                            </span>
                          )}
                        </div>

                        <button
                          type="button"
                          onClick={() => setExpandedId(isOpen ? null : msg.message_id)}
                          className={`inline-flex items-center gap-0.5 cursor-pointer ${
                            isMine
                              ? "text-teal-100 hover:text-white"
                              : "text-slate-400 hover:text-slate-700"
                          }`}
                        >
                          {isOpen ? (
                            <ChevronUp className="w-3 h-3" />
                          ) : (
                            <ChevronDown className="w-3 h-3" />
                          )}
                          Trace
                        </button>
                      </div>

                      {msg.route_trace?.length > 0 && (
                        <div
                          className={`text-[11px] font-mono-tabular ${
                            isMine ? "text-teal-100/90" : "text-slate-500"
                          }`}
                        >
                          Path: {msg.route_trace.map(peerDisplayName).join(" / ")}
                        </div>
                      )}

                      {isOpen && (
                        <div
                          className={`pt-2 mt-1 border-t space-y-1 text-[11px] font-mono-tabular ${
                            isMine
                              ? "border-white/20 text-teal-50"
                              : "border-slate-200 text-slate-500"
                          }`}
                        >
                          <div className="break-all">ID: {msg.message_id}</div>
                          <div className="break-all">SHA-256: {msg.checksum}</div>
                          {msg.last_error && (
                            <div className={isMine ? "text-rose-200" : "text-rose-600"}>
                              Error: {msg.last_error}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })
            )}
            <div ref={threadEndRef} />
          </div>

          <form onSubmit={handleSend} className="p-3.5 border-t border-slate-200 bg-white space-y-2.5">
            {error && (
              <div className="flex items-center gap-1.5 text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5">
                <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setPriority("NORMAL")}
                  className={`px-3 py-1 rounded-full border font-medium transition cursor-pointer ${
                    priority === "NORMAL"
                      ? "bg-slate-900 text-white border-slate-900"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  Normal
                </button>
                <button
                  type="button"
                  onClick={() => setPriority("HIGH")}
                  className={`px-3 py-1 rounded-full border font-medium transition cursor-pointer ${
                    priority === "HIGH"
                      ? "bg-amber-600 text-white border-amber-600"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  SOS High priority
                </button>
              </div>

              <select
                value={ttlSeconds}
                onChange={(e) => setTtlSeconds(e.target.value)}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1 text-xs text-slate-600"
              >
                <option value="">No expiry</option>
                <option value="30">Expire in 30s</option>
                <option value="120">Expire in 2m</option>
              </select>
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                placeholder={`Message ${peerDisplayName(chatPartner)} from ${peerDisplayName(
                  selfPeer
                )}...`}
                value={payload}
                onChange={(e) => setPayload(e.target.value)}
                className="flex-1 bg-slate-50 border border-slate-200 focus:border-teal-600 focus:bg-white focus:outline-none rounded-xl px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition"
              />
              <button
                type="submit"
                disabled={sending || !payload.trim()}
                className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-xl text-sm font-semibold bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white transition cursor-pointer shrink-0"
              >
                <Send className="w-4 h-4" />
                {sending ? "Sending..." : "Send"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
