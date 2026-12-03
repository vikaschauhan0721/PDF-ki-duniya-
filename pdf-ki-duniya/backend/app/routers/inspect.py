"""Inspection and page-rendering endpoints for live PDF previews and interactive tools."""
from __future__ import annotations

import base64
import shutil
from pathlib import Path
from typing import Any

import fitz
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from ..config import JOBS_DIR
from ..services.common import PdfProcessingError, create_job_dir, open_fitz_doc, safe_filename
from ..services.pdf_edit import inspect_pdf_forms

router = APIRouter(prefix="/api", tags=["inspect"])


@router.post("/inspect")
async def inspect_pdf_file(
    file: UploadFile = File(...),
    password: str = Form(""),
    include_thumbnails: bool = Form(True),
    max_thumbnails: int = Form(40),
) -> dict[str, Any]:
    """Inspect uploaded PDF metadata, page geometry, form fields, and thumbnails."""
    job_id, job_dir = create_job_dir()
    src_path = job_dir / safe_filename(file.filename)
    try:
        src_path.write_bytes(await file.read())
        raw_doc = fitz.open(str(src_path))
        is_encrypted = bool(raw_doc.needs_pass)
        if is_encrypted:
            if not password or not raw_doc.authenticate(password):
                raw_doc.close()
                return {
                    "filename": safe_filename(file.filename),
                    "file_size": src_path.stat().st_size,
                    "is_encrypted": True,
                    "locked": True,
                    "page_count": 0,
                    "has_text": False,
                    "pages": [],
                    "form_fields": [],
                }
        doc = raw_doc
        try:
            page_count = len(doc)
            has_text = any(len(doc[i].get_text("text").strip()) > 10 for i in range(min(page_count, 5)))
            pages_info: list[dict[str, Any]] = []
            for idx in range(page_count):
                page = doc[idx]
                thumb_b64 = None
                if include_thumbnails and idx < max_thumbnails:
                    scale = min(0.35, 190.0 / max(1.0, page.rect.width))
                    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                    thumb_b64 = "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")
                pages_info.append(
                    {
                        "page": idx + 1,
                        "width": round(page.rect.width, 1),
                        "height": round(page.rect.height, 1),
                        "rotation": page.rotation,
                        "thumbnail": thumb_b64,
                    }
                )
        finally:
            doc.close()

        forms = inspect_pdf_forms(src_path, password or None)
        return {
            "filename": safe_filename(file.filename),
            "file_size": src_path.stat().st_size,
            "is_encrypted": is_encrypted,
            "locked": False,
            "page_count": page_count,
            "has_text": has_text,
            "pages": pages_info,
            "form_fields": forms["fields"],
        }
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to inspect PDF: {exc}") from exc
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


@router.post("/render-page")
async def render_pdf_page(
    file: UploadFile = File(...),
    page: int = Form(1),
    dpi: int = Form(144),
    password: str = Form(""),
) -> Response:
    """Render a single PDF page to PNG bytes for interactive visual tools."""
    _, job_dir = create_job_dir()
    src_path = job_dir / safe_filename(file.filename)
    try:
        src_path.write_bytes(await file.read())
        doc = open_fitz_doc(src_path, password or None)
        try:
            if page < 1 or page > len(doc):
                raise PdfProcessingError(f"Page {page} out of range (1..{len(doc)}).")
            clamped_dpi = max(60, min(240, dpi))
            mat = fitz.Matrix(clamped_dpi / 72.0, clamped_dpi / 72.0)
            pix = doc[page - 1].get_pixmap(matrix=mat, alpha=False)
            png_bytes = pix.tobytes("png")
            return Response(content=png_bytes, media_type="image/png")
        finally:
            doc.close()
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)
