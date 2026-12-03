"""PDF optimization services: compression, OCR searchable text layer, and PDF/A archival conversion."""
from __future__ import annotations

import io
import subprocess
from pathlib import Path
from typing import Any

import fitz
import numpy as np
import pikepdf
from PIL import Image, ImageCms

from ..config import find_ghostscript_executable
from .common import PdfProcessingError, open_fitz_doc, stem_of

_OCR_ENGINE = None


def _get_ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


_COMPRESSION_PROFILES: dict[str, dict[str, Any]] = {
    "extreme": {"dpi_threshold": 110, "dpi_target": 72, "quality": 45},
    "recommended": {"dpi_threshold": 180, "dpi_target": 120, "quality": 72},
    "less": {"dpi_threshold": 260, "dpi_target": 180, "quality": 88},
}


def compress_pdf(
    src_path: Path,
    out_path: Path,
    *,
    level: str = "recommended",
    password: str | None = None,
) -> dict[str, Any]:
    """Compress a PDF by downsampling embedded images and pruning redundant objects."""
    profile = _COMPRESSION_PROFILES.get(level)
    if profile is None:
        raise PdfProcessingError(f"Unsupported compression level '{level}'.")

    orig_size = src_path.stat().st_size
    doc = open_fitz_doc(src_path, password)
    try:
        page_count = len(doc)
        if hasattr(doc, "rewrite_images"):
            doc.rewrite_images(
                dpi_threshold=profile["dpi_threshold"],
                dpi_target=profile["dpi_target"],
                quality=profile["quality"],
                lossy=True,
                lossless=True,
                bitonal=True,
                set_to_gray=(level == "extreme"),
            )
        if hasattr(doc, "subset_fonts"):
            try:
                doc.subset_fonts()
            except Exception:
                pass

        doc.save(
            str(out_path),
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
        )
    finally:
        doc.close()

    new_size = out_path.stat().st_size
    # If input was already maximally compressed and extreme mode didn't shrink it, keep original when smaller.
    kept_original = False
    if new_size > orig_size and not password:
        out_path.write_bytes(src_path.read_bytes())
        new_size = orig_size
        kept_original = True

    saved_bytes = max(0, orig_size - new_size)
    saved_pct = round((saved_bytes / orig_size) * 100, 1) if orig_size > 0 else 0.0
    return {
        "level": level,
        "pages": page_count,
        "original_bytes": orig_size,
        "compressed_bytes": new_size,
        "saved_bytes": saved_bytes,
        "saved_percent": saved_pct,
        "already_optimal": kept_original,
    }


def ocr_pdf(
    src_path: Path,
    out_dir: Path,
    *,
    mode: str = "auto",
    include_txt: bool = False,
    password: str | None = None,
) -> tuple[list[Path], dict[str, Any]]:
    """Run offline OCR on PDF pages and embed an invisible searchable text layer."""
    if mode not in ("auto", "force"):
        raise PdfProcessingError("OCR mode must be 'auto' or 'force'.")

    engine = _get_ocr_engine()
    doc = open_fitz_doc(src_path, password)
    base = stem_of(src_path.name)
    out_pdf = out_dir / f"{base}_ocr.pdf"
    extracted_pages: list[str] = []
    pages_ocred = 0
    total_words = 0
    dpi = 200
    scale = 72.0 / dpi

    try:
        total_pages = len(doc)
        for pno, page in enumerate(doc):
            existing = page.get_text("text").strip()
            if mode == "auto" and len(existing) >= 20:
                extracted_pages.append(f"--- Page {pno + 1} (existing text) ---\n{existing}")
                total_words += len(existing.split())
                continue

            pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            ocr_result, _ = engine(img)

            page_lines: list[str] = []
            if ocr_result:
                pages_ocred += 1
                for item in ocr_result:
                    box, text, _score = item
                    clean = str(text or "").strip()
                    if not clean:
                        continue
                    page_lines.append(clean)
                    total_words += len(clean.split())

                    # box is [[x0,y0], [x1,y0], [x1,y1], [x0,y1]] in pixel coords
                    xs = [pt[0] for pt in box]
                    ys = [pt[1] for pt in box]
                    x_pt = min(xs) * scale + page.rect.x0
                    y_bottom_pt = max(ys) * scale + page.rect.y0
                    box_h_pt = max(6.0, (max(ys) - min(ys)) * scale)
                    fontsize = max(5.0, min(72.0, box_h_pt * 0.85))
                    baseline_y = y_bottom_pt - (fontsize * 0.15)
                    try:
                        page.insert_text(
                            fitz.Point(x_pt, baseline_y),
                            clean,
                            fontsize=fontsize,
                            fontname="helv",
                            render_mode=3,  # invisible searchable text layer
                        )
                    except Exception:
                        # Fallback to ASCII-safe characters if font encoding rejects a glyph
                        safe_txt = clean.encode("latin-1", "replace").decode("latin-1")
                        page.insert_text(
                            fitz.Point(x_pt, baseline_y),
                            safe_txt,
                            fontsize=fontsize,
                            fontname="helv",
                            render_mode=3,
                        )
            else:
                pages_ocred += 1

            extracted_pages.append(f"--- Page {pno + 1} (OCR) ---\n" + "\n".join(page_lines))

        doc.save(str(out_pdf), garbage=3, deflate=True)
    finally:
        doc.close()

    full_text = "\n\n".join(extracted_pages)
    outputs = [out_pdf]
    if include_txt:
        txt_path = out_dir / f"{base}_ocr.txt"
        txt_path.write_text(full_text, encoding="utf-8")
        outputs.append(txt_path)

    preview = full_text[:1200] + ("..." if len(full_text) > 1200 else "")
    return outputs, {
        "total_pages": total_pages,
        "pages_ocred": pages_ocred,
        "words_recognized": total_words,
        "mode": mode,
        "text_preview": preview,
    }


def _srgb_icc_bytes() -> bytes:
    """Generate a valid sRGB ICC profile using Pillow's LittleCMS integration."""
    profile = ImageCms.createProfile("sRGB")
    cms_profile = ImageCms.ImageCmsProfile(profile)
    return cms_profile.tobytes()


def convert_to_pdfa(
    src_path: Path,
    out_path: Path,
    *,
    conformance: str = "2b",
    password: str | None = None,
) -> dict[str, Any]:
    """Convert a PDF into ISO-archival PDF/A-1b or PDF/A-2b structure."""
    part = "1" if conformance.lower().startswith("1") else "2"
    conf_letter = "B"

    # Prepare an unlocked normalized intermediate if source has password or needs flattening.
    temp_unlocked = out_path.parent / f"_unlocked_{out_path.name}"
    src_for_pdfa = src_path
    doc = open_fitz_doc(src_path, password)
    try:
        page_count = len(doc)
        doc.save(str(temp_unlocked), garbage=3, deflate=True)
        src_for_pdfa = temp_unlocked
    finally:
        doc.close()

    gs_bin = find_ghostscript_executable()
    if gs_bin:
        cmd = [
            gs_bin,
            f"-dPDFA={part}",
            "-dBATCH",
            "-dNOPAUSE",
            "-sColorConversionStrategy=RGB",
            "-sProcessColorModel=DeviceRGB",
            "-dPDFACompatibilityPolicy=1",
            "-sDEVICE=pdfwrite",
            f"-sOutputFile={out_path}",
            str(src_for_pdfa),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
            temp_unlocked.unlink(missing_ok=True)
            return {
                "standard": f"PDF/A-{part}{conf_letter.lower()}",
                "engine": "ghostscript",
                "pages": page_count,
            }

    # Pikepdf pure-Python PDF/A structural normalization (sRGB OutputIntent + ISO 19005 XMP)
    try:
        with pikepdf.open(str(src_for_pdfa)) as pdf:
            icc_bytes = _srgb_icc_bytes()
            icc_stream = pikepdf.Stream(pdf, icc_bytes)
            icc_stream["/N"] = 3
            icc_stream["/Alternate"] = pikepdf.Name("/DeviceRGB")

            output_intent = pikepdf.Dictionary(
                {
                    "/Type": pikepdf.Name("/OutputIntent"),
                    "/S": pikepdf.Name("/GTS_PDFA1"),
                    "/OutputConditionIdentifier": pikepdf.String("sRGB IEC61966-2.1"),
                    "/Info": pikepdf.String("sRGB IEC61966-2.1"),
                    "/RegistryName": pikepdf.String("http://www.color.org"),
                    "/DestOutputProfile": icc_stream,
                }
            )
            pdf.Root["/OutputIntents"] = pikepdf.Array([output_intent])

            # Remove prohibited interactive JavaScript / OpenAction triggers for archival compliance.
            for key in ("/OpenAction", "/AA"):
                if key in pdf.Root:
                    del pdf.Root[key]
            if "/Names" in pdf.Root and "/JavaScript" in pdf.Root["/Names"]:
                del pdf.Root["/Names"]["/JavaScript"]

            with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
                title = str(pdf.docinfo.get("/Title") or stem_of(src_path.name))
                meta["dc:title"] = title
                meta["pdf:Producer"] = "PDF Ki Duniya (pikepdf)"
                meta["xmp:CreatorTool"] = "PDF Ki Duniya Archiver"
                meta["pdfaid:part"] = part
                meta["pdfaid:conformance"] = conf_letter

            pdf.save(
                str(out_path),
                min_version="1.4" if part == "1" else "1.7",
                object_stream_mode=(
                    pikepdf.ObjectStreamMode.disable
                    if part == "1"
                    else pikepdf.ObjectStreamMode.preserve
                ),
            )
    finally:
        temp_unlocked.unlink(missing_ok=True)

    return {
        "standard": f"PDF/A-{part}{conf_letter.lower()}",
        "engine": "pikepdf-archival",
        "pages": page_count,
    }
