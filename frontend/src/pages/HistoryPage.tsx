import React, { useEffect, useState } from "react";
import { Download, Trash2 } from "lucide-react";
import { apiUrl, clearHistory, formatBytes, getHistory, HistoryEntry } from "../api/client";

interface HistoryPageProps {
  onHistoryUpdated: (count: number) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ onHistoryUpdated }) => {
  const [items, setItems] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  const load = () => {
    setLoading(true);
    getHistory()
      .then((rows) => {
        setItems(rows);
        onHistoryUpdated(rows.length);
      })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleClear = async () => {
    await clearHistory();
    setItems([]);
    onHistoryUpdated(0);
  };

  return (
    <div style={{ maxWidth: 960, margin: "0 auto" }}>
      <div className="tool-topbar">
        <div className="tool-title-block">
          <h1>Recent Jobs</h1>
          <p>Locally processed files stored on your self-hosted workspace.</p>
        </div>
        {items.length > 0 && (
          <button type="button" className="btn btn-secondary" onClick={handleClear}>
            <Trash2 size={15} /> Clear History &amp; Files
          </button>
        )}
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      <div className="panel">
        {loading ? (
          <p style={{ color: "var(--text-muted)" }}>Loading history...</p>
        ) : items.length === 0 ? (
          <p style={{ color: "var(--text-muted)", margin: 0 }}>
            No processed files yet. Run any PDF tool to see recent outputs here.
          </p>
        ) : (
          <div className="file-list">
            {items.map((item) => (
              <div key={item.job_id} className="file-row">
                <div className="file-meta">
                  <div className="file-name">
                    [{item.tool}] {item.filename}
                  </div>
                  <div className="file-sub">
                    {item.summary} · {formatBytes(item.input_bytes)} → {formatBytes(item.output_bytes)} ·{" "}
                    {new Date(item.created_at).toLocaleString()}
                  </div>
                </div>
                {item.available ? (
                  <a className="btn btn-secondary" href={apiUrl(item.download_url)} download={item.filename}>
                    <Download size={14} /> Download
                  </a>
                ) : (
                  <span style={{ fontSize: 12, color: "var(--text-muted)" }}>Expired</span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
