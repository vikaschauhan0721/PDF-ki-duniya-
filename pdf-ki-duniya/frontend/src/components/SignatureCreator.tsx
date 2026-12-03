import React, { useRef, useState } from "react";
import { Eraser } from "lucide-react";

interface SignatureCreatorProps {
  onChange: (payload: { dataUrl?: string; typedText?: string; color: string; includeDate: boolean }) => void;
}

export const SignatureCreator: React.FC<SignatureCreatorProps> = ({ onChange }) => {
  const [tab, setTab] = useState<"draw" | "type" | "upload">("type");
  const [typedText, setTypedText] = useState("Vikas");
  const [color, setColor] = useState("#111827");
  const [includeDate, setIncludeDate] = useState(true);
  const [uploadedUrl, setUploadedUrl] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);

  const emitDraw = () => {
    const c = canvasRef.current;
    if (!c) return;
    onChange({ dataUrl: c.toDataURL("image/png"), color, includeDate });
  };

  const startDraw = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const c = canvasRef.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    if (!ctx) return;
    const r = c.getBoundingClientRect();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(e.clientX - r.left, e.clientY - r.top);
    drawingRef.current = true;
  };

  const moveDraw = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current || !canvasRef.current) return;
    const ctx = canvasRef.current.getContext("2d");
    if (!ctx) return;
    const r = canvasRef.current.getBoundingClientRect();
    ctx.lineTo(e.clientX - r.left, e.clientY - r.top);
    ctx.stroke();
  };

  const endDraw = () => {
    if (!drawingRef.current) return;
    drawingRef.current = false;
    emitDraw();
  };

  const clearCanvas = () => {
    const c = canvasRef.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    ctx?.clearRect(0, 0, c.width, c.height);
    onChange({ dataUrl: "", color, includeDate });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="tabs-row">
        <button
          type="button"
          className={`tab-btn ${tab === "type" ? "active" : ""}`}
          onClick={() => {
            setTab("type");
            onChange({ typedText, color, includeDate });
          }}
        >
          Type
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "draw" ? "active" : ""}`}
          onClick={() => {
            setTab("draw");
            emitDraw();
          }}
        >
          Draw
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "upload" ? "active" : ""}`}
          onClick={() => {
            setTab("upload");
            onChange({ dataUrl: uploadedUrl, color, includeDate });
          }}
        >
          Upload
        </button>
      </div>

      {tab === "type" && (
        <div className="field-group">
          <label>Signature text</label>
          <input
            type="text"
            value={typedText}
            onChange={(e) => {
              setTypedText(e.target.value);
              onChange({ typedText: e.target.value, color, includeDate });
            }}
          />
          <div
            style={{
              padding: "10px 12px",
              border: "1px solid var(--border)",
              borderRadius: 6,
              background: "#fff",
              fontFamily: "Georgia, serif",
              fontStyle: "italic",
              fontSize: 22,
              color,
              textAlign: "center",
            }}
          >
            {typedText || "Signature preview"}
          </div>
        </div>
      )}

      {tab === "draw" && (
        <div>
          <canvas
            ref={canvasRef}
            width={280}
            height={110}
            style={{
              width: "100%",
              height: 110,
              border: "1px solid var(--border-strong)",
              borderRadius: 6,
              background: "#fff",
              cursor: "crosshair",
            }}
            onMouseDown={startDraw}
            onMouseMove={moveDraw}
            onMouseUp={endDraw}
            onMouseLeave={endDraw}
          />
          <button type="button" className="btn btn-secondary" style={{ marginTop: 6 }} onClick={clearCanvas}>
            <Eraser size={13} /> Clear pad
          </button>
        </div>
      )}

      {tab === "upload" && (
        <div className="field-group">
          <label>Upload PNG/JPG signature</label>
          <input
            type="file"
            accept="image/*"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              const reader = new FileReader();
              reader.onload = () => {
                const url = String(reader.result || "");
                setUploadedUrl(url);
                onChange({ dataUrl: url, color, includeDate });
              };
              reader.readAsDataURL(f);
            }}
          />
        </div>
      )}

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <label style={{ fontSize: 12.5, display: "flex", alignItems: "center", gap: 6 }}>
          Ink:
          <input
            type="color"
            value={color}
            onChange={(e) => {
              setColor(e.target.value);
              onChange({
                dataUrl: tab === "type" ? undefined : tab === "upload" ? uploadedUrl : canvasRef.current?.toDataURL(),
                typedText: tab === "type" ? typedText : undefined,
                color: e.target.value,
                includeDate,
              });
            }}
          />
        </label>
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={includeDate}
            onChange={(e) => {
              setIncludeDate(e.target.checked);
              onChange({
                dataUrl: tab === "type" ? undefined : tab === "upload" ? uploadedUrl : canvasRef.current?.toDataURL(),
                typedText: tab === "type" ? typedText : undefined,
                color,
                includeDate: e.target.checked,
              });
            }}
          />
          Stamp date
        </label>
      </div>
      <small style={{ color: "var(--text-muted)" }}>
        Click anywhere on the PDF page preview to place your signature.
      </small>
    </div>
  );
};
