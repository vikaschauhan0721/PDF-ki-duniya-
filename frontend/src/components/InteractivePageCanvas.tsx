import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Trash2, Undo2 } from "lucide-react";
import { FormFieldInfo, renderPdfPageUrl } from "../api/client";

export interface EditOp {
  id: string;
  type: "text" | "rect" | "circle" | "highlight" | "draw" | "image";
  page: number;
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  text?: string;
  fontSize?: number;
  color?: string;
  strokeWidth?: number;
  points?: [number, number][];
  dataUrl?: string;
}

export interface SignPlacement {
  id: string;
  page: number;
  x: number;
  y: number;
  width: number;
  height: number;
  dataUrl?: string;
  typedText?: string;
  color?: string;
  includeDate?: boolean;
}

export interface RedactBox {
  id: string;
  page: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface NewFormField {
  id: string;
  page: number;
  kind: "text" | "checkbox" | "dropdown";
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  defaultValue?: string | boolean;
  options?: string[];
}

export interface CropBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface InteractivePageCanvasProps {
  mode: "edit" | "sign" | "redact" | "crop" | "forms";
  file: File;
  pageCount: number;
  password: string;
  // Edit
  editTool?: "text" | "highlight" | "rect" | "circle" | "draw" | "image";
  editColor?: string;
  editFontSize?: number;
  editText?: string;
  editImageUrl?: string;
  editOps?: EditOp[];
  onEditOpsChange?: (ops: EditOp[]) => void;
  // Sign
  signPayload?: { dataUrl?: string; typedText?: string; color?: string; includeDate?: boolean };
  signPlacements?: SignPlacement[];
  onSignPlacementsChange?: (items: SignPlacement[]) => void;
  // Redact
  redactBoxes?: RedactBox[];
  onRedactBoxesChange?: (items: RedactBox[]) => void;
  // Crop
  cropBox?: CropBox;
  onCropBoxChange?: (box: CropBox) => void;
  // Forms
  existingFields?: FormFieldInfo[];
  fieldValues?: Record<string, string | boolean>;
  onFieldValueChange?: (name: string, val: string | boolean) => void;
  newFormMode?: "fill" | "text" | "checkbox" | "dropdown";
  newFormFields?: NewFormField[];
  onNewFormFieldsChange?: (items: NewFormField[]) => void;
}

export const InteractivePageCanvas: React.FC<InteractivePageCanvasProps> = ({
  mode,
  file,
  pageCount,
  password,
  editTool = "text",
  editColor = "#111827",
  editFontSize = 16,
  editText = "Text note",
  editImageUrl = "",
  editOps = [],
  onEditOpsChange,
  signPayload,
  signPlacements = [],
  onSignPlacementsChange,
  redactBoxes = [],
  onRedactBoxesChange,
  cropBox = { x: 0.05, y: 0.05, width: 0.9, height: 0.9 },
  onCropBoxChange,
  existingFields = [],
  fieldValues = {},
  onFieldValueChange,
  newFormMode = "fill",
  newFormFields = [],
  onNewFormFieldsChange,
}) => {
  const [page, setPage] = useState(1);
  const [imgUrl, setImgUrl] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const stageRef = useRef<HTMLDivElement>(null);

  const [dragStart, setDragStart] = useState<[number, number] | null>(null);
  const [dragCurr, setDragCurr] = useState<[number, number] | null>(null);
  const [drawPts, setDrawPts] = useState<[number, number][]>([]);

  useEffect(() => {
    setPage(1);
  }, [file]);

  useEffect(() => {
    let active = true;
    let createdUrl = "";
    setLoading(true);
    setErr("");
    renderPdfPageUrl(file, page, 130, password)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        createdUrl = url;
        setImgUrl(url);
      })
      .catch((e: Error) => {
        if (active) setErr(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [file, page, password]);

  const toNorm = (e: React.MouseEvent): [number, number] => {
    const el = stageRef.current;
    if (!el) return [0, 0];
    const r = el.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    const y = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
    return [x, y];
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    if (mode === "forms" && newFormMode === "fill") return;
    const [nx, ny] = toNorm(e);

    if (mode === "edit" && editTool === "text") {
      const txt = editText.trim() || "Note";
      onEditOpsChange?.([
        ...editOps,
        {
          id: `${Date.now()}_${Math.random()}`,
          type: "text",
          page,
          x: nx,
          y: ny,
          text: txt,
          fontSize: editFontSize,
          color: editColor,
        },
      ]);
      return;
    }

    if (mode === "sign") {
      if (!signPayload?.dataUrl && !signPayload?.typedText?.trim()) return;
      onSignPlacementsChange?.([
        ...signPlacements,
        {
          id: `${Date.now()}_${Math.random()}`,
          page,
          x: Math.max(0, Math.min(0.76, nx - 0.12)),
          y: Math.max(0, Math.min(0.9, ny - 0.04)),
          width: 0.24,
          height: 0.08,
          dataUrl: signPayload.dataUrl,
          typedText: signPayload.typedText,
          color: signPayload.color || "#111827",
          includeDate: signPayload.includeDate,
        },
      ]);
      return;
    }

    setDragStart([nx, ny]);
    setDragCurr([nx, ny]);
    if (mode === "edit" && editTool === "draw") {
      setDrawPts([[nx, ny]]);
    }
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragStart) return;
    const pt = toNorm(e);
    setDragCurr(pt);
    if (mode === "edit" && editTool === "draw") {
      setDrawPts((prev) => [...prev, pt]);
    }
  };

  const handleMouseUp = () => {
    if (!dragStart || !dragCurr) return;
    const x = Math.min(dragStart[0], dragCurr[0]);
    const y = Math.min(dragStart[1], dragCurr[1]);
    const width = Math.abs(dragCurr[0] - dragStart[0]);
    const height = Math.abs(dragCurr[1] - dragStart[1]);

    if (mode === "edit") {
      if (editTool === "draw" && drawPts.length >= 2) {
        onEditOpsChange?.([
          ...editOps,
          {
            id: `${Date.now()}`,
            type: "draw",
            page,
            points: drawPts,
            color: editColor,
            strokeWidth: 2.5,
          },
        ]);
      } else if (editTool === "image" && editImageUrl) {
        onEditOpsChange?.([
          ...editOps,
          {
            id: `${Date.now()}`,
            type: "image",
            page,
            x,
            y,
            width: Math.max(0.15, width),
            height: Math.max(0.1, height),
            dataUrl: editImageUrl,
          },
        ]);
      } else if (
        (editTool === "rect" || editTool === "circle" || editTool === "highlight") &&
        width > 0.01 &&
        height > 0.01
      ) {
        onEditOpsChange?.([
          ...editOps,
          {
            id: `${Date.now()}`,
            type: editTool,
            page,
            x,
            y,
            width,
            height,
            color: editTool === "highlight" ? "#FACC15" : editColor,
          },
        ]);
      }
    } else if (mode === "redact" && width > 0.01 && height > 0.01) {
      onRedactBoxesChange?.([
        ...redactBoxes,
        { id: `${Date.now()}`, page, x, y, width, height },
      ]);
    } else if (mode === "crop" && width > 0.03 && height > 0.03) {
      onCropBoxChange?.({
        x: Number(x.toFixed(3)),
        y: Number(y.toFixed(3)),
        width: Number(width.toFixed(3)),
        height: Number(height.toFixed(3)),
      });
    } else if (mode === "forms" && newFormMode !== "fill") {
      const idx = newFormFields.length + 1;
      onNewFormFieldsChange?.([
        ...newFormFields,
        {
          id: `${Date.now()}`,
          page,
          kind: newFormMode,
          name: `${newFormMode}_${idx}`,
          x,
          y,
          width: newFormMode === "checkbox" ? 0.04 : Math.max(0.22, width),
          height: newFormMode === "checkbox" ? 0.035 : Math.max(0.04, height),
          defaultValue: newFormMode === "checkbox" ? false : "",
          options: newFormMode === "dropdown" ? ["Option 1", "Option 2"] : undefined,
        },
      ]);
    }

    setDragStart(null);
    setDragCurr(null);
    setDrawPts([]);
  };

  const liveRect =
    dragStart && dragCurr
      ? {
          x: Math.min(dragStart[0], dragCurr[0]),
          y: Math.min(dragStart[1], dragCurr[1]),
          w: Math.abs(dragCurr[0] - dragStart[0]),
          h: Math.abs(dragCurr[1] - dragStart[1]),
        }
      : null;

  const undoLast = () => {
    if (mode === "edit" && editOps.length > 0) {
      onEditOpsChange?.(editOps.slice(0, -1));
    } else if (mode === "sign" && signPlacements.length > 0) {
      onSignPlacementsChange?.(signPlacements.slice(0, -1));
    } else if (mode === "redact" && redactBoxes.length > 0) {
      onRedactBoxesChange?.(redactBoxes.slice(0, -1));
    } else if (mode === "forms" && newFormFields.length > 0) {
      onNewFormFieldsChange?.(newFormFields.slice(0, -1));
    }
  };

  return (
    <div>
      <div className="canvas-toolbar">
        <button
          type="button"
          className="icon-btn"
          disabled={page <= 1}
          onClick={() => setPage((p) => Math.max(1, p - 1))}
        >
          <ChevronLeft size={16} />
        </button>
        <span style={{ fontWeight: 600, fontSize: 13 }}>
          Page {page} of {pageCount || 1}
        </span>
        <button
          type="button"
          className="icon-btn"
          disabled={page >= pageCount}
          onClick={() => setPage((p) => Math.min(pageCount, p + 1))}
        >
          <ChevronRight size={16} />
        </button>

        <div style={{ flex: 1 }} />

        {mode !== "crop" && (
          <button type="button" className="btn btn-secondary" onClick={undoLast}>
            <Undo2 size={14} /> Undo
          </button>
        )}
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {loading && <div style={{ padding: 24, color: "var(--text-muted)" }}>Rendering page {page}...</div>}

      {imgUrl && (
        <div style={{ overflow: "auto", textAlign: "center", background: "#E5E7EB", padding: 12, borderRadius: 8 }}>
          <div
            ref={stageRef}
            className="canvas-stage"
            style={{
              cursor:
                mode === "forms" && newFormMode === "fill"
                  ? "default"
                  : mode === "edit" && editTool === "text"
                  ? "text"
                  : "crosshair",
            }}
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
          >
            <img className="page-img" src={imgUrl} alt={`Page ${page}`} />

            {/* Edit overlays */}
            {mode === "edit" &&
              editOps
                .filter((op) => op.page === page)
                .map((op) => {
                  if (op.type === "text") {
                    return (
                      <div
                        key={op.id}
                        style={{
                          position: "absolute",
                          left: `${(op.x || 0) * 100}%`,
                          top: `${(op.y || 0) * 100}%`,
                          color: op.color,
                          fontSize: `${Math.max(10, (op.fontSize || 16) * 0.9)}px`,
                          fontWeight: 600,
                          background: "rgba(255,255,255,0.65)",
                          padding: "1px 4px",
                          border: "1px dashed #94A3B8",
                          pointerEvents: "none",
                        }}
                      >
                        {op.text}
                      </div>
                    );
                  }
                  if (op.type === "image" && op.dataUrl) {
                    return (
                      <img
                        key={op.id}
                        src={op.dataUrl}
                        alt="Placed"
                        style={{
                          position: "absolute",
                          left: `${(op.x || 0) * 100}%`,
                          top: `${(op.y || 0) * 100}%`,
                          width: `${(op.width || 0.2) * 100}%`,
                          height: `${(op.height || 0.1) * 100}%`,
                          objectFit: "contain",
                          pointerEvents: "none",
                        }}
                      />
                    );
                  }
                  if (op.type === "draw" && op.points) {
                    return (
                      <svg
                        key={op.id}
                        viewBox="0 0 100 100"
                        preserveAspectRatio="none"
                        style={{
                          position: "absolute",
                          inset: 0,
                          width: "100%",
                          height: "100%",
                          pointerEvents: "none",
                        }}
                      >
                        <polyline
                          fill="none"
                          stroke={op.color || "#111827"}
                          strokeWidth="0.6"
                          points={op.points.map((p) => `${p[0] * 100},${p[1] * 100}`).join(" ")}
                        />
                      </svg>
                    );
                  }
                  return (
                    <div
                      key={op.id}
                      style={{
                        position: "absolute",
                        left: `${(op.x || 0) * 100}%`,
                        top: `${(op.y || 0) * 100}%`,
                        width: `${(op.width || 0.1) * 100}%`,
                        height: `${(op.height || 0.05) * 100}%`,
                        borderRadius: op.type === "circle" ? "50%" : 0,
                        border: op.type === "highlight" ? "none" : `2px solid ${op.color || "#111827"}`,
                        background: op.type === "highlight" ? "rgba(250, 204, 21, 0.35)" : "transparent",
                        pointerEvents: "none",
                      }}
                    />
                  );
                })}

            {/* Live freehand preview */}
            {mode === "edit" && editTool === "draw" && drawPts.length >= 2 && (
              <svg
                viewBox="0 0 100 100"
                preserveAspectRatio="none"
                style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}
              >
                <polyline
                  fill="none"
                  stroke={editColor}
                  strokeWidth="0.6"
                  points={drawPts.map((p) => `${p[0] * 100},${p[1] * 100}`).join(" ")}
                />
              </svg>
            )}

            {/* Sign overlays */}
            {mode === "sign" &&
              signPlacements
                .filter((s) => s.page === page)
                .map((s) => (
                  <div
                    key={s.id}
                    style={{
                      position: "absolute",
                      left: `${s.x * 100}%`,
                      top: `${s.y * 100}%`,
                      width: `${s.width * 100}%`,
                      height: `${s.height * 100}%`,
                      border: "1.5px dashed #E5322D",
                      background: "rgba(255,255,255,0.8)",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      padding: 2,
                    }}
                  >
                    {s.dataUrl ? (
                      <img src={s.dataUrl} alt="Signature" style={{ maxWidth: "100%", maxHeight: "100%" }} />
                    ) : (
                      <span
                        style={{
                          fontFamily: "Georgia, serif",
                          fontStyle: "italic",
                          fontSize: 18,
                          color: s.color || "#111827",
                        }}
                      >
                        {s.typedText}
                      </span>
                    )}
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ position: "absolute", top: -10, right: -10, padding: 2 }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onSignPlacementsChange?.(signPlacements.filter((p) => p.id !== s.id));
                      }}
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}

            {/* Redact overlays */}
            {mode === "redact" &&
              redactBoxes
                .filter((b) => b.page === page)
                .map((b) => (
                  <div
                    key={b.id}
                    style={{
                      position: "absolute",
                      left: `${b.x * 100}%`,
                      top: `${b.y * 100}%`,
                      width: `${b.width * 100}%`,
                      height: `${b.height * 100}%`,
                      background: "rgba(0,0,0,0.85)",
                      border: "1px solid #EF4444",
                    }}
                  >
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ position: "absolute", top: -10, right: -10, padding: 2 }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onRedactBoxesChange?.(redactBoxes.filter((x) => x.id !== b.id));
                      }}
                    >
                      <Trash2 size={11} />
                    </button>
                  </div>
                ))}

            {/* Crop overlay */}
            {mode === "crop" && (
              <div
                style={{
                  position: "absolute",
                  left: `${cropBox.x * 100}%`,
                  top: `${cropBox.y * 100}%`,
                  width: `${cropBox.width * 100}%`,
                  height: `${cropBox.height * 100}%`,
                  border: "2px solid #E5322D",
                  boxShadow: "0 0 0 9999px rgba(15, 23, 42, 0.35)",
                  pointerEvents: "none",
                }}
              />
            )}

            {/* Form overlays */}
            {mode === "forms" &&
              existingFields
                .filter((f) => f.page === page)
                .map((f) => {
                  const val = fieldValues[f.name] ?? f.value ?? "";
                  return (
                    <div
                      key={f.name}
                      style={{
                        position: "absolute",
                        left: `${f.rect_norm.x * 100}%`,
                        top: `${f.rect_norm.y * 100}%`,
                        width: `${Math.max(0.03, f.rect_norm.width) * 100}%`,
                        height: `${Math.max(0.03, f.rect_norm.height) * 100}%`,
                      }}
                    >
                      {f.type.includes("check") ? (
                        <input
                          type="checkbox"
                          checked={Boolean(val)}
                          onChange={(e) => onFieldValueChange?.(f.name, e.target.checked)}
                          style={{ width: "100%", height: "100%" }}
                        />
                      ) : (
                        <input
                          type="text"
                          value={String(val || "")}
                          placeholder={f.name}
                          onChange={(e) => onFieldValueChange?.(f.name, e.target.value)}
                          style={{
                            width: "100%",
                            height: "100%",
                            fontSize: 11,
                            border: "1px solid #2563EB",
                            background: "rgba(239, 246, 255, 0.9)",
                            padding: "0 4px",
                          }}
                        />
                      )}
                    </div>
                  );
                })}

            {mode === "forms" &&
              newFormFields
                .filter((nf) => nf.page === page)
                .map((nf) => (
                  <div
                    key={nf.id}
                    style={{
                      position: "absolute",
                      left: `${nf.x * 100}%`,
                      top: `${nf.y * 100}%`,
                      width: `${nf.width * 100}%`,
                      height: `${nf.height * 100}%`,
                      border: "1.5px dashed #7C3AED",
                      background: "rgba(237, 233, 254, 0.75)",
                      fontSize: 10,
                      display: "flex",
                      alignItems: "center",
                      padding: "0 4px",
                      color: "#4C1D95",
                    }}
                  >
                    {nf.kind}: {nf.name}
                  </div>
                ))}

            {/* Active drag box */}
            {liveRect && editTool !== "draw" && (
              <div
                style={{
                  position: "absolute",
                  left: `${liveRect.x * 100}%`,
                  top: `${liveRect.y * 100}%`,
                  width: `${liveRect.w * 100}%`,
                  height: `${liveRect.h * 100}%`,
                  border: "2px dashed #E5322D",
                  background: "rgba(229, 50, 45, 0.12)",
                  pointerEvents: "none",
                }}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
};
