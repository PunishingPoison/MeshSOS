import React, { useState } from "react";
import { Send, ChevronDown, ChevronUp } from "lucide-react";
import { api } from "../services/api.js";
import { StatusBadge } from "../components/StatusBadge.jsx";

const PEER_OPTIONS = ["PEER_A", "PEER_B", "PEER_C"];

export default function MessagingPage({ snapshot, onRefresh }) {
  const [sourceId, setSourceId] = useState("PEER_A");
  const [destinationId, setDestinationId] = useState("PEER_C");
  const [payload, setPayload] = useState("");
  const [priority, setPriority] = useState("NORMAL");
  const [ttlSeconds, setTtlSeconds] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [lastSent, setLastSent] = useState(null);
  const [expandedId, setExpandedId] = useState(null);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!payload.trim()) return;
    setSending(true);
    setError(null);
    try {
      const body = {
        source_id: sourceId,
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
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Emergency Messaging</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Messages enter the selected source peer&apos;s TLS 1.3 TCP networking engine and traverse
            the active Dijkstra route or store-and-forward queue.
          </p>
        </div>

        <form onSubmit={handleSend} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Source Peer</label>
              <select
                value={sourceId}
                onChange={(e) => setSourceId(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              >
                {PEER_OPTIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Destination Peer</label>
              <select
                value={destinationId}
                onChange={(e) => setDestinationId(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              >
                {PEER_OPTIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Priority</label>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              >
                <option value="NORMAL">NORMAL</option>
                <option value="HIGH">HIGH</option>
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">TTL (sec, optional)</label>
              <input
                type="number"
                min="1"
                placeholder="No expiry"
                value={ttlSeconds}
                onChange={(e) => setTtlSeconds(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              />
            </div>
          </div>

          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              placeholder="Enter emergency message payload..."
              value={payload}
              onChange={(e) => setPayload(e.target.value)}
              className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2.5 text-sm text-slate-100 placeholder:text-slate-500"
            />
            <button
              type="submit"
              disabled={sending || !payload.trim()}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white transition"
            >
              <Send className="w-4 h-4" />
              {sending ? "Sending..." : "Send Message"}
            </button>
          </div>
        </form>

        {error && (
          <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-300">
            {error}
          </div>
        )}

        {lastSent && (
          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs flex flex-wrap items-center gap-3">
            <span className="text-slate-400">Dispatched ID:</span>
            <span className="font-mono text-cyan-300">{lastSent.message_id}</span>
            <StatusBadge value={lastSent.status} />
          </div>
        )}
      </div>

      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
        <h3 className="text-sm font-semibold text-slate-200">
          Delivery History ({snapshot.messages.length})
        </h3>
        {snapshot.messages.length === 0 ? (
          <div className="text-xs text-slate-500 py-6 text-center">
            No messages recorded yet. Send an emergency message above to test delivery.
          </div>
        ) : (
          <div className="space-y-2.5">
            {snapshot.messages.map((msg) => {
              const isOpen = expandedId === msg.message_id;
              return (
                <div
                  key={msg.message_id}
                  className="rounded-lg bg-slate-950/80 border border-slate-800 p-3 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold text-slate-200">
                        {msg.sender_id} → {msg.destination_id}
                      </span>
                      <StatusBadge value={msg.status} />
                      <StatusBadge value={msg.priority} />
                      <span className="text-xs text-slate-400">Hops: {msg.hop_count}</span>
                      {msg.latency_ms != null && (
                        <span className="text-xs text-cyan-300">{msg.latency_ms} ms</span>
                      )}
                    </div>
                    <button
                      onClick={() => setExpandedId(isOpen ? null : msg.message_id)}
                      className="text-xs text-slate-400 hover:text-slate-200 inline-flex items-center gap-1"
                    >
                      {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                      Details
                    </button>
                  </div>

                  <div className="text-sm text-slate-100 break-words">{msg.payload}</div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 font-mono">
                    <span>ID: {msg.message_id}</span>
                    {msg.route_trace?.length > 0 && (
                      <span className="text-cyan-400">Path: {msg.route_trace.join(" → ")}</span>
                    )}
                  </div>

                  {isOpen && (
                    <div className="pt-2 border-t border-slate-800/80 space-y-1 text-xs">
                      <div className="text-slate-400 font-mono">Checksum: {msg.checksum}</div>
                      {msg.last_error && (
                        <div className="text-rose-400">Last Error: {msg.last_error}</div>
                      )}
                      {(msg.events || []).map((ev) => (
                        <div key={ev.event_id} className="text-slate-400 flex flex-wrap gap-2">
                          <span className="text-slate-500">
                            {new Date(ev.event_timestamp).toLocaleTimeString()}
                          </span>
                          <span className="text-cyan-300">{ev.peer_id}</span>
                          <span className="text-slate-200">{ev.event_type}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
