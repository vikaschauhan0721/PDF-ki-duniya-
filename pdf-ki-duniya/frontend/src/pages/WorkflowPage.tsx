import React, { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Save, Trash2 } from "lucide-react";
import {
  deleteWorkflowPreset,
  formatBytes,
  getWorkflows,
  JobResult,
  runToolEndpoint,
  saveWorkflowPreset,
  WorkflowPreset,
  WorkflowStep,
} from "../api/client";
import { Dropzone } from "../components/Dropzone";
import { ResultPanel } from "../components/ResultPanel";

interface WorkflowPageProps {
  onBack: () => void;
  onJobDone: () => void;
  onChainToTool: (slug: string, result: JobResult) => void;
}

const STEP_OPTIONS = [
  { tool: "merge", label: "Merge PDFs (if multiple)" },
  { tool: "ocr", label: "OCR PDF (searchable text)" },
  { tool: "compress", label: "Compress PDF" },
  { tool: "repair", label: "Repair PDF" },
  { tool: "rotate", label: "Rotate PDF" },
  { tool: "remove_pages", label: "Remove Pages" },
  { tool: "page_numbers", label: "Add Page Numbers" },
  { tool: "watermark", label: "Add Text Watermark" },
  { tool: "redact", label: "Smart PII / Keyword Redact" },
  { tool: "pdfa", label: "Convert to PDF/A-2b" },
  { tool: "protect", label: "Protect with Password" },
];

export const WorkflowPage: React.FC<WorkflowPageProps> = ({
  onBack,
  onJobDone,
  onChainToTool,
}) => {
  const [presets, setPresets] = useState<WorkflowPreset[]>([]);
  const [steps, setSteps] = useState<WorkflowStep[]>([
    { tool: "compress", params: { level: "recommended" } },
    { tool: "page_numbers", params: { position: "bottom-center", format: "n_of_total" } },
  ]);
  const [files, setFiles] = useState<File[]>([]);
  const [presetName, setPresetName] = useState("");
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<JobResult | null>(null);

  useEffect(() => {
    getWorkflows().then(setPresets).catch(() => {});
  }, []);

  const addStep = (tool: string) => {
    const defaults: Record<string, Record<string, unknown>> = {
      compress: { level: "recommended" },
      ocr: { mode: "auto" },
      rotate: { angle: 90, pages: "all" },
      remove_pages: { pages: "1" },
      page_numbers: { position: "bottom-center", format: "n_of_total" },
      watermark: { text: "CONFIDENTIAL", opacity: 0.25, rotation: 45 },
      redact: { pattern_keys: ["email", "phone"], keywords: [] },
      pdfa: { conformance: "2b" },
      protect: { user_password: "" },
    };
    setSteps((prev) => [...prev, { tool, params: defaults[tool] || {} }]);
  };

  const updateParam = (idx: number, key: string, val: unknown) => {
    setSteps((prev) =>
      prev.map((s, i) => (i === idx ? { ...s, params: { ...s.params, [key]: val } } : s))
    );
  };

  const moveStep = (idx: number, delta: number) => {
    const target = idx + delta;
    if (target < 0 || target >= steps.length) return;
    setSteps((prev) => {
      const copy = [...prev];
      const [item] = copy.splice(idx, 1);
      copy.splice(target, 0, item);
      return copy;
    });
  };

  const handleSavePreset = async () => {
    if (!presetName.trim() || steps.length === 0) return;
    const id = presetName.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-");
    const updated = await saveWorkflowPreset({
      id,
      name: presetName.trim(),
      description: `${steps.length}-step custom pipeline`,
      steps,
    });
    setPresets(updated);
    setPresetName("");
  };

  const handleRun = async () => {
    if (files.length === 0) {
      setErr("Upload at least one PDF file.");
      return;
    }
    setRunning(true);
    setErr("");
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      fd.append("steps_json", JSON.stringify(steps));
      const res = await runToolEndpoint("workflow", fd);
      setResult(res);
      onJobDone();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setRunning(false);
    }
  };

  if (result) {
    return (
      <div>
        <div className="tool-topbar">
          <div className="tool-title-block">
            <h1>Custom Workflows</h1>
            <p>Pipeline completed.</p>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onBack}>
            All Tools
          </button>
        </div>
        <ResultPanel
          result={result}
          onReset={() => {
            setResult(null);
            setFiles([]);
          }}
          onChainToTool={onChainToTool}
        />
      </div>
    );
  }

  return (
    <div>
      <div className="tool-topbar">
        <div className="tool-title-block">
          <h1>Custom Workflows</h1>
          <p>Chain multiple PDF operations in sequence and save reusable presets.</p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          Back to Tools
        </button>
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      <div className="workspace-grid">
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="panel">
            <h3 style={{ margin: "0 0 10px" }}>1. Preset Templates</h3>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10 }}>
              {presets.map((p) => (
                <div
                  key={p.id}
                  style={{
                    border: "1px solid var(--border)",
                    borderRadius: 7,
                    padding: 10,
                    background: "var(--surface-alt)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                    <strong style={{ fontSize: 13 }}>{p.name}</strong>
                    {!p.builtin && (
                      <button
                        type="button"
                        className="icon-btn"
                        onClick={() => deleteWorkflowPreset(p.id).then(setPresets)}
                      >
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>
                  <p style={{ margin: "4px 0 8px", fontSize: 12, color: "var(--text-muted)" }}>
                    {p.description}
                  </p>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "5px 10px", fontSize: 12 }}
                    onClick={() => setSteps(p.steps)}
                  >
                    Load Preset
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 style={{ margin: 0 }}>2. Pipeline Steps ({steps.length})</h3>
              <select
                value=""
                onChange={(e) => {
                  if (e.target.value) addStep(e.target.value);
                }}
                style={{ padding: "6px 10px", borderRadius: 6, border: "1px solid var(--border)" }}
              >
                <option value="">+ Add step...</option>
                {STEP_OPTIONS.map((opt) => (
                  <option key={opt.tool} value={opt.tool}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="file-list">
              {steps.map((s, idx) => (
                <div key={idx} className="file-row" style={{ alignItems: "flex-start" }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontWeight: 700, marginBottom: 6 }}>
                      Step {idx + 1}: {STEP_OPTIONS.find((o) => o.tool === s.tool)?.label || s.tool}
                    </div>
                    {s.tool === "compress" && (
                      <select
                        value={String(s.params.level || "recommended")}
                        onChange={(e) => updateParam(idx, "level", e.target.value)}
                      >
                        <option value="extreme">Extreme compression</option>
                        <option value="recommended">Recommended compression</option>
                        <option value="less">Light compression</option>
                      </select>
                    )}
                    {s.tool === "watermark" && (
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <input
                          type="text"
                          placeholder="Watermark text"
                          value={String(s.params.text || "CONFIDENTIAL")}
                          onChange={(e) => updateParam(idx, "text", e.target.value)}
                        />
                        <input
                          type="number"
                          step="0.05"
                          min="0.05"
                          max="1"
                          style={{ width: 90 }}
                          value={Number(s.params.opacity ?? 0.25)}
                          onChange={(e) => updateParam(idx, "opacity", Number(e.target.value))}
                        />
                      </div>
                    )}
                    {s.tool === "protect" && (
                      <input
                        type="password"
                        placeholder="Password required to open output PDF"
                        value={String(s.params.user_password || "")}
                        onChange={(e) => updateParam(idx, "user_password", e.target.value)}
                      />
                    )}
                    {s.tool === "rotate" && (
                      <select
                        value={Number(s.params.angle || 90)}
                        onChange={(e) => updateParam(idx, "angle", Number(e.target.value))}
                      >
                        <option value={90}>90° clockwise</option>
                        <option value={180}>180°</option>
                        <option value={270}>270° clockwise</option>
                      </select>
                    )}
                    {s.tool === "remove_pages" && (
                      <input
                        type="text"
                        placeholder="Pages to remove (e.g. 1, 3-5)"
                        value={String(s.params.pages || "")}
                        onChange={(e) => updateParam(idx, "pages", e.target.value)}
                      />
                    )}
                    {s.tool === "redact" && (
                      <input
                        type="text"
                        placeholder="Comma-separated keywords (auto-redacts emails/phones/cards)"
                        value={Array.isArray(s.params.keywords) ? s.params.keywords.join(", ") : ""}
                        onChange={(e) =>
                          updateParam(
                            idx,
                            "keywords",
                            e.target.value
                              .split(",")
                              .map((x) => x.trim())
                              .filter(Boolean)
                          )
                        }
                      />
                    )}
                  </div>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button type="button" className="icon-btn" onClick={() => moveStep(idx, -1)}>
                      <ArrowUp size={13} />
                    </button>
                    <button type="button" className="icon-btn" onClick={() => moveStep(idx, 1)}>
                      <ArrowDown size={13} />
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => setSteps((prev) => prev.filter((_, i) => i !== idx))}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
              <input
                type="text"
                placeholder="Save as preset name..."
                value={presetName}
                onChange={(e) => setPresetName(e.target.value)}
                style={{ flex: 1, padding: "7px 10px", borderRadius: 6, border: "1px solid var(--border)" }}
              />
              <button type="button" className="btn btn-secondary" onClick={handleSavePreset}>
                <Save size={14} /> Save Preset
              </button>
            </div>
          </div>

          <div className="panel">
            <h3 style={{ margin: "0 0 10px" }}>3. Input PDFs</h3>
            {files.length === 0 ? (
              <Dropzone
                accept=".pdf,application/pdf"
                multiple
                label="Select PDF file(s)"
                onFilesSelected={setFiles}
              />
            ) : (
              <div className="file-list">
                {files.map((f, i) => (
                  <div key={i} className="file-row">
                    <div className="file-meta">
                      <div className="file-name">{f.name}</div>
                      <div className="file-sub">{formatBytes(f.size)}</div>
                    </div>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => setFiles((prev) => prev.filter((_, idx) => idx !== i))}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
                <label className="btn btn-secondary" style={{ alignSelf: "flex-start" }}>
                  <Plus size={14} /> Add more PDFs
                  <input
                    type="file"
                    accept=".pdf"
                    multiple
                    style={{ display: "none" }}
                    onChange={(e) => {
                      if (e.target.files) setFiles((prev) => [...prev, ...Array.from(e.target.files!)]);
                    }}
                  />
                </label>
              </div>
            )}
          </div>
        </div>

        <aside className="panel sidebar-panel">
          <h3>Run Workflow</h3>
          <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
            Executes {steps.length} step(s) sequentially on {files.length} file(s).
          </p>
          <button
            type="button"
            className="btn btn-primary btn-lg btn-full"
            disabled={running || files.length === 0 || steps.length === 0}
            onClick={handleRun}
          >
            {running ? "Running Workflow..." : "Run Workflow"}
          </button>
        </aside>
      </div>
    </div>
  );
};
