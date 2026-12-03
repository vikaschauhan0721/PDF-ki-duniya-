import React, { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { TOOLS, ToolCategory } from "../data/tools";
import { ToolIcon } from "../components/ToolIcon";

interface HomePageProps {
  onNavigate: (path: string) => void;
}

const FILTER_TABS: { id: "all" | ToolCategory; label: string }[] = [
  { id: "all", label: "All" },
  { id: "organize", label: "Organize PDF" },
  { id: "optimize", label: "Optimize PDF" },
  { id: "convert_to", label: "Convert to PDF" },
  { id: "convert_from", label: "Convert from PDF" },
  { id: "edit", label: "Edit PDF" },
  { id: "security", label: "PDF Security" },
  { id: "intelligence", label: "Intelligence & Workflows" },
];

export const HomePage: React.FC<HomePageProps> = ({ onNavigate }) => {
  const [category, setCategory] = useState<"all" | ToolCategory>("all");
  const [query, setQuery] = useState("");

  const visibleTools = useMemo(() => {
    const q = query.trim().toLowerCase();
    return TOOLS.filter((t) => {
      if (category !== "all" && t.category !== category) return false;
      if (!q) return true;
      return (
        t.name.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q)
      );
    });
  }, [category, query]);

  return (
    <div>
      <section className="home-header">
        <h1>Every tool you need to work with PDFs in one place</h1>
        <p>
          Every tool you need to use PDFs, at your fingertips. Self-hosted for personal use — all 34 free &amp; premium tools unlocked with no limits.
        </p>
      </section>

      <div className="filter-bar">
        <div className="tabs-row">
          {FILTER_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`tab-btn ${category === tab.id ? "active" : ""}`}
              onClick={() => setCategory(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="search-box">
          <Search size={16} />
          <input
            type="text"
            placeholder="Search tools (merge, ocr, redact)..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {visibleTools.length === 0 ? (
        <div className="panel" style={{ textAlign: "center", padding: 40, color: "var(--text-muted)" }}>
          No tools matched "{query}".
        </div>
      ) : (
        <div className="tool-grid">
          {visibleTools.map((tool) => (
            <button
              key={tool.id}
              type="button"
              className="tool-card"
              onClick={() => onNavigate(`/${tool.slug}`)}
            >
              <div className="tool-icon-slot">
                <ToolIcon name={tool.iconName} size={48} />
              </div>
              <h3>{tool.name}</h3>
              <p>{tool.description}</p>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};
