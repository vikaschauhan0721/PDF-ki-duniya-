"""Document and image conversion services: to-PDF and from-PDF."""
from __future__ import annotations

import csv
import html as html_lib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import fitz
import openpyxl
import pdfplumber
import pymupdf4llm
from bs4 import BeautifulSoup
from docx import Document as DocxDocument
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageOps
from pptx import Presentation
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER, landscape as rl_landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..config import detect_windows_office, find_browser_executable, find_soffice_executable
from .common import PdfProcessingError, open_fitz_doc, parse_page_spec, stem_of
from .pdf_optimize import ocr_pdf


def images_to_pdf(
    files: list[Path],
    out_dir: Path,
    *,
    page_size: str = "A4",
    orientation: str = "auto",
    margin: str = "small",
    merge_all: bool = True,
) -> tuple[list[Path], dict[str, Any]]:
    """Convert JPG/PNG/WebP/BMP/TIFF images into one or multiple PDF files."""
    if not files:
        raise PdfProcessingError("Upload at least one image file.")

    margin_map = {"none": 0.0, "small": 20.0, "big": 48.0}
    margin_pt = margin_map.get(margin, 20.0)
    size_map = {"a4": (595.0, 842.0), "letter": (612.0, 792.0)}

    def add_image_page(target_doc: fitz.Document, img_path: Path) -> None:
        try:
            with Image.open(img_path) as im:
                im = ImageOps.exif_transpose(im)
                if im.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    if im.mode == "P":
                        im = im.convert("RGBA")
                    bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
                    im = bg
                elif im.mode != "RGB":
                    im = im.convert("RGB")
                w_px, h_px = im.size
                tmp_jpg = out_dir / f"_img_{img_path.stem}_{id(im)}.jpg"
                im.save(tmp_jpg, format="JPEG", quality=92)
        except Exception as exc:
            raise PdfProcessingError(f"Could not read image '{img_path.name}': {exc}") from exc

        try:
            if page_size.lower() == "fit":
                pw = float(w_px) * 72.0 / 96.0 + (2 * margin_pt)
                ph = float(h_px) * 72.0 / 96.0 + (2 * margin_pt)
            else:
                pw, ph = size_map.get(page_size.lower(), (595.0, 842.0))
                if orientation == "landscape" or (orientation == "auto" and w_px > h_px):
                    pw, ph = max(pw, ph), min(pw, ph)
                elif orientation == "portrait":
                    pw, ph = min(pw, ph), max(pw, ph)

            page = target_doc.new_page(width=pw, height=ph)
            avail_w = max(10.0, pw - 2 * margin_pt)
            avail_h = max(10.0, ph - 2 * margin_pt)
            scale = min(avail_w / w_px, avail_h / h_px)
            draw_w = w_px * scale
            draw_h = h_px * scale
            x0 = (pw - draw_w) / 2.0
            y0 = (ph - draw_h) / 2.0
            page.insert_image(fitz.Rect(x0, y0, x0 + draw_w, y0 + draw_h), filename=str(tmp_jpg))
        finally:
            tmp_jpg.unlink(missing_ok=True)

    outputs: list[Path] = []
    if merge_all:
        doc = fitz.open()
        try:
            for img in files:
                add_image_page(doc, img)
            dest = out_dir / f"{stem_of(files[0].name)}_images.pdf"
            doc.save(str(dest), garbage=3, deflate=True)
            outputs.append(dest)
        finally:
            doc.close()
    else:
        for img in files:
            doc = fitz.open()
            try:
                add_image_page(doc, img)
                dest = out_dir / f"{stem_of(img.name)}.pdf"
                doc.save(str(dest), garbage=3, deflate=True)
                outputs.append(dest)
            finally:
                doc.close()

    return outputs, {
        "images_converted": len(files),
        "output_pdfs": len(outputs),
        "page_size": page_size,
    }


def pdf_to_images(
    src_path: Path,
    out_dir: Path,
    *,
    mode: str = "pages",
    image_format: str = "jpg",
    dpi: int = 150,
    pages_spec: str = "all",
    password: str | None = None,
) -> tuple[list[Path], dict[str, Any]]:
    """Render PDF pages as JPG/PNG or extract embedded images."""
    fmt = "png" if image_format.lower() == "png" else "jpg"
    dpi = max(72, min(300, int(dpi)))
    doc = open_fitz_doc(src_path, password)
    base = stem_of(src_path.name)
    outputs: list[Path] = []
    try:
        targets = parse_page_spec(pages_spec, len(doc))
        if mode == "extract":
            seen_xrefs: set[int] = set()
            img_counter = 0
            for idx in targets:
                for info in doc[idx].get_images(full=True):
                    xref = info[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    extracted = doc.extract_image(xref)
                    ext = extracted.get("ext", "png")
                    raw = extracted["image"]
                    img_counter += 1
                    dest = out_dir / f"{base}_img_{img_counter}.{ext}"
                    dest.write_bytes(raw)
                    outputs.append(dest)
            if not outputs:
                raise PdfProcessingError(
                    "No embedded raster images found in the selected pages. Try 'Convert every page to JPG' mode instead."
                )
        else:
            mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
            for idx in targets:
                pix = doc[idx].get_pixmap(matrix=mat, alpha=False)
                dest = out_dir / f"{base}_page_{idx + 1}.{fmt}"
                if fmt == "jpg":
                    pix.pil_save(str(dest), format="JPEG", quality=90)
                else:
                    pix.save(str(dest))
                outputs.append(dest)
        return outputs, {
            "mode": mode,
            "format": fmt,
            "dpi": dpi,
            "images_created": len(outputs),
        }
    finally:
        doc.close()


def pdf_to_word(
    src_path: Path,
    out_path: Path,
    *,
    pages_spec: str = "all",
    ocr_if_scanned: bool = False,
    password: str | None = None,
) -> dict[str, Any]:
    """Convert PDF into an editable DOCX document."""
    from pdf2docx import Converter

    doc = open_fitz_doc(src_path, password)
    working_pdf = out_path.parent / f"_src_{stem_of(src_path.name)}.pdf"
    used_ocr = False
    try:
        targets = parse_page_spec(pages_spec, len(doc))
        subset = fitz.open()
        try:
            for idx in targets:
                subset.insert_pdf(doc, from_page=idx, to_page=idx)
            has_text = any(len(p.get_text("text").strip()) > 10 for p in subset)
            subset.save(str(working_pdf), garbage=3, deflate=True)
        finally:
            subset.close()
    finally:
        doc.close()

    try:
        if ocr_if_scanned and not has_text:
            ocr_outputs, _ = ocr_pdf(working_pdf, out_path.parent, mode="force")
            working_pdf = ocr_outputs[0]
            used_ocr = True

        cv = Converter(str(working_pdf))
        try:
            cv.convert(str(out_path))
        finally:
            cv.close()
    finally:
        if working_pdf.exists() and working_pdf.parent == out_path.parent:
            working_pdf.unlink(missing_ok=True)

    return {
        "pages_converted": len(targets),
        "ocr_applied": used_ocr,
    }


def pdf_to_pptx(
    src_path: Path,
    out_path: Path,
    *,
    mode: str = "editable",
    pages_spec: str = "all",
    password: str | None = None,
) -> dict[str, Any]:
    """Convert PDF pages into editable PowerPoint (.pptx) slides."""
    doc = open_fitz_doc(src_path, password)
    prs = Presentation()
    tmp_imgs: list[Path] = []
    try:
        targets = parse_page_spec(pages_spec, len(doc))
        first_rect = doc[targets[0]].rect
        prs.slide_width = Inches(max(4.0, min(20.0, first_rect.width / 72.0)))
        prs.slide_height = Inches(max(3.0, min(15.0, first_rect.height / 72.0)))
        blank_layout = prs.slide_layouts[6]

        for idx in targets:
            page = doc[idx]
            slide = prs.slides.add_slide(blank_layout)
            pw, ph = page.rect.width, page.rect.height
            sw_in = prs.slide_width.inches
            sh_in = prs.slide_height.inches

            if mode == "visual":
                pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
                img_file = out_path.parent / f"_slide_{idx}.png"
                pix.save(str(img_file))
                tmp_imgs.append(img_file)
                slide.shapes.add_picture(str(img_file), Inches(0), Inches(0), prs.slide_width, prs.slide_height)
                notes_text = page.get_text("text").strip()
                if notes_text:
                    slide.notes_slide.notes_text_frame.text = notes_text
            else:
                # Editable mode: extract page images + positioned text blocks
                for img_idx, img_info in enumerate(page.get_image_info(xrefs=True)):
                    xref = img_info.get("xref")
                    bbox = img_info.get("bbox")
                    if not xref or not bbox:
                        continue
                    try:
                        extracted = doc.extract_image(xref)
                        img_file = out_path.parent / f"_p{idx}_img{img_idx}.{extracted.get('ext', 'png')}"
                        img_file.write_bytes(extracted["image"])
                        tmp_imgs.append(img_file)
                        left = Inches((bbox[0] / pw) * sw_in)
                        top = Inches((bbox[1] / ph) * sh_in)
                        width = Inches(max(0.2, ((bbox[2] - bbox[0]) / pw) * sw_in))
                        height = Inches(max(0.2, ((bbox[3] - bbox[1]) / ph) * sh_in))
                        slide.shapes.add_picture(str(img_file), left, top, width=width, height=height)
                    except Exception:
                        pass

                blocks = page.get_text("dict").get("blocks", [])
                for b in blocks:
                    if b.get("type") != 0:
                        continue
                    bbox = b.get("bbox", [0, 0, pw, ph])
                    lines_txt: list[str] = []
                    avg_size = 12.0
                    sizes: list[float] = []
                    for line in b.get("lines", []):
                        spans = line.get("spans", [])
                        txt = "".join(s.get("text", "") for s in spans).strip()
                        if txt:
                            lines_txt.append(txt)
                        for s in spans:
                            if s.get("size"):
                                sizes.append(float(s["size"]))
                    text_val = "\n".join(lines_txt).strip()
                    if not text_val:
                        continue
                    if sizes:
                        avg_size = max(8.0, min(40.0, sum(sizes) / len(sizes)))

                    left = Inches(max(0.0, (bbox[0] / pw) * sw_in))
                    top = Inches(max(0.0, (bbox[1] / ph) * sh_in))
                    width = Inches(max(0.8, ((bbox[2] - bbox[0]) / pw) * sw_in + 0.15))
                    height = Inches(max(0.3, ((bbox[3] - bbox[1]) / ph) * sh_in + 0.1))
                    tb = slide.shapes.add_textbox(left, top, width, height)
                    tf = tb.text_frame
                    tf.word_wrap = True
                    p = tf.paragraphs[0]
                    p.text = text_val
                    p.font.size = Pt(avg_size)

        prs.save(str(out_path))
        return {"slides_created": len(targets), "mode": mode}
    finally:
        doc.close()
        for f in tmp_imgs:
            f.unlink(missing_ok=True)


def pdf_to_excel(
    src_path: Path,
    out_path: Path,
    *,
    one_sheet: bool = False,
    pages_spec: str = "all",
    password: str | None = None,
) -> dict[str, Any]:
    """Extract tables (or structured rows) from a PDF into an XLSX workbook."""
    doc = open_fitz_doc(src_path, password)
    unlocked_pdf = out_path.parent / f"_excel_src_{stem_of(src_path.name)}.pdf"
    try:
        targets = parse_page_spec(pages_spec, len(doc))
        subset = fitz.open()
        try:
            for idx in targets:
                subset.insert_pdf(doc, from_page=idx, to_page=idx)
            subset.save(str(unlocked_pdf), garbage=3, deflate=True)
        finally:
            subset.close()
    finally:
        doc.close()

    wb = openpyxl.Workbook()
    # Remove default sheet after populating sheets
    default_ws = wb.active
    tables_found = 0
    rows_written = 0
    header_fill = PatternFill(start_color="F3F4F6", end_color="F3F4F6", fill_type="solid")
    header_font = Font(bold=True)

    try:
        with pdfplumber.open(str(unlocked_pdf)) as plumber_pdf:
            combined_ws = wb.create_sheet("All_Data") if one_sheet else None
            for p_idx, p_page in enumerate(plumber_pdf.pages, start=1):
                extracted = p_page.extract_tables() or []
                if not extracted:
                    # Fallback to whitespace-split lines if PDF lacks grid lines
                    txt = (p_page.extract_text() or "").strip()
                    if txt:
                        extracted = [[re.split(r"\s{2,}|\t", line.strip()) for line in txt.splitlines() if line.strip()]]

                for t_idx, table in enumerate(extracted, start=1):
                    clean_rows = [
                        [("" if cell is None else str(cell).strip()) for cell in row]
                        for row in table
                        if row and any(cell is not None and str(cell).strip() for cell in row)
                    ]
                    if not clean_rows:
                        continue
                    tables_found += 1
                    ws = combined_ws if one_sheet else wb.create_sheet(f"P{p_idx}_T{t_idx}"[:31])
                    if one_sheet and ws.max_row > 1:
                        ws.append([])
                    for r_i, row in enumerate(clean_rows):
                        ws.append(row)
                        rows_written += 1
                        if r_i == 0:
                            for cell in ws[ws.max_row]:
                                cell.fill = header_fill
                                cell.font = header_font

        if tables_found == 0:
            ws = wb.create_sheet("Extracted_Text")
            ws.append(["Page", "Content"])
            ws["A1"].font = header_font
            ws["B1"].font = header_font
            with pdfplumber.open(str(unlocked_pdf)) as plumber_pdf:
                for p_idx, p_page in enumerate(plumber_pdf.pages, start=1):
                    ws.append([p_idx, (p_page.extract_text() or "").strip()])
                    rows_written += 1

        if default_ws in wb.worksheets and len(wb.worksheets) > 1:
            wb.remove(default_ws)
        for sheet in wb.worksheets:
            for col in sheet.columns:
                max_len = max((len(str(c.value or "")) for c in col), default=8)
                sheet.column_dimensions[col[0].column_letter].width = min(60, max(10, max_len + 3))

        wb.save(str(out_path))
    finally:
        unlocked_pdf.unlink(missing_ok=True)

    return {
        "pages_scanned": len(targets),
        "tables_extracted": tables_found,
        "rows_written": rows_written,
    }


def pdf_to_markdown(
    src_path: Path,
    out_path: Path,
    *,
    pages_spec: str = "all",
    password: str | None = None,
) -> dict[str, Any]:
    """Convert PDF content into structured Markdown preserving headings, lists, and tables."""
    doc = open_fitz_doc(src_path, password)
    try:
        targets = parse_page_spec(pages_spec, len(doc))
        md_text = pymupdf4llm.to_markdown(doc, pages=targets)
        out_path.write_text(md_text, encoding="utf-8")
        return {
            "pages_converted": len(targets),
            "characters": len(md_text),
            "markdown_preview": md_text[:3000],
        }
    finally:
        doc.close()


def _try_libreoffice_to_pdf(src_path: Path, out_path: Path) -> bool:
    soffice = find_soffice_executable()
    if not soffice:
        return False
    proc = subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_path.parent), str(src_path)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    generated = out_path.parent / f"{src_path.stem}.pdf"
    if proc.returncode == 0 and generated.is_file() and generated.stat().st_size > 0:
        if generated != out_path:
            generated.replace(out_path)
        return True
    return False


def _try_windows_office_com_to_pdf(src_path: Path, out_path: Path, kind: str) -> bool:
    if os.name != "nt":
        return False
    office = detect_windows_office()
    if not office.get(kind):
        return False

    script = f"""
import sys, pythoncom, win32com.client
pythoncom.CoInitialize()
src, dst, kind = sys.argv[1], sys.argv[2], sys.argv[3]
app = None
doc = None
try:
    if kind == "word":
        app = win32com.client.DispatchEx("Word.Application")
        app.Visible = False
        app.DisplayAlerts = 0
        doc = app.Documents.Open(src, ReadOnly=True)
        doc.SaveAs2(dst, FileFormat=17)
    elif kind == "excel":
        app = win32com.client.DispatchEx("Excel.Application")
        app.Visible = False
        app.DisplayAlerts = False
        doc = app.Workbooks.Open(src, ReadOnly=True)
        doc.ExportAsFixedFormat(0, dst)
    elif kind == "powerpoint":
        app = win32com.client.DispatchEx("PowerPoint.Application")
        doc = app.Presentations.Open(src, ReadOnly=1, Untitled=0, WithWindow=0)
        doc.SaveAs(dst, 32)
finally:
    if doc is not None:
        try: doc.Close(False)
        except Exception: pass
    if app is not None:
        try: app.Quit()
        except Exception: pass
    pythoncom.CoUninitialize()
"""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(src_path.resolve()), str(out_path.resolve()), kind],
            capture_output=True,
            text=True,
            timeout=45,
        )
        return proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0
    except Exception:
        return False


def _fallback_office_to_pdf(src_path: Path, out_path: Path, ext: str) -> str:
    styles = getSampleStyleSheet()
    story: list[Any] = []

    if ext == ".docx":
        doc_in = DocxDocument(str(src_path))
        pdf_doc = SimpleDocTemplate(str(out_path), pagesize=A4)
        for p in doc_in.paragraphs:
            txt = html_lib.escape(p.text.strip())
            if not txt:
                story.append(Spacer(1, 6))
                continue
            style_name = p.style.name.lower() if p.style else ""
            if "heading 1" in style_name or "title" in style_name:
                story.append(Paragraph(txt, styles["Heading1"]))
            elif "heading 2" in style_name:
                story.append(Paragraph(txt, styles["Heading2"]))
            elif "heading" in style_name:
                story.append(Paragraph(txt, styles["Heading3"]))
            else:
                story.append(Paragraph(txt, styles["BodyText"]))
            story.append(Spacer(1, 4))

        for table in doc_in.tables:
            data = [[html_lib.escape(c.text.strip()) for c in row.cells] for row in table.rows]
            if data:
                tbl = Table(data, repeatRows=1)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3F4F6")),
                            ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ]
                    )
                )
                story.append(tbl)
                story.append(Spacer(1, 10))
        if not story:
            story.append(Paragraph("(Empty Word document)", styles["BodyText"]))
        pdf_doc.build(story)
        return "python-docx-reportlab"

    if ext in (".xlsx", ".csv"):
        pdf_doc = SimpleDocTemplate(str(out_path), pagesize=rl_landscape(A4))
        if ext == ".csv":
            with open(src_path, "r", encoding="utf-8-sig", newline="") as fh:
                sheets = [("CSV", list(csv.reader(fh)))]
        else:
            wb = openpyxl.load_workbook(str(src_path), data_only=True)
            sheets = [
                (name, [[("" if v is None else str(v)) for v in row] for row in wb[name].iter_rows(values_only=True)])
                for name in wb.sheetnames
            ]
        for s_name, rows in sheets:
            story.append(Paragraph(html_lib.escape(s_name), styles["Heading2"]))
            story.append(Spacer(1, 6))
            clean_rows = [r for r in rows if any(cell.strip() for cell in r)]
            if clean_rows:
                max_cols = max(len(r) for r in clean_rows)
                norm = [
                    [Paragraph(html_lib.escape(c), styles["BodyText"]) for c in (r + [""] * (max_cols - len(r)))]
                    for r in clean_rows[:300]
                ]
                tbl = Table(norm, repeatRows=1)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3F4F6")),
                            ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ]
                    )
                )
                story.append(tbl)
                story.append(Spacer(1, 12))
        if not story:
            story.append(Paragraph("(Empty spreadsheet)", styles["BodyText"]))
        pdf_doc.build(story)
        return "openpyxl-reportlab"

    if ext == ".pptx":
        prs = Presentation(str(src_path))
        doc_out = fitz.open()
        try:
            sw = max(400.0, prs.slide_width.pt)
            sh = max(300.0, prs.slide_height.pt)
            for slide in prs.slides:
                page = doc_out.new_page(width=sw, height=sh)
                for shape in slide.shapes:
                    x0 = getattr(shape.left, "pt", 20.0)
                    y0 = getattr(shape.top, "pt", 20.0)
                    w = getattr(shape.width, "pt", 200.0)
                    h = getattr(shape.height, "pt", 60.0)
                    rect = fitz.Rect(x0, y0, x0 + w, y0 + h)
                    if shape.has_text_frame:
                        txt = shape.text_frame.text.strip()
                        if txt:
                            page.insert_textbox(rect, txt, fontsize=14, fontname="helv")
                    elif getattr(shape, "shape_type", None) == 13:  # PICTURE
                        try:
                            page.insert_image(rect, stream=shape.image.blob)
                        except Exception:
                            pass
            if len(doc_out) == 0:
                doc_out.new_page(width=sw, height=sh)
            doc_out.save(str(out_path), garbage=3, deflate=True)
        finally:
            doc_out.close()
        return "python-pptx-pymupdf"

    raise PdfProcessingError(
        f"Legacy binary format '{ext}' requires LibreOffice or Microsoft Office to convert."
    )


def office_to_pdf(src_path: Path, out_path: Path, expected_kind: str) -> dict[str, Any]:
    """Convert Word, Excel, or PowerPoint files to PDF using native Office, LibreOffice, or Python fallback."""
    ext = src_path.suffix.lower()
    kind_exts = {
        "word": {".docx", ".doc"},
        "excel": {".xlsx", ".xls", ".csv"},
        "powerpoint": {".pptx", ".ppt"},
    }
    if ext not in kind_exts.get(expected_kind, set()):
        raise PdfProcessingError(f"Unsupported {expected_kind} file extension '{ext}'.")

    engine = ""
    if _try_windows_office_com_to_pdf(src_path, out_path, expected_kind):
        engine = f"ms-office-{expected_kind}"
    elif _try_libreoffice_to_pdf(src_path, out_path):
        engine = "libreoffice"
    else:
        engine = _fallback_office_to_pdf(src_path, out_path, ext)

    doc = fitz.open(str(out_path))
    try:
        pages = len(doc)
    finally:
        doc.close()
    return {"engine": engine, "pages": pages, "source_format": ext}


def html_to_pdf(
    out_path: Path,
    *,
    url: str | None = None,
    html_content: str | None = None,
    page_size: str = "A4",
    landscape: bool = False,
) -> dict[str, Any]:
    """Convert a webpage URL or HTML source into a formatted PDF."""
    target = (url or "").strip()
    raw_html = (html_content or "").strip()
    if not target and not raw_html:
        raise PdfProcessingError("Provide a webpage URL or HTML content to convert.")

    tmp_html: Path | None = None
    if target:
        if not re.match(r"^https?://", target, re.I):
            target = "https://" + target
        input_uri = target
    else:
        tmp_html = out_path.parent / "_input_page.html"
        tmp_html.write_text(raw_html, encoding="utf-8")
        input_uri = tmp_html.resolve().as_uri()

    browser = find_browser_executable()
    engine = "reportlab-fallback"
    try:
        if browser:
            user_data_dir = Path(tempfile.mkdtemp(prefix="pkd_edge_"))
            cmd = [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--user-data-dir={user_data_dir}",
                f"--print-to-pdf={out_path.resolve()}",
                input_uri,
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
                if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
                    engine = Path(browser).name
            except Exception:
                pass

        if engine == "reportlab-fallback":
            html_body = raw_html
            if not html_body and target:
                import httpx

                resp = httpx.get(target, follow_redirects=True, timeout=20.0)
                resp.raise_for_status()
                html_body = resp.text

            soup = BeautifulSoup(html_body, "lxml")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            ps = LETTER if page_size.lower() == "letter" else A4
            if landscape:
                ps = rl_landscape(ps)
            pdf_doc = SimpleDocTemplate(str(out_path), pagesize=ps)
            styles = getSampleStyleSheet()
            story: list[Any] = []
            if soup.title and soup.title.string:
                story.append(Paragraph(html_lib.escape(soup.title.string.strip()), styles["Heading1"]))
                story.append(Spacer(1, 8))
            for el in soup.find_all(["h1", "h2", "h3", "p", "li"]):
                txt = html_lib.escape(el.get_text(" ", strip=True))
                if not txt:
                    continue
                style = styles["Heading2"] if el.name in ("h1", "h2") else styles["BodyText"]
                prefix = "• " if el.name == "li" else ""
                story.append(Paragraph(prefix + txt, style))
                story.append(Spacer(1, 4))
            if not story:
                story.append(Paragraph(html_lib.escape(soup.get_text(" ", strip=True) or "(Empty HTML)"), styles["BodyText"]))
            pdf_doc.build(story)
    finally:
        if tmp_html:
            tmp_html.unlink(missing_ok=True)

    doc = fitz.open(str(out_path))
    try:
        pages = len(doc)
    finally:
        doc.close()
    return {"engine": engine, "pages": pages}
