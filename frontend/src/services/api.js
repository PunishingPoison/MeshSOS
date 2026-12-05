/**
 * API client using relative paths so laptop (localhost) and mobile phone (LAN IP)
 * connect seamlessly without hardcoded host addresses.
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    throw new Error(`Unexpected response from ${path} (HTTP ${res.status})`);
  }

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || data.error || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  getHealth: () => request("/api/health"),
  getSnapshot: () => request("/api/snapshot"),
  getPeers: () => request("/api/peers"),
  getPeerMessages: (peerId) => request(`/api/peers/${peerId}/messages`),
  startAllPeers: () => request("/api/peers/start-all", { method: "POST" }),
  stopAllPeers: () => request("/api/peers/stop-all", { method: "POST" }),
  startPeer: (peerId) => request(`/api/peers/${peerId}/start`, { method: "POST" }),
  stopPeer: (peerId) => request(`/api/peers/${peerId}/stop`, { method: "POST" }),
  restartPeer: (peerId) => request(`/api/peers/${peerId}/restart`, { method: "POST" }),
  getMessages: () => request("/api/messages"),
  sendMessage: (payload) =>
    request("/api/messages/send", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getTopology: () => request("/api/network/topology"),
  enableLink: (peerA, peerB) =>
    request("/api/network/links/enable", {
      method: "POST",
      body: JSON.stringify({ peer_a: peerA, peer_b: peerB }),
    }),
  disableLink: (peerA, peerB) =>
    request("/api/network/links/disable", {
      method: "POST",
      body: JSON.stringify({ peer_a: peerA, peer_b: peerB }),
    }),
  getMetrics: () => request("/api/metrics"),
  getEvents: (limit = 150) => request(`/api/events?limit=${limit}`),
};

export function getWebSocketUrl() {
  if (import.meta.env.VITE_WS_URL) {
    return import.meta.env.VITE_WS_URL;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/events`;
}
