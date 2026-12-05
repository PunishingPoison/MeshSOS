import { useCallback, useEffect, useRef, useState } from "react";
import { api, getWebSocketUrl } from "../services/api.js";

const EMPTY_STATE = {
  peers: [],
  messages: [],
  peer_messages: {},
  topology: { nodes: [], links: [], routes: [], route_history: [] },
  events: [],
  udp_packets: [],
  metrics: null,
  timestamp: null,
};

function normalizeSnapshot(raw) {
  if (!raw || typeof raw !== "object") return EMPTY_STATE;
  return {
    peers: Array.isArray(raw.peers) ? raw.peers : [],
    messages: Array.isArray(raw.messages) ? raw.messages : [],
    peer_messages:
      raw.peer_messages && typeof raw.peer_messages === "object" ? raw.peer_messages : {},
    topology: {
      nodes: raw.topology?.nodes || [],
      links: raw.topology?.links || [],
      routes: raw.topology?.routes || [],
      route_history: raw.topology?.route_history || [],
    },
    events: Array.isArray(raw.events) ? raw.events : [],
    udp_packets: Array.isArray(raw.udp_packets) ? raw.udp_packets : [],
    metrics: raw.metrics || null,
    timestamp: raw.timestamp || null,
  };
}

export function useDashboardData() {
  const [snapshot, setSnapshot] = useState(EMPTY_STATE);
  const [health, setHealth] = useState(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [connectionError, setConnectionError] = useState(null);
  const [loading, setLoading] = useState(true);
  const reconnectTimer = useRef(null);

  const fetchFallback = useCallback(async () => {
    try {
      const h = await api.getHealth();
      setHealth(h);
      try {
        const snap = await api.getSnapshot();
        setSnapshot(normalizeSnapshot(snap));
      } catch {
        const [p, m, t, e, met, pmA, pmB, pmC] = await Promise.all([
          api.getPeers(),
          api.getMessages(),
          api.getTopology(),
          api.getEvents(150),
          api.getMetrics(),
          api.getPeerMessages("PEER_A").catch(() => ({ messages: [] })),
          api.getPeerMessages("PEER_B").catch(() => ({ messages: [] })),
          api.getPeerMessages("PEER_C").catch(() => ({ messages: [] })),
        ]);
        setSnapshot(
          normalizeSnapshot({
            peers: p.peers,
            messages: m.messages,
            peer_messages: {
              PEER_A: pmA.messages || [],
              PEER_B: pmB.messages || [],
              PEER_C: pmC.messages || [],
            },
            topology: t,
            events: e.events,
            udp_packets: e.udp_packets,
            metrics: met,
            timestamp: h.timestamp,
          })
        );
      }
      setConnectionError(null);
    } catch (err) {
      setConnectionError(
        err.message || "Cannot reach the MeshSOS backend. Check Wi-Fi and server status."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    let ws = null;

    const refreshHealth = async () => {
      try {
        const h = await api.getHealth();
        if (active) {
          setHealth(h);
          setConnectionError(null);
        }
      } catch {
        if (active) {
          setConnectionError(
            "Unable to reach the MeshSOS backend. Verify laptop and mobile phone share the same Wi-Fi network."
          );
        }
      }
    };

    const connectWs = () => {
      if (!active) return;
      try {
        ws = new WebSocket(getWebSocketUrl());
      } catch {
        setWsConnected(false);
        return;
      }

      ws.onopen = () => {
        if (!active) return;
        setWsConnected(true);
        setConnectionError(null);
        setLoading(false);
        refreshHealth();
      };

      ws.onmessage = (event) => {
        if (!active) return;
        try {
          const msg = JSON.parse(event.data);
          if (msg.data) {
            setSnapshot(normalizeSnapshot(msg.data));
            setLoading(false);
            setConnectionError(null);
          }
        } catch {
          // ignore malformed ws frame
        }
      };

      ws.onerror = () => {
        if (active) {
          setWsConnected(false);
        }
      };

      ws.onclose = () => {
        if (!active) return;
        setWsConnected(false);
        reconnectTimer.current = setTimeout(connectWs, 2500);
      };
    };

    fetchFallback();
    connectWs();
    const healthInterval = setInterval(refreshHealth, 8000);

    return () => {
      active = false;
      clearInterval(healthInterval);
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
      if (ws) ws.close();
    };
  }, [fetchFallback]);

  return {
    snapshot,
    health,
    wsConnected,
    connectionError,
    loading,
    refreshNow: fetchFallback,
  };
}
