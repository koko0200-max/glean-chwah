import { useEffect, useState } from "react";
import { useStore } from "./stores/useStore";
import Sidebar from "./components/Sidebar";
import Dashboard from "./components/Dashboard";
import ChatPanel from "./components/ChatPanel";
import ArtifactsPanel from "./components/ArtifactsPanel";
import KnowledgeBase from "./components/KnowledgeBase";
import DocumentViewer from "./components/DocumentViewer";
import SkillsStore from "./components/SkillsStore";
import AgentPanel from "./components/AgentPanel";
import Settings from "./components/Settings";
import SupplyChainDashboard from "./components/SupplyChainDashboard";
import OrchestratorDAG from "./components/OrchestratorDAG";
import ErrorBoundary from "./components/ErrorBoundary";
import { ToastProvider } from "./components/Toast";
import { useI18n } from "./i18n";

const API_BASE = "http://127.0.0.1:8765";

const PAGE_TITLE_KEYS: Record<string, string> = {
  dashboard: "nav.dashboard",
  chat: "nav.chat",
  knowledge: "nav.knowledge",
  documents: "nav.documents",
  skills: "nav.skills",
  agents: "nav.agents",
  supply_chain: "nav.activity",
  orchestrator: "nav.activity",
  settings: "nav.settings",
};

function AppContent() {
  const { page, skills, agents, setSkills, setAgents, setApiUrl } = useStore();
  const { t: tt } = useI18n();
  const [animKey, setAnimKey] = useState(0);

  useEffect(() => {
    setApiUrl(API_BASE);
    fetch(`${API_BASE}/api/skills`)
      .then((r) => r.json())
      .then((d) => setSkills(d.skills || []))
      .catch(() => {});
    fetch(`${API_BASE}/api/agents`)
      .then((r) => r.json())
      .then((d) => setAgents(d.agents || []))
      .catch(() => {});
  }, []);

  const showArtifacts = page === "chat";

  const renderMainPanel = () => {
    switch (page) {
      case "dashboard":
        return <Dashboard />;
      case "knowledge":
        return <KnowledgeBase />;
      case "documents":
        return <DocumentViewer />;
      case "skills":
        return <SkillsStore />;
      case "agents":
        return <AgentPanel />;
      case "supply_chain":
        return <SupplyChainDashboard />;
      case "orchestrator":
        return <OrchestratorDAG nodes={[]} edges={[]} />;
      case "settings":
        return <Settings />;
      default:
        return <ChatPanel />;
    }
  };

  return (
    <div className="flex h-screen overflow-hidden" style={{ background: "var(--bg-app)" }}>
      <Sidebar onPageChange={() => setAnimKey((k) => k + 1)} />
      <div className="flex-1 flex flex-col min-w-0">
        {/* Title bar — Linear Aesthetic ultra-thin */}
        <div
          className="drag-region h-11 flex items-center px-4 shrink-0"
          style={{ background: "var(--bg-surface-strong)", borderBottom: "1px solid var(--border-subtle)" }}
        >
          <span className="text-xs font-medium no-drag" style={{ color: "var(--text-muted)" }}>
            GleanChwah
          </span>
          <span className="mx-2" style={{ color: "var(--border-medium)" }}>·</span>
          <span className="text-[11px] no-drag" style={{ color: "var(--text-muted)" }}>
            {tt(PAGE_TITLE_KEYS[page] || "", "GleanChwah")}
          </span>
        </div>

        {/* Main area */}
        <div className="flex-1 flex min-h-0">
          <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
            <ErrorBoundary>
              <div key={animKey} className="flex-1 flex flex-col min-w-0 overflow-hidden page-enter">
                {renderMainPanel()}
              </div>
            </ErrorBoundary>
          </div>

          {showArtifacts && (
            <div
              className="w-[360px] shrink-0 hidden xl:block animate-fade-in"
              style={{ borderLeft: "1px solid var(--border-subtle)", background: "var(--bg-surface-strong)" }}
            >
              <ArtifactsPanel />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AppContent />
    </ToastProvider>
  );
}
