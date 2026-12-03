import React, { useEffect, useState } from "react";
import { X } from "lucide-react";
import {
  AppSettings,
  Capabilities,
  getCapabilities,
  getSettings,
  saveSettings,
} from "../api/client";

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({ open, onClose }) => {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!open) return;
    setMsg("");
    setErr("");
    Promise.all([getSettings(), getCapabilities()])
      .then(([s, c]) => {
        setSettings(s);
        setCaps(c);
      })
      .catch((e: Error) => setErr(e.message));
  }, [open]);

  if (!open) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setMsg("");
    setErr("");
    try {
      const updated = await saveSettings({
        ai_provider: settings.ai_provider,
        ai_model: settings.ai_model,
        ai_api_key: settings.ai_api_key,
        ai_base_url: settings.ai_base_url,
        default_compression: settings.default_compression,
        retain_history: settings.retain_history,
        auto_cleanup_hours: settings.auto_cleanup_hours,
      });
      setSettings(updated);
      setMsg("Settings saved locally.");
    } catch (e2) {
      setErr((e2 as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 14,
          }}
        >
          <h2 style={{ margin: 0, fontSize: 18 }}>Self-Host Settings & Capabilities</h2>
          <button type="button" className="icon-btn" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        {err && <div className="alert alert-error">{err}</div>}
        {msg && <div className="alert alert-success">{msg}</div>}

        {settings && (
          <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div className="field-group">
              <label>AI Provider (Optional — for AI Summarizer, Q&amp;A &amp; Translate PDF)</label>
              <select
                value={settings.ai_provider}
                onChange={(e) => setSettings({ ...settings, ai_provider: e.target.value })}
              >
                <option value="none">Offline Local Extractive Only (No API key required)</option>
                <option value="gemini">Google Gemini API</option>
                <option value="openai">OpenAI / Compatible API</option>
                <option value="ollama">Local Ollama Server</option>
              </select>
            </div>

            {settings.ai_provider !== "none" && (
              <>
                <div className="field-group">
                  <label>Model Name (leave blank for default)</label>
                  <input
                    type="text"
                    placeholder={
                      settings.ai_provider === "gemini"
                        ? "gemini-2.5-flash"
                        : settings.ai_provider === "ollama"
                        ? "llama3.2"
                        : "gpt-4o-mini"
                    }
                    value={settings.ai_model}
                    onChange={(e) => setSettings({ ...settings, ai_model: e.target.value })}
                  />
                </div>

                {settings.ai_provider !== "ollama" && (
                  <div className="field-group">
                    <label>API Key (stored locally on your self-hosted server)</label>
                    <input
                      type="password"
                      placeholder="Paste API key"
                      value={settings.ai_api_key}
                      onChange={(e) => setSettings({ ...settings, ai_api_key: e.target.value })}
                    />
                  </div>
                )}

                {settings.ai_provider !== "gemini" && (
                  <div className="field-group">
                    <label>Base URL</label>
                    <input
                      type="url"
                      placeholder={
                        settings.ai_provider === "ollama"
                          ? "http://localhost:11434"
                          : "https://api.openai.com/v1"
                      }
                      value={settings.ai_base_url}
                      onChange={(e) => setSettings({ ...settings, ai_base_url: e.target.value })}
                    />
                  </div>
                )}
              </>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div className="field-group">
                <label>Auto-clean job files older than (hours)</label>
                <input
                  type="number"
                  min={1}
                  max={720}
                  value={settings.auto_cleanup_hours}
                  onChange={(e) =>
                    setSettings({ ...settings, auto_cleanup_hours: Number(e.target.value) || 24 })
                  }
                />
              </div>
              <div className="field-group" style={{ justifyContent: "flex-end" }}>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={settings.retain_history}
                    onChange={(e) => setSettings({ ...settings, retain_history: e.target.checked })}
                  />
                  Keep recent job history locally
                </label>
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="btn btn-secondary" onClick={onClose}>
                Close
              </button>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Saving..." : "Save Settings"}
              </button>
            </div>
          </form>
        )}

        {caps && (
          <div style={{ marginTop: 18, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
            <strong style={{ display: "block", marginBottom: 8, fontSize: 13 }}>
              Server Processing Engines Detected
            </strong>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, fontSize: 12.5 }}>
              <span>PyMuPDF (Core/Render): {caps.pymupdf ? "Ready" : "Missing"}</span>
              <span>pikepdf (AES-256 / PDF/A): {caps.pikepdf ? "Ready" : "Missing"}</span>
              <span>RapidOCR (Offline OCR): {caps.rapidocr ? "Ready" : "Missing"}</span>
              <span>pdf2docx / pdfplumber: {caps.pdf2docx && caps.pdfplumber ? "Ready" : "Partial"}</span>
              <span>pyHanko (Digital Sign): {caps.pyhanko ? "Ready" : "Missing"}</span>
              <span>Browser HTML-to-PDF: {caps.browser_html_pdf ? "Chromium/Edge" : "Python Fallback"}</span>
              <span>MS Office (Word/Excel/PPT): {caps.ms_office.word ? "Installed" : "Python Fallback"}</span>
              <span>LibreOffice / Ghostscript: {caps.libreoffice || caps.ghostscript ? "Available" : "Optional"}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
