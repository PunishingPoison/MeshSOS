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
} from "lucide-react";
import { useDashboardData } from "./hooks/useDashboardData.js";
import OverviewPage from "./pages/OverviewPage.jsx";
import TopologyPage from "./pages/TopologyPage.jsx";
import MessagingPage from "./pages/MessagingPage.jsx";
import PeersPage from "./pages/PeersPage.jsx";
import MonitoringPage from "./pages/MonitoringPage.jsx";
import ResultsPage from "./pages/ResultsPage.jsx";

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "topology", label: "Topology", icon: Share2 },
  { id: "messaging", label: "Messaging", icon: MessageSquare },
  { id: "peers", label: "Peers", icon: Server },
  { id: "monitoring", label: "Monitor", icon: Activity },
  { id: "results", label: "Results", icon: BarChart3 },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const { snapshot, health, wsConnected, connectionError, loading, refreshNow } = useDashboardData();

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [activeTab]);

  const renderPage = () => {
    switch (activeTab) {
      case "overview":
        return <OverviewPage snapshot={snapshot} health={health} onRefresh={refreshNow} />;
      case "topology":
        return <TopologyPage snapshot={snapshot} onRefresh={refreshNow} />;
      case "messaging":
        return <MessagingPage snapshot={snapshot} onRefresh={refreshNow} />;
      case "peers":
        return <PeersPage snapshot={snapshot} onRefresh={refreshNow} />;
      case "monitoring":
        return <MonitoringPage snapshot={snapshot} />;
      case "results":
        return <ResultsPage snapshot={snapshot} />;
      default:
        return <OverviewPage snapshot={snapshot} health={health} onRefresh={refreshNow} />;
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col md:flex-row">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-60 md:flex-col md:fixed md:inset-y-0 bg-slate-900/90 border-r border-slate-800 p-4 justify-between">
        <div className="space-y-6">
          <div className="px-2">
            <div className="text-lg font-bold tracking-tight text-cyan-400">MeshSOS</div>
            <div className="text-[11px] text-slate-400">P2P Emergency Overlay</div>
          </div>
          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    active
                      ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="px-2 pt-4 border-t border-slate-800 text-xs space-y-1.5">
          <div className="flex items-center gap-2">
            {wsConnected ? (
              <Wifi className="w-3.5 h-3.5 text-emerald-400" />
            ) : (
              <WifiOff className="w-3.5 h-3.5 text-rose-400" />
            )}
            <span className={wsConnected ? "text-emerald-400" : "text-rose-400"}>
              {wsConnected ? "Live WebSocket" : "Reconnecting..."}
            </span>
          </div>
          {health?.lan_ip && (
            <div className="text-[11px] text-slate-500 font-mono">LAN: {health.lan_ip}</div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 md:pl-60 flex flex-col pb-20 md:pb-6">
        <header className="sticky top-0 z-20 bg-slate-950/90 backdrop-blur border-b border-slate-800 px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2 md:hidden">
            <span className="font-bold text-cyan-400">MeshSOS</span>
            <span className="text-xs text-slate-500">Overlay</span>
          </div>
          <div className="hidden md:block text-sm font-medium text-slate-300">
            {NAV_ITEMS.find((i) => i.id === activeTab)?.label}
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                wsConnected
                  ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                  : "bg-rose-500/10 text-rose-400 border-rose-500/30"
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  wsConnected ? "bg-emerald-400 animate-pulse" : "bg-rose-400"
                }`}
              />
              {wsConnected ? "LIVE" : "DISCONNECTED"}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto space-y-4">
          {connectionError && (
            <div className="flex items-center gap-2.5 p-3 rounded-xl bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
              <span>{connectionError}</span>
            </div>
          )}

          {loading ? (
            <div className="py-16 text-center text-sm text-slate-400">
              Connecting to MeshSOS dashboard backend...
            </div>
          ) : (
            renderPage()
          )}
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-slate-900/95 backdrop-blur border-t border-slate-800 grid grid-cols-6">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`flex flex-col items-center justify-center py-2 text-[10px] font-medium transition ${
                active ? "text-cyan-400" : "text-slate-400"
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
