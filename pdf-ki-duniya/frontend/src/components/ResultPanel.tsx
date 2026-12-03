import React, { useState } from "react";
import { ArrowRight, Check, Copy, Download, RotateCcw } from "lucide-react";
import { apiUrl, formatBytes, JobResult } from "../api/client";

interface ResultPanelProps {
  result: JobResult;
  onReset: () => void;
  onChainToTool: (slug: string, result: JobResult) => void;
}

const CHAIN_TARGETS = [
  { slug: "compress_pdf", label: "Compress PDF" },
  { slug: "ocr-pdf", label: "Run OCR" },
  { slug: "add_pdf_page_number", label: "Page Numbers" },
  { slug: "pdf_add_watermark", label: "Watermark" },
  { slug: "protect-pdf", label: "Protect PDF" },
  { slug: "sign-pdf", label: "Sign PDF" },
  { slug: "convert-pdf-to-pdfa", label: "PDF/A" },
];

export const ResultPanel: React.FC<ResultPanelProps> = ({
  result,
  onReset,
  onChainToTool,
}) => {
  const [copied, setCopied] = useState(false);

  const mdText =
    typeof result.details.markdown_preview === "string"
      ? result.details.markdown_preview
      : typeof result.details.markdown_report === "string"
      ? result.details.markdown_report
      : typeof result.details.text_preview === "string"
      ? result.details.text_preview
      : null;

  const isPdfOutput = result.filename.toLowerCase().endsWith(".pdf");
  const savingsPct =
    result.input_bytes > 0 && result.output_bytes < result.input_bytes
      ? Math.round(((result.input_bytes - result.output_bytes) / result.input_bytes) * 100)
      : null;

  const copyPreview = async () => {
    if (!mdText) return;
    await navigator.clipboard.writeText(mdText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="panel" style={{ maxWidth: 860, margin: "0 auto" }}>
      <div className="alert alert-success" style={{ fontWeight: 600 }}>
        Done — {result.summary}
      </div>

      <div className="stats-row">
        <div className="stat-box">
          <small>Output File</small>
          <strong style={{ fontSize: 14, wordBreak: "break-all" }}>{result.filename}</strong>
        </div>
        <div className="stat-box">
          <small>Input Size</small>
          <strong>{formatBytes(result.input_bytes)}</strong>
        </div>
        <div className="stat-box">
          <small>Output Size</small>
          <strong>
            {formatBytes(result.output_bytes)}
            {savingsPct ? ` (-${savingsPct}%)` : ""}
          </strong>
        </div>
        {result.page_count !== null && (
          <div className="stat-box">
            <small>Pages</small>
            <strong>{result.page_count}</strong>
          </div>
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 14 }}>
        <a
          className="btn btn-primary btn-lg"
          href={apiUrl(result.download_url)}
          download={result.filename}
        >
          <Download size={18} /> Download {result.filename}
        </a>
        {typeof result.details.markdown_url === "string" && (
          <a
            className="btn btn-secondary btn-lg"
            href={apiUrl(result.details.markdown_url)}
            download
          >
            <Download size={16} /> Download Markdown
          </a>
        )}
        <button type="button" className="btn btn-secondary" onClick={onReset}>
          <RotateCcw size={16} /> Process another file
        </button>
      </div>

      {mdText && (
        <div style={{ marginTop: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
            <strong>Output Preview</strong>
            <button type="button" className="btn btn-secondary" onClick={copyPreview}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              {copied ? "Copied" : "Copy text"}
            </button>
          </div>
          <pre className="code-preview">{mdText}</pre>
        </div>
      )}

      {Array.isArray(result.details.page_results) && (
        <div style={{ marginTop: 20 }}>
          <h3 style={{ margin: "0 0 10px" }}>Visual & Text Comparison</h3>
          {(result.details.page_results as Array<Record<string, unknown>>).map((pr) => (
            <div
              key={String(pr.page)}
              style={{
                border: "1px solid var(--border)",
                borderRadius: 8,
                padding: 12,
                marginBottom: 14,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                <strong>Page {String(pr.page)}</strong>
                <span style={{ color: Number(pr.visual_diff_percent) > 0 ? "var(--accent)" : "var(--success)" }}>
                  Visual difference: {String(pr.visual_diff_percent)}%
                </span>
              </div>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
                  gap: 10,
                }}
              >
                <div>
                  <small style={{ color: "var(--text-muted)" }}>Original</small>
                  <img
                    src={apiUrl(`/api/jobs/${result.job_id}/file/${String(pr.image_a)}`)}
                    alt="Original"
                    style={{ width: "100%", border: "1px solid var(--border)" }}
                  />
                </div>
                <div>
                  <small style={{ color: "var(--text-muted)" }}>Modified</small>
                  <img
                    src={apiUrl(`/api/jobs/${result.job_id}/file/${String(pr.image_b)}`)}
                    alt="Modified"
                    style={{ width: "100%", border: "1px solid var(--border)" }}
                  />
                </div>
                <div>
                  <small style={{ color: "var(--text-muted)" }}>Diff Highlight</small>
                  <img
                    src={apiUrl(`/api/jobs/${result.job_id}/file/${String(pr.image_diff)}`)}
                    alt="Diff"
                    style={{ width: "100%", border: "1px solid var(--border)" }}
                  />
                </div>
              </div>
              {Array.isArray(pr.text_diff) && (pr.text_diff as string[]).length > 0 && (
                <pre className="code-preview" style={{ marginTop: 10 }}>
                  {(pr.text_diff as string[]).join("\n")}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}

      {isPdfOutput && (
        <div style={{ marginTop: 20, paddingTop: 16, borderTop: "1px solid var(--border)" }}>
          <strong style={{ fontSize: 13, color: "var(--text-muted)" }}>
            Continue with this PDF:
          </strong>
          <div className="chain-chips">
            {CHAIN_TARGETS.map((ct) => (
              <button
                key={ct.slug}
                type="button"
                className="btn btn-secondary"
                onClick={() => onChainToTool(ct.slug, result)}
              >
                {ct.label} <ArrowRight size={14} />
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
