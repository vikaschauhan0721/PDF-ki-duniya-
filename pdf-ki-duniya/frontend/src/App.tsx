import React, { useEffect, useState } from "react";
import { fetchFileFromJob, getHistory, JobResult } from "./api/client";
import { Navbar } from "./components/Navbar";
import { SettingsModal } from "./components/SettingsModal";
import { TOOL_BY_SLUG } from "./data/tools";
import { HistoryPage } from "./pages/HistoryPage";
import { HomePage } from "./pages/HomePage";
import { ToolPage } from "./pages/ToolPage";
import { WorkflowPage } from "./pages/WorkflowPage";

export const App: React.FC = () => {
  const [path, setPath] = useState<string>(() => window.location.pathname || "/");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [historyCount, setHistoryCount] = useState(0);
  const [chainedFile, setChainedFile] = useState<File | null>(null);

  const refreshHistoryCount = () => {
    getHistory()
      .then((rows) => setHistoryCount(rows.length))
      .catch(() => {});
  };

  useEffect(() => {
    refreshHistoryCount();
    const onPop = () => setPath(window.location.pathname || "/");
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = (nextPath: string) => {
    if (nextPath !== path) {
      window.history.pushState({}, "", nextPath);
      setPath(nextPath);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  const handleChainToTool = async (slug: string, result: JobResult) => {
    try {
      const f = await fetchFileFromJob(result.download_url, result.filename);
      setChainedFile(f);
      navigate(`/${slug}`);
    } catch {
      navigate(`/${slug}`);
    }
  };

  const cleanSlug = path.replace(/^\/+/, "");
  const activeTool = cleanSlug ? TOOL_BY_SLUG[cleanSlug] : undefined;

  return (
    <div className="app-shell">
      <Navbar
        currentPath={path}
        historyCount={historyCount}
        onNavigate={navigate}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <main className="main-content">
        {cleanSlug === "workflows" ? (
          <WorkflowPage
            onBack={() => navigate("/")}
            onJobDone={refreshHistoryCount}
            onChainToTool={handleChainToTool}
          />
        ) : cleanSlug === "history" ? (
          <HistoryPage onHistoryUpdated={setHistoryCount} />
        ) : activeTool ? (
          <ToolPage
            tool={activeTool}
            initialFile={chainedFile}
            onClearInitialFile={() => setChainedFile(null)}
            onBack={() => navigate("/")}
            onJobDone={refreshHistoryCount}
            onChainToTool={handleChainToTool}
          />
        ) : (
          <HomePage onNavigate={navigate} />
        )}
      </main>

      <footer className="footer">
        <span>PDF Ki Duniya — Personal Self-Hosted PDF Toolkit</span>
        <span>All processing runs locally on your own server.</span>
      </footer>

      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </div>
  );
};

export default App;
