"""PDF editing services: annotations, watermarks, page numbers, fillable forms, and scan enhancement."""
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

import cv2
import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .common import PdfProcessingError, open_fitz_doc, parse_page_spec, stem_of


def _hex_to_rgb01(hex_color: str | None, default: tuple[float, float, float] = (0.1, 0.1, 0.1)) -> tuple[float, float, float]:
    if not hex_color:
        return default
    raw = hex_color.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(c * 2 for c in raw)
    if len(raw) != 6:
        return default
    try:
        return tuple(int(raw[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return default


def _hex_to_rgba255(hex_color: str | None, alpha_01: float) -> tuple[int, int, int, int]:
    r, g, b = _hex_to_rgb01(hex_color, (0.85, 0.2, 0.2))
    a = max(1, min(255, int(round(alpha_01 * 255))))
    return (int(r * 255), int(g * 255), int(b * 255), a)


def _decode_data_url(data_url: str) -> bytes:
    if "," in data_url:
        _, b64 = data_url.split(",", 1)
    else:
        b64 = data_url
    try:
        return base64.b64decode(b64)
    except Exception as exc:
        raise PdfProcessingError(f"Invalid embedded image data: {exc}") from exc


def edit_pdf(
    src_path: Path,
    out_path: Path,
    operations: list[dict[str, Any]],
    password: str | None = None,
) -> dict[str, Any]:
    """Apply vector text, drawings, highlights, shapes, and image stamps to a PDF."""
    if not operations:
        raise PdfProcessingError("Add at least one text, drawing, shape, or image element before saving.")

    doc = open_fitz_doc(src_path, password)
    applied = 0
    try:
        total = len(doc)
        for op in operations:
            page_idx = int(op.get("page", 1)) - 1
            if page_idx < 0 or page_idx >= total:
                continue
            page = doc[page_idx]
            pw, ph = page.rect.width, page.rect.height
            x0_off, y0_off = page.rect.x0, page.rect.y0
            kind = str(op.get("type", "")).lower()
            color = _hex_to_rgb01(op.get("color"), (0.1, 0.1, 0.1))

            if kind == "text":
                txt = str(op.get("text", "")).strip()
                if not txt:
                    continue
                x = x0_off + float(op.get("x", 0.1)) * pw
                y = y0_off + float(op.get("y", 0.1)) * ph
                size = max(6.0, min(96.0, float(op.get("fontSize", 16))))
                # Position baseline neatly beneath top-left anchor
                page.insert_text(
                    fitz.Point(x, y + size),
                    txt,
                    fontsize=size,
                    fontname="helv",
                    color=color,
                )
                applied += 1

            elif kind in ("rect", "circle", "highlight"):
                x = x0_off + float(op.get("x", 0.1)) * pw
                y = y0_off + float(op.get("y", 0.1)) * ph
                w = max(4.0, float(op.get("width", 0.2)) * pw)
                h = max(4.0, float(op.get("height", 0.08)) * ph)
                rect = fitz.Rect(x, y, x + w, y + h)
                shape = page.new_shape()
                if kind == "circle":
                    shape.draw_oval(rect)
                else:
                    shape.draw_rect(rect)
                if kind == "highlight":
                    hl_color = _hex_to_rgb01(op.get("color"), (1.0, 0.92, 0.23))
                    shape.finish(color=None, fill=hl_color, fill_opacity=0.35)
                else:
                    sw = max(0.5, float(op.get("strokeWidth", 2)))
                    fill = _hex_to_rgb01(op.get("fillColor")) if op.get("fillColor") else None
                    shape.finish(color=color, fill=fill, width=sw)
                shape.commit()
                applied += 1

            elif kind in ("draw", "line"):
                pts_raw = op.get("points") or []
                if len(pts_raw) < 2:
                    continue
                pts = [fitz.Point(x0_off + float(p[0]) * pw, y0_off + float(p[1]) * ph) for p in pts_raw]
                sw = max(0.5, float(op.get("strokeWidth", 2.5)))
                shape = page.new_shape()
                shape.draw_polyline(pts)
                shape.finish(color=color, width=sw, lineCap=1, lineJoin=1)
                shape.commit()
                applied += 1

            elif kind == "image":
                data_url = str(op.get("dataUrl", ""))
                if not data_url:
                    continue
                raw = _decode_data_url(data_url)
                x = x0_off + float(op.get("x", 0.1)) * pw
                y = y0_off + float(op.get("y", 0.1)) * ph
                w = max(12.0, float(op.get("width", 0.25)) * pw)
                h = max(12.0, float(op.get("height", 0.15)) * ph)
                page.insert_image(fitz.Rect(x, y, x + w, y + h), stream=raw, keep_proportion=True)
                applied += 1

        doc.save(str(out_path), garbage=3, deflate=True)
        return {"pages": total, "elements_applied": applied}
    finally:
        doc.close()


def _load_pil_font(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\seguisb.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for fp in font_candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size=size_px)
            except Exception:
                pass
    return ImageFont.load_default()


def _render_text_stamp_png(text: str, font_size: int, color_hex: str, opacity: float, rotation: float) -> tuple[bytes, int, int]:
    px_size = max(18, int(font_size * 2))
    font = _load_pil_font(px_size)
    dummy = Image.new("RGBA", (10, 10))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = max(20, bbox[2] - bbox[0] + 24)
    th = max(20, bbox[3] - bbox[1] + 24)

    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    rgba = _hex_to_rgba255(color_hex, opacity)
    draw.text((12 - bbox[0], 12 - bbox[1]), text, font=font, fill=rgba)
    if abs(rotation) > 0.1:
        canvas = canvas.rotate(rotation, expand=True, resample=Image.Resampling.BICUBIC)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue(), canvas.width, canvas.height


def _render_image_stamp_png(raw_bytes: bytes, opacity: float, rotation: float) -> tuple[bytes, int, int]:
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im = im.convert("RGBA")
        if opacity < 0.99:
            alpha = im.split()[3].point(lambda a: int(a * max(0.05, min(1.0, opacity))))
            im.putalpha(alpha)
        if abs(rotation) > 0.1:
            im = im.rotate(rotation, expand=True, resample=Image.Resampling.BICUBIC)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue(), im.width, im.height


def add_watermark(
    src_path: Path,
    out_path: Path,
    *,
    kind: str = "text",
    text: str = "CONFIDENTIAL",
    image_bytes: bytes | None = None,
    font_size: int = 44,
    color: str = "#DC2626",
    opacity: float = 0.25,
    rotation: float = 45.0,
    position: str = "center",
    layer: str = "over",
    pages_spec: str = "all",
    password: str | None = None,
) -> dict[str, Any]:
    """Stamp a configurable text or image watermark onto PDF pages."""
    opacity = max(0.05, min(1.0, float(opacity)))
    if kind == "image":
        if not image_bytes:
            raise PdfProcessingError("Upload an image file for image watermarking.")
        png_bytes, sw_px, sh_px = _render_image_stamp_png(image_bytes, opacity, rotation)
        stamp_w_pt = min(260.0, max(60.0, sw_px * 0.5))
        stamp_h_pt = stamp_w_pt * (sh_px / max(1, sw_px))
    else:
        clean_txt = (text or "").strip()
        if not clean_txt:
            raise PdfProcessingError("Enter watermark text.")
        png_bytes, sw_px, sh_px = _render_text_stamp_png(clean_txt, font_size, color, opacity, rotation)
        stamp_w_pt = sw_px * 0.5
        stamp_h_pt = sh_px * 0.5

    doc = open_fitz_doc(src_path, password)
    overlay = layer != "under"
    try:
        targets = parse_page_spec(pages_spec, len(doc))
        for idx in targets:
            page = doc[idx]
            pw, ph = page.rect.width, page.rect.height
            x0, y0 = page.rect.x0, page.rect.y0
            margin = 24.0

            if position == "tile":
                cols, rows = 3, 3
                cell_w = pw / cols
                cell_h = ph / rows
                fit_scale = min(1.0, (cell_w * 0.85) / max(1.0, stamp_w_pt), (cell_h * 0.85) / max(1.0, stamp_h_pt))
                dw = stamp_w_pt * fit_scale
                dh = stamp_h_pt * fit_scale
                for r in range(rows):
                    for c in range(cols):
                        cx = x0 + (c + 0.5) * cell_w
                        cy = y0 + (r + 0.5) * cell_h
                        rect = fitz.Rect(cx - dw / 2, cy - dh / 2, cx + dw / 2, cy + dh / 2)
                        page.insert_image(rect, stream=png_bytes, overlay=overlay)
            else:
                fit_scale = min(1.0, (pw - 2 * margin) / max(1.0, stamp_w_pt), (ph - 2 * margin) / max(1.0, stamp_h_pt))
                dw = stamp_w_pt * fit_scale
                dh = stamp_h_pt * fit_scale

                if "left" in position:
                    px = x0 + margin
                elif "right" in position:
                    px = x0 + pw - margin - dw
                else:
                    px = x0 + (pw - dw) / 2.0

                if "top" in position:
                    py = y0 + margin
                elif "bottom" in position:
                    py = y0 + ph - margin - dh
                else:
                    py = y0 + (ph - dh) / 2.0

                rect = fitz.Rect(px, py, px + dw, py + dh)
                page.insert_image(rect, stream=png_bytes, overlay=overlay)

        doc.save(str(out_path), garbage=3, deflate=True)
        return {"pages_watermarked": len(targets), "kind": kind, "position": position}
    finally:
        doc.close()


def add_page_numbers(
    src_path: Path,
    out_path: Path,
    *,
    position: str = "bottom-center",
    fmt: str = "n_of_total",
    start_number: int = 1,
    first_page: int = 1,
    font_size: float = 11.0,
    margin: float = 24.0,
    color: str = "#374151",
    password: str | None = None,
) -> dict[str, Any]:
    """Insert formatted page numbers onto PDF pages."""
    doc = open_fitz_doc(src_path, password)
    rgb = _hex_to_rgb01(color, (0.2, 0.2, 0.2))
    font_size = max(7.0, min(36.0, float(font_size)))
    margin = max(8.0, min(96.0, float(margin)))
    try:
        total = len(doc)
        if first_page < 1 or first_page > total:
            raise PdfProcessingError(f"First page to number must be between 1 and {total}.")

        numbered = 0
        display_total = start_number + (total - first_page)
        for pno in range(first_page - 1, total):
            page = doc[pno]
            num = start_number + (pno - (first_page - 1))
            if fmt == "n":
                label = f"{num}"
            elif fmt == "page_n":
                label = f"Page {num}"
            elif fmt == "page_n_of_total":
                label = f"Page {num} of {display_total}"
            else:
                label = f"{num} / {display_total}"

            pw, ph = page.rect.width, page.rect.height
            x0, y0 = page.rect.x0, page.rect.y0
            box_w = 180.0
            box_h = font_size * 1.6

            if "left" in position:
                rx = x0 + margin
                align = fitz.TEXT_ALIGN_LEFT
            elif "right" in position:
                rx = x0 + pw - margin - box_w
                align = fitz.TEXT_ALIGN_RIGHT
            else:
                rx = x0 + (pw - box_w) / 2.0
                align = fitz.TEXT_ALIGN_CENTER

            if "top" in position:
                ry = y0 + margin
            else:
                ry = y0 + ph - margin - box_h

            rect = fitz.Rect(rx, ry, rx + box_w, ry + box_h)
            page.insert_textbox(rect, label, fontsize=font_size, fontname="helv", color=rgb, align=align)
            numbered += 1

        doc.save(str(out_path), garbage=3, deflate=True)
        return {"total_pages": total, "pages_numbered": numbered, "format": fmt}
    finally:
        doc.close()


def inspect_pdf_forms(src_path: Path, password: str | None = None) -> dict[str, Any]:
    """Detect existing AcroForm fields across all PDF pages."""
    doc = open_fitz_doc(src_path, password)
    fields: list[dict[str, Any]] = []
    try:
        for pno, page in enumerate(doc):
            pw, ph = max(1.0, page.rect.width), max(1.0, page.rect.height)
            x0, y0 = page.rect.x0, page.rect.y0
            for w in page.widgets():
                r = w.rect
                fields.append(
                    {
                        "page": pno + 1,
                        "name": w.field_name or f"field_{pno + 1}_{len(fields) + 1}",
                        "label": w.field_label or w.field_name or "",
                        "type": w.field_type_string.lower(),
                        "value": w.field_value,
                        "options": list(w.choice_values) if getattr(w, "choice_values", None) else [],
                        "rect_norm": {
                            "x": round((r.x0 - x0) / pw, 4),
                            "y": round((r.y0 - y0) / ph, 4),
                            "width": round(r.width / pw, 4),
                            "height": round(r.height / ph, 4),
                        },
                    }
                )
        return {"pages": len(doc), "fields": fields}
    finally:
        doc.close()


def apply_pdf_forms(
    src_path: Path,
    out_path: Path,
    *,
    field_values: dict[str, Any] | None = None,
    new_fields: list[dict[str, Any]] | None = None,
    flatten: bool = False,
    password: str | None = None,
) -> dict[str, Any]:
    """Fill existing form fields and/or add new interactive AcroForm fields to a PDF."""
    doc = open_fitz_doc(src_path, password)
    values = field_values or {}
    additions = new_fields or []
    updated = 0
    created = 0
    try:
        for page in doc:
            for w in page.widgets():
                if w.field_name in values:
                    val = values[w.field_name]
                    if w.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                        w.field_value = bool(val) and str(val).lower() not in ("false", "0", "off", "")
                    else:
                        w.field_value = "" if val is None else str(val)
                    w.update()
                    updated += 1

        for nf in additions:
            pno = int(nf.get("page", 1)) - 1
            if pno < 0 or pno >= len(doc):
                continue
            page = doc[pno]
            pw, ph = page.rect.width, page.rect.height
            x0, y0 = page.rect.x0, page.rect.y0
            x = x0 + float(nf.get("x", 0.1)) * pw
            y = y0 + float(nf.get("y", 0.1)) * ph
            w_pt = max(18.0, float(nf.get("width", 0.22)) * pw)
            h_pt = max(16.0, float(nf.get("height", 0.04)) * ph)

            widget = fitz.Widget()
            widget.rect = fitz.Rect(x, y, x + w_pt, y + h_pt)
            widget.field_name = str(nf.get("name") or f"field_{pno + 1}_{created + 1}")
            kind = str(nf.get("kind", "text")).lower()
            widget.border_color = (0.35, 0.38, 0.45)
            widget.border_width = 1.0
            widget.fill_color = (0.97, 0.98, 1.0)

            if kind == "checkbox":
                widget.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
                widget.field_value = bool(nf.get("defaultValue", False))
            elif kind == "dropdown":
                widget.field_type = fitz.PDF_WIDGET_TYPE_COMBOBOX
                opts = [str(o).strip() for o in (nf.get("options") or ["Option 1", "Option 2"]) if str(o).strip()]
                widget.choice_values = opts or ["Option 1"]
                widget.field_value = str(nf.get("defaultValue") or widget.choice_values[0])
                widget.text_fontsize = 11
            else:
                widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                widget.field_value = str(nf.get("defaultValue") or "")
                widget.text_fontsize = 11

            page.add_widget(widget)
            created += 1

        if flatten and hasattr(doc, "bake"):
            doc.bake(annots=False, widgets=True)

        doc.save(str(out_path), garbage=3, deflate=True)
        return {
            "pages": len(doc),
            "fields_updated": updated,
            "fields_created": created,
            "flattened": flatten,
        }
    finally:
        doc.close()


def scan_to_pdf(
    image_files: list[Path],
    out_path: Path,
    *,
    filter_mode: str = "magic",
    rotations: list[int] | None = None,
) -> dict[str, Any]:
    """Enhance document photos/scans and combine them into a clean PDF."""
    if not image_files:
        raise PdfProcessingError("Capture or upload at least one scanned page image.")

    doc = fitz.open()
    temp_imgs: list[Path] = []
    try:
        for idx, path in enumerate(image_files):
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                rot = rotations[idx] % 360 if rotations and idx < len(rotations) else 0
                if rot:
                    im = im.rotate(-rot, expand=True)
                arr = np.array(im)

            bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            if filter_mode == "bw":
                gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                enhanced = cv2.adaptiveThreshold(
                    gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 25, 11
                )
                out_img = Image.fromarray(enhanced).convert("RGB")
            elif filter_mode == "grayscale":
                gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
                out_img = Image.fromarray(clahe.apply(gray)).convert("RGB")
            elif filter_mode == "magic":
                # Auto contrast + mild unsharp mask for clean white background document look
                lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
                l, a, b = cv2.split(lab)
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                l2 = clahe.apply(l)
                merged = cv2.cvtColor(cv2.merge((l2, a, b)), cv2.COLOR_LAB2BGR)
                blurred = cv2.GaussianBlur(merged, (0, 0), 1.5)
                sharp = cv2.addWeighted(merged, 1.3, blurred, -0.3, 0)
                out_img = Image.fromarray(cv2.cvtColor(sharp, cv2.COLOR_BGR2RGB))
            else:
                out_img = Image.fromarray(arr)

            tmp_jpg = out_path.parent / f"_scan_{idx}.jpg"
            out_img.save(tmp_jpg, format="JPEG", quality=90)
            temp_imgs.append(tmp_jpg)

            w_px, h_px = out_img.size
            pw = 595.0 if h_px >= w_px else 842.0
            ph = 842.0 if h_px >= w_px else 595.0
            margin = 16.0
            scale = min((pw - 2 * margin) / w_px, (ph - 2 * margin) / h_px)
            dw, dh = w_px * scale, h_px * scale
            page = doc.new_page(width=pw, height=ph)
            page.insert_image(
                fitz.Rect((pw - dw) / 2, (ph - dh) / 2, (pw + dw) / 2, (ph + dh) / 2),
                filename=str(tmp_jpg),
            )

        doc.save(str(out_path), garbage=3, deflate=True)
        return {"pages_scanned": len(image_files), "filter": filter_mode}
    finally:
        doc.close()
        for f in temp_imgs:
            f.unlink(missing_ok=True)
