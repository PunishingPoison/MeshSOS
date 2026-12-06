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
  // When in Command ("ALL") mode, default chat identity to PEER_A so user still has a working chat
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

  // Authoritative messages stored in selfPeer's own SQLite DB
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

  // Direct/multi-hop 1:1 chat messages between selfPeer and chatPartner
  const chatThread = useMemo(() => {
    return selfDbMessages
      .filter(
        (m) =>
          (m.sender_id === selfPeer && m.destination_id === chatPartner) ||
          (m.sender_id === chatPartner && m.destination_id === selfPeer)
      )
      .sort((a, b) => String(a.created_at || "").localeCompare(String(b.created_at || "")));
  }, [selfDbMessages, selfPeer, chatPartner]);

  // Messages relayed or held in store-and-forward by selfPeer for OTHER peers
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
      return `${peerDisplayName(chatPartner)} is offline — messages will be held in relay storage and delivered automatically when it reconnects.`;
    }
    if (!activeRoute) {
      return `No active route between ${peerDisplayName(selfPeer)} and ${peerDisplayName(
        chatPartner
      )} — message will queue until a link or relay recovers.`;
    }
    if (activeRoute.path.length === 2) {
      return `Direct encrypted route (${peerDisplayName(selfPeer)} to ${peerDisplayName(
        chatPartner
      )})`;
    }
    return `Multi-hop route via ${activeRoute.path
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
      {/* Station Identity & Quick Switcher */}
      <div className="bg-[#121C27] border border-[#233347] rounded-xl p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div
            className={`w-2.5 h-2.5 rounded-full ${
              selfInfo?.reachable ? "bg-teal-400" : "bg-rose-400"
            }`}
          />
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base sm:text-lg font-semibold text-[#EDF2F7]">
                {peerDisplayName(selfPeer)} Messenger
              </h1>
              <StatusBadge value={selfInfo?.reachable ? "ONLINE" : "OFFLINE"} />
            </div>
            <p className="text-xs text-[#94A3B8]">
              {activeStation === "ALL"
                ? "Command mode defaults chat to Peer A. Switch to Peer A, B, or C in the top bar for each device."
                : `Live SQLite inbox & outbox for ${peerDisplayName(selfPeer)} (TCP ${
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
                className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-[#0B121B] hover:bg-[#172433] text-[#EDF2F7] border border-[#233347] transition cursor-pointer"
              >
                Open {peerDisplayName(p)}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Main Split: Left Contacts + Relay Queue | Right Live Chat Window */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        {/* Left Sidebar: Contacts + Relay Box */}
        <div className="lg:col-span-4 space-y-4">
          <div className="bg-[#121C27] border border-[#233347] rounded-xl p-3.5 space-y-2.5">
            <div className="text-xs font-semibold text-[#94A3B8]">Direct &amp; multi-hop chats</div>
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
                        ? "bg-[#172433] border-teal-500/50"
                        : "bg-[#0B121B] border-[#233347] hover:border-[#344963]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`w-2 h-2 rounded-full ${
                            target?.reachable ? "bg-teal-400" : "bg-rose-400"
                          }`}
                        />
                        <span className="font-semibold text-sm text-[#EDF2F7]">
                          {peerDisplayName(targetId)}
                        </span>
                      </div>
                      <span className="font-mono-tabular text-[11px] px-2 py-0.5 rounded-full bg-[#121C27] text-[#94A3B8] border border-[#233347]">
                        {convMsgs.length}
                      </span>
                    </div>
                    <div className="mt-1.5 flex items-center justify-between text-[11px] text-[#94A3B8]">
                      <span>{target?.reachable ? "Online" : "Offline"}</span>
                      <span className="font-mono-tabular text-sky-300">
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

          {/* Relay / Store-and-Forward Queue Card */}
          <div className="bg-[#121C27] border border-[#233347] rounded-xl p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <div className="text-xs font-semibold text-[#EDF2F7] flex items-center gap-1.5">
                <Repeat className="w-3.5 h-3.5 text-amber-400" />
                {peerDisplayName(selfPeer)} relay &amp; hold queue
              </div>
              <span className="font-mono-tabular text-[11px] text-amber-300">
                {relayedMessages.length}
              </span>
            </div>

            {relayedMessages.length === 0 ? (
              <p className="text-xs text-[#64748B] leading-relaxed">
                No relayed packets on {peerDisplayName(selfPeer)}. Disable a direct link or stop a destination to see store-and-forward relaying here.
              </p>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {relayedMessages.map((msg) => (
                  <div
                    key={msg.message_id}
                    className="p-2.5 rounded-lg bg-[#0B121B] border border-[#233347] space-y-1 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-[#EDF2F7]">
                        {peerDisplayName(msg.sender_id)} to {peerDisplayName(msg.destination_id)}
                      </span>
                      <StatusBadge value={msg.status} />
                    </div>
                    <div className="text-[#94A3B8] truncate">{msg.payload}</div>
                    {msg.status === "STORED" && (
                      <div className="text-[11px] text-amber-300 flex items-center gap-1">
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

        {/* Right: Dedicated Two-Sided Chat Thread + Input Bar */}
        <div className="lg:col-span-8 bg-[#121C27] border border-[#233347] rounded-xl flex flex-col min-h-[480px] max-h-[680px]">
          {/* Chat Header */}
          <div className="px-4 py-3 border-b border-[#233347] flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold text-sm text-[#EDF2F7]">
                  Chat with {peerDisplayName(chatPartner)}
                </span>
                <StatusBadge value={partnerInfo?.reachable ? "ONLINE" : "OFFLINE"} />
              </div>
              <div className="text-xs text-[#94A3B8] mt-0.5 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-teal-400 shrink-0" />
                <span>{routeHint}</span>
              </div>
            </div>
          </div>

          {/* Chat Messages Thread */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#0B121B]/60">
            {chatThread.length === 0 ? (
              <div className="h-full min-h-[260px] flex flex-col items-center justify-center text-center px-4 space-y-2">
                <MessageSquare className="w-7 h-7 text-[#64748B]" />
                <div className="text-sm font-medium text-[#EDF2F7]">
                  No messages with {peerDisplayName(chatPartner)} yet
                </div>
                <p className="text-xs text-[#94A3B8] max-w-sm">
                  Send a message below from {peerDisplayName(selfPeer)} to{" "}
                  {peerDisplayName(chatPartner)}. It will encrypt with TLS 1.3 and appear live on both stations.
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
                      className={`max-w-[85%] sm:max-w-[75%] rounded-2xl px-3.5 py-2.5 border space-y-1.5 ${
                        isMine
                          ? "bg-[#103838] border-teal-500/40 rounded-br-sm"
                          : "bg-[#172433] border-[#2B3E56] rounded-bl-sm"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3 text-[11px]">
                        <span className="font-semibold text-[#EDF2F7]">
                          {isMine ? "You" : peerDisplayName(msg.sender_id)}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {msg.priority === "HIGH" && (
                            <span className="px-1.5 py-0.5 rounded bg-amber-500/25 text-amber-200 font-medium">
                              SOS High
                            </span>
                          )}
                          <span className="font-mono-tabular text-[#94A3B8]">
                            {new Date(msg.created_at).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                              second: "2-digit",
                            })}
                          </span>
                        </div>
                      </div>

                      <p className="text-sm text-[#EDF2F7] leading-relaxed break-words">
                        {msg.payload}
                      </p>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px]">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge value={msg.status} />
                          <span className="font-mono-tabular text-[#94A3B8]">
                            {msg.hop_count <= 1 ? "Direct" : `${msg.hop_count} hops`}
                          </span>
                          {msg.latency_ms != null && (
                            <span className="font-mono-tabular text-teal-300">
                              {msg.latency_ms} ms
                            </span>
                          )}
                        </div>

                        <button
                          type="button"
                          onClick={() => setExpandedId(isOpen ? null : msg.message_id)}
                          className="text-[#94A3B8] hover:text-[#EDF2F7] inline-flex items-center gap-0.5 cursor-pointer"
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
                        <div className="text-[11px] font-mono-tabular text-sky-300">
                          Path: {msg.route_trace.map(peerDisplayName).join(" / ")}
                        </div>
                      )}

                      {isOpen && (
                        <div className="pt-2 mt-1 border-t border-white/10 space-y-1 text-[11px] font-mono-tabular text-[#94A3B8]">
                          <div className="break-all">ID: {msg.message_id}</div>
                          <div className="break-all">SHA-256: {msg.checksum}</div>
                          {msg.last_error && (
                            <div className="text-rose-300">Error: {msg.last_error}</div>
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

          {/* Chat Composer Footer */}
          <form onSubmit={handleSend} className="p-3 border-t border-[#233347] space-y-2">
            {error && (
              <div className="flex items-center gap-1.5 text-xs text-rose-300 bg-rose-950/60 border border-rose-500/40 rounded-lg px-2.5 py-1.5">
                <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setPriority("NORMAL")}
                  className={`px-2.5 py-1 rounded-md border font-medium transition cursor-pointer ${
                    priority === "NORMAL"
                      ? "bg-[#172433] text-[#EDF2F7] border-[#344963]"
                      : "bg-[#0B121B] text-[#94A3B8] border-[#233347]"
                  }`}
                >
                  Normal
                </button>
                <button
                  type="button"
                  onClick={() => setPriority("HIGH")}
                  className={`px-2.5 py-1 rounded-md border font-medium transition cursor-pointer ${
                    priority === "HIGH"
                      ? "bg-amber-500/20 text-amber-200 border-amber-500/50"
                      : "bg-[#0B121B] text-[#94A3B8] border-[#233347]"
                  }`}
                >
                  SOS High priority
                </button>
              </div>

              <select
                value={ttlSeconds}
                onChange={(e) => setTtlSeconds(e.target.value)}
                className="bg-[#0B121B] border border-[#233347] rounded-md px-2 py-1 text-xs text-[#94A3B8]"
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
                className="flex-1 bg-[#0B121B] border border-[#233347] rounded-xl px-3.5 py-2.5 text-sm text-[#EDF2F7] placeholder:text-[#64748B]"
              />
              <button
                type="submit"
                disabled={sending || !payload.trim()}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl text-sm font-medium bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white transition cursor-pointer shrink-0"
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
