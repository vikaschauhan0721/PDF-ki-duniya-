import React, { useState, useRef, useEffect } from "react";
import { ChevronDown, History, Settings } from "lucide-react";
import { CATEGORY_META, TOOLS, ToolCategory } from "../data/tools";
import { BrandLogo, ToolIcon } from "./ToolIcon";

interface NavbarProps {
  currentPath: string;
  historyCount: number;
  onNavigate: (path: string) => void;
  onOpenSettings: () => void;
}

const CATEGORIES_ORDER: ToolCategory[] = [
  "organize",
  "optimize",
  "convert_to",
  "convert_from",
  "edit",
  "security",
  "intelligence",
];

export const Navbar: React.FC<NavbarProps> = ({
  currentPath,
  historyCount,
  onNavigate,
  onOpenSettings,
}) => {
  const [openMenu, setOpenMenu] = useState<"convert" | "all" | null>(null);
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (navRef.current && !navRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const go = (path: string) => {
    setOpenMenu(null);
    onNavigate(path);
  };

  return (
    <header className="navbar" ref={navRef}>
      <div className="nav-left">
        <button
          type="button"
          className="brand"
          style={{ background: "none", border: "none", padding: 0 }}
          onClick={() => go("/")}
          aria-label="PDF Ki Duniya Home"
        >
          <BrandLogo height={32} />
        </button>

        <nav className="nav-links">
          <button
            type="button"
            className={`nav-link ${currentPath === "/merge_pdf" ? "active" : ""}`}
            onClick={() => go("/merge_pdf")}
          >
            MERGE PDF
          </button>
          <button
            type="button"
            className={`nav-link ${currentPath === "/split_pdf" ? "active" : ""}`}
            onClick={() => go("/split_pdf")}
          >
            SPLIT PDF
          </button>
          <button
            type="button"
            className={`nav-link ${currentPath === "/compress_pdf" ? "active" : ""}`}
            onClick={() => go("/compress_pdf")}
          >
            COMPRESS PDF
          </button>

          <div className="dropdown-wrap">
            <button
              type="button"
              className={`nav-link ${openMenu === "convert" ? "active" : ""}`}
              onClick={() => setOpenMenu(openMenu === "convert" ? null : "convert")}
            >
              CONVERT PDF <ChevronDown size={14} />
            </button>
            {openMenu === "convert" && (
              <div className="mega-menu" style={{ maxWidth: 620, gridTemplateColumns: "1fr 1fr" }}>
                {(["convert_to", "convert_from"] as ToolCategory[]).map((cat) => (
                  <div key={cat} className="mega-col">
                    <h4>{CATEGORY_META[cat].label}</h4>
                    {TOOLS.filter((t) => t.category === cat).map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        className="mega-item"
                        style={{
                          width: "100%",
                          border: "none",
                          background: "transparent",
                          textAlign: "left",
                        }}
                        onClick={() => go(`/${t.slug}`)}
                      >
                        <ToolIcon name={t.iconName} size={22} />
                        <span>{t.name}</span>
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="dropdown-wrap">
            <button
              type="button"
              className={`nav-link ${openMenu === "all" ? "active" : ""}`}
              onClick={() => setOpenMenu(openMenu === "all" ? null : "all")}
            >
              ALL PDF TOOLS <ChevronDown size={14} />
            </button>
            {openMenu === "all" && (
              <div className="mega-menu">
                {CATEGORIES_ORDER.map((cat) => (
                  <div key={cat} className="mega-col">
                    <h4>{CATEGORY_META[cat].label}</h4>
                    {TOOLS.filter((t) => t.category === cat).map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        className="mega-item"
                        style={{
                          width: "100%",
                          border: "none",
                          background: "transparent",
                          textAlign: "left",
                        }}
                        onClick={() => go(`/${t.slug}`)}
                      >
                        <ToolIcon name={t.iconName} size={22} />
                        <span>{t.name}</span>
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>

          <button
            type="button"
            className={`nav-link ${currentPath === "/workflows" ? "active" : ""}`}
            onClick={() => go("/workflows")}
          >
            WORKFLOWS
          </button>
        </nav>
      </div>

      <div className="nav-right">
        <button
          type="button"
          className={`nav-link ${currentPath === "/history" ? "active" : ""}`}
          onClick={() => go("/history")}
        >
          <History size={16} />
          <span>History{historyCount > 0 ? ` (${historyCount})` : ""}</span>
        </button>
        <button type="button" className="nav-link" onClick={onOpenSettings}>
          <Settings size={16} />
          <span>Settings</span>
        </button>
      </div>
    </header>
  );
};
