import React, { useEffect, useState } from "react";
import {
  LayoutDashboard,
  Share2,
  MessageSquare,
  Server,
  Activity,
  BarChart3,
  Wifi,
  WifiOff,
  AlertTriangle,
  Radio,
} from "lucide-react";
import { useDashboardData } from "./hooks/useDashboardData.js";
import OverviewPage from "./pages/OverviewPage.jsx";
import TopologyPage from "./pages/TopologyPage.jsx";
import MessagingPage from "./pages/MessagingPage.jsx";
import PeersPage from "./pages/PeersPage.jsx";
import MonitoringPage from "./pages/MonitoringPage.jsx";
import ResultsPage from "./pages/ResultsPage.jsx";

const VALID_STATIONS = ["ALL", "PEER_A", "PEER_B", "PEER_C"];

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "messaging", label: "Messages", icon: MessageSquare },
  { id: "topology", label: "Topology", icon: Share2 },
  { id: "peers", label: "Peers", icon: Server },
  { id: "monitoring", label: "Monitor", icon: Activity },
  { id: "results", label: "Results", icon: BarChart3 },
];

function getInitialStation() {
  const params = new URLSearchParams(window.location.search);
  const raw = (params.get("peer") || "ALL").toUpperCase();
  return VALID_STATIONS.includes(raw) ? raw : "ALL";
}

export default function App() {
  const [activeStation, setActiveStation] = useState(getInitialStation);
  const [activeTab, setActiveTab] = useState(() =>
    getInitialStation() === "ALL" ? "overview" : "messaging"
  );
  const { snapshot, health, wsConnected, connectionError, loading, refreshNow } = useDashboardData();

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [activeTab, activeStation]);

  const handleSelectStation = (station, targetTab = null) => {
    const nextStation = VALID_STATIONS.includes(station) ? station : "ALL";
    setActiveStation(nextStation);
    const url = new URL(window.location.href);
    if (nextStation === "ALL") {
      url.searchParams.delete("peer");
    } else {
      url.searchParams.set("peer", nextStation);
    }
    window.history.replaceState({}, "", url.toString());
    if (targetTab) {
      setActiveTab(targetTab);
    }
  };

  const renderPage = () => {
    switch (activeTab) {
      case "overview":
        return (
          <OverviewPage
            snapshot={snapshot}
            health={health}
            onRefresh={refreshNow}
            onSelectStation={handleSelectStation}
          />
        );
      case "topology":
        return <TopologyPage snapshot={snapshot} onRefresh={refreshNow} />;
      case "messaging":
        return (
          <MessagingPage
            snapshot={snapshot}
            activeStation={activeStation}
            onRefresh={refreshNow}
          />
        );
      case "peers":
        return (
          <PeersPage
            snapshot={snapshot}
            onRefresh={refreshNow}
            onSelectStation={handleSelectStation}
          />
        );
      case "monitoring":
        return <MonitoringPage snapshot={snapshot} />;
      case "results":
        return <ResultsPage snapshot={snapshot} />;
      default:
        return (
          <OverviewPage
            snapshot={snapshot}
            health={health}
            onRefresh={refreshNow}
            onSelectStation={handleSelectStation}
          />
        );
    }
  };

  const activeStationCount = (peerId) => {
    const allMsgs = snapshot.messages || [];
    if (peerId === "ALL") return allMsgs.length;
    const perPeer = snapshot.peer_messages?.[peerId];
    if (Array.isArray(perPeer)) return perPeer.length;
    return allMsgs.filter(
      (m) =>
        m.sender_id === peerId ||
        m.destination_id === peerId ||
        (m.route_trace || []).includes(peerId)
    ).length;
  };

  return (
    <div className="min-h-screen bg-[#0B121B] text-[#EDF2F7] flex flex-col md:flex-row">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-64 md:flex-col md:fixed md:inset-y-0 bg-[#121C27] border-r border-[#233347] p-4 justify-between">
        <div className="space-y-6">
          <div className="px-2 flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-teal-500/15 border border-teal-500/35 flex items-center justify-center">
              <Radio className="w-4 h-4 text-teal-400" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-[#EDF2F7]">MeshSOS</div>
              <div className="text-[11px] text-[#94A3B8]">P2P emergency overlay</div>
            </div>
          </div>

          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition cursor-pointer ${
                    active
                      ? "bg-[#172433] text-teal-300 border border-[#2A3D54]"
                      : "text-[#94A3B8] hover:text-[#EDF2F7] hover:bg-[#172433]/60"
                  }`}
                >
                  <span className="flex items-center gap-3">
                    <Icon className="w-4 h-4" />
                    {item.label}
                  </span>
                  {item.id === "messaging" && (
                    <span className="font-mono-tabular text-[11px] px-1.5 py-0.5 rounded bg-[#0B121B] text-[#94A3B8]">
                      {activeStationCount(activeStation)}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="px-2 pt-4 border-t border-[#233347] text-xs space-y-1.5">
          <div className="flex items-center gap-2">
            {wsConnected ? (
              <Wifi className="w-3.5 h-3.5 text-teal-400" />
            ) : (
              <WifiOff className="w-3.5 h-3.5 text-rose-400" />
            )}
            <span className={wsConnected ? "text-teal-300" : "text-rose-300"}>
              {wsConnected ? "Live telemetry" : "Reconnecting"}
            </span>
          </div>
          {health?.lan_ip && (
            <div className="text-[11px] text-[#64748B] font-mono-tabular">
              LAN: {health.lan_ip}
            </div>
          )}
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex-1 md:pl-64 flex flex-col pb-20 md:pb-8">
        <header className="sticky top-0 z-20 bg-[#0B121B]/95 backdrop-blur border-b border-[#233347] px-3 sm:px-4 py-2.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0 overflow-x-auto">
            <span className="md:hidden font-bold text-xs text-teal-400 shrink-0 mr-0.5">MeshSOS</span>
            <div className="inline-flex items-center rounded-lg bg-[#121C27] border border-[#233347] p-0.5 shrink-0">
              {VALID_STATIONS.map((st) => {
                const selected = activeStation === st;
                const label = st === "ALL" ? "Command" : st.replace("PEER_", "Peer ");
                return (
                  <button
                    key={st}
                    onClick={() =>
                      handleSelectStation(st, st === "ALL" ? activeTab : "messaging")
                    }
                    className={`px-2 sm:px-2.5 py-1 rounded-md text-[11px] sm:text-xs font-medium transition whitespace-nowrap cursor-pointer ${
                      selected
                        ? "bg-teal-600 text-white"
                        : "text-[#94A3B8] hover:text-[#EDF2F7]"
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs shrink-0">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                wsConnected
                  ? "bg-teal-500/10 text-teal-300 border-teal-500/30"
                  : "bg-rose-500/10 text-rose-300 border-rose-500/30"
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  wsConnected ? "bg-teal-400 animate-pulse" : "bg-rose-400"
                }`}
              />
              {wsConnected ? "Live" : "Disconnected"}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto space-y-4">
          {connectionError && (
            <div className="flex items-center gap-2.5 p-3.5 rounded-xl bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
              <span>{connectionError}</span>
            </div>
          )}

          {loading ? (
            <div className="py-16 text-center text-sm text-[#94A3B8]">
              Connecting to MeshSOS overlay backend...
            </div>
          ) : (
            renderPage()
          )}
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-[#121C27]/95 backdrop-blur border-t border-[#233347] grid grid-cols-6">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`flex flex-col items-center justify-center py-2 text-[10px] font-medium transition ${
                active ? "text-teal-300" : "text-[#94A3B8]"
              }`}
            >
              <Icon className="w-4 h-4 mb-0.5" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
