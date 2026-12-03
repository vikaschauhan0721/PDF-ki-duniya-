"""Custom multi-step PDF workflow engine and preset persistence."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import WORKFLOWS_FILE, ensure_data_dirs
from .common import PdfProcessingError, stem_of
from .pdf_core import merge_pdfs, remove_pages, extract_pages, rotate_pdf, repair_pdf
from .pdf_optimize import compress_pdf, convert_to_pdfa, ocr_pdf
from .pdf_edit import add_page_numbers, add_watermark
from .pdf_security import protect_pdf, redact_pdf

BUILTIN_WORKFLOWS: list[dict[str, Any]] = [
    {
        "id": "archive-ready",
        "name": "Archive Ready (OCR + Compress + PDF/A)",
        "description": "Make scanned PDFs searchable, reduce file size, and convert to ISO PDF/A-2b.",
        "builtin": True,
        "steps": [
            {"tool": "ocr", "params": {"mode": "auto"}},
            {"tool": "compress", "params": {"level": "recommended"}},
            {"tool": "pdfa", "params": {"conformance": "2b"}},
        ],
    },
    {
        "id": "confidential-share",
        "name": "Confidential Share (Page Numbers + Watermark + Protect)",
        "description": "Number pages, stamp CONFIDENTIAL watermark, and lock with AES-256 password.",
        "builtin": True,
        "steps": [
            {"tool": "page_numbers", "params": {"position": "bottom-center", "format": "page_n_of_total"}},
            {"tool": "watermark", "params": {"text": "CONFIDENTIAL", "opacity": 0.22, "rotation": 45}},
            {"tool": "protect", "params": {"user_password": "", "allow_print": True, "allow_copy": False}},
        ],
    },
    {
        "id": "merge-and-polish",
        "name": "Merge & Polish (Merge + Compress + Page Numbers)",
        "description": "Combine uploaded PDFs, optimize size, and add page numbers across all pages.",
        "builtin": True,
        "steps": [
            {"tool": "merge", "params": {}},
            {"tool": "compress", "params": {"level": "recommended"}},
            {"tool": "page_numbers", "params": {"position": "bottom-right", "format": "n_of_total"}},
        ],
    },
    {
        "id": "sanitize-and-shrink",
        "name": "Sanitize & Shrink (Repair + Smart Redact + Compress)",
        "description": "Rebuild PDF structure, redact emails/phones/cards, and compress the final output.",
        "builtin": True,
        "steps": [
            {"tool": "repair", "params": {}},
            {"tool": "redact", "params": {"pattern_keys": ["email", "phone", "card"], "keywords": []}},
            {"tool": "compress", "params": {"level": "recommended"}},
        ],
    },
]


def list_workflows() -> list[dict[str, Any]]:
    """Return built-in workflow presets plus user-saved custom workflows."""
    ensure_data_dirs()
    custom: list[dict[str, Any]] = []
    if WORKFLOWS_FILE.is_file():
        try:
            loaded = json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                custom = [w for w in loaded if isinstance(w, dict)]
        except Exception:
            custom = []
    return BUILTIN_WORKFLOWS + custom


def save_workflow(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    """Save or update a custom workflow preset."""
    ensure_data_dirs()
    wf_id = str(workflow.get("id") or "").strip()
    name = str(workflow.get("name") or "").strip()
    steps = workflow.get("steps") or []
    if not wf_id or not name or not isinstance(steps, list) or len(steps) == 0:
        raise PdfProcessingError("Workflow requires an id, name, and at least one step.")

    existing = []
    if WORKFLOWS_FILE.is_file():
        try:
            loaded = json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [w for w in loaded if isinstance(w, dict) and w.get("id") != wf_id]
        except Exception:
            existing = []

    record = {
        "id": wf_id,
        "name": name,
        "description": str(workflow.get("description") or "Custom workflow"),
        "builtin": False,
        "steps": steps,
    }
    existing.insert(0, record)
    WORKFLOWS_FILE.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return list_workflows()


def delete_workflow(wf_id: str) -> list[dict[str, Any]]:
    """Delete a user-created workflow preset."""
    ensure_data_dirs()
    if WORKFLOWS_FILE.is_file():
        try:
            loaded = json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                filtered = [w for w in loaded if isinstance(w, dict) and w.get("id") != wf_id]
                WORKFLOWS_FILE.write_text(json.dumps(filtered, indent=2), encoding="utf-8")
        except Exception:
            pass
    return list_workflows()


def run_workflow(
    files: list[Path],
    out_dir: Path,
    steps: list[dict[str, Any]],
) -> tuple[Path, dict[str, Any]]:
    """Execute a multi-step PDF pipeline sequentially on the uploaded files."""
    if not files:
        raise PdfProcessingError("Upload at least one PDF file to run the workflow.")
    if not steps:
        raise PdfProcessingError("Add at least one step to the workflow.")

    base = stem_of(files[0].name)
    current_files = list(files)
    trace: list[dict[str, Any]] = []

    for idx, step in enumerate(steps, start=1):
        tool = str(step.get("tool") or "").strip().lower()
        params = step.get("params") or {}
        step_out = out_dir / f"_wf_step_{idx}_{tool}.pdf"

        if tool == "merge":
            if len(current_files) > 1:
                info = merge_pdfs(current_files, step_out)
                current_files = [step_out]
            else:
                # Single PDF passes cleanly through a merge step
                step_out.write_bytes(current_files[0].read_bytes())
                current_files = [step_out]
                info = {"files_merged": 1, "note": "Single PDF passed through"}
            trace.append({"step": idx, "tool": tool, "details": info})
            continue

        # Ensure single current PDF for single-PDF steps (auto-merge if multiple uploaded without explicit merge)
        if len(current_files) > 1:
            auto_merged = out_dir / f"_wf_automerge_{idx}.pdf"
            merge_pdfs(current_files, auto_merged)
            src = auto_merged
        else:
            src = current_files[0]

        if tool == "compress":
            info = compress_pdf(src, step_out, level=str(params.get("level", "recommended")))
        elif tool == "ocr":
            outs, info = ocr_pdf(src, out_dir, mode=str(params.get("mode", "auto")))
            outs[0].replace(step_out)
        elif tool == "pdfa":
            info = convert_to_pdfa(src, step_out, conformance=str(params.get("conformance", "2b")))
        elif tool == "repair":
            info = repair_pdf(src, step_out)
        elif tool == "rotate":
            info = rotate_pdf(
                src,
                step_out,
                angle=int(params.get("angle", 90)),
                pages_spec=str(params.get("pages", "all")),
            )
        elif tool == "remove_pages":
            info = remove_pages(src, step_out, pages_spec=str(params.get("pages", "")))
        elif tool == "extract_pages":
            outs, info = extract_pages(src, out_dir, pages_spec=str(params.get("pages", "1")), separate=False)
            outs[0].replace(step_out)
        elif tool == "page_numbers":
            info = add_page_numbers(
                src,
                step_out,
                position=str(params.get("position", "bottom-center")),
                fmt=str(params.get("format", "n_of_total")),
                start_number=int(params.get("start_number", 1)),
                first_page=int(params.get("first_page", 1)),
            )
        elif tool == "watermark":
            info = add_watermark(
                src,
                step_out,
                kind="text",
                text=str(params.get("text", "CONFIDENTIAL")),
                opacity=float(params.get("opacity", 0.25)),
                rotation=float(params.get("rotation", 45)),
                position=str(params.get("position", "center")),
            )
        elif tool == "redact":
            kws = params.get("keywords") or []
            if isinstance(kws, str):
                kws = [k.strip() for k in kws.split(",") if k.strip()]
            info = redact_pdf(
                src,
                step_out,
                keywords=kws,
                pattern_keys=params.get("pattern_keys") or [],
            )
        elif tool == "protect":
            pwd = str(params.get("user_password") or "").strip()
            if not pwd:
                raise PdfProcessingError(f"Workflow step {idx} (Protect PDF) requires a password.")
            info = protect_pdf(
                src,
                step_out,
                user_password=pwd,
                allow_print=bool(params.get("allow_print", True)),
                allow_copy=bool(params.get("allow_copy", False)),
            )
        else:
            raise PdfProcessingError(f"Unsupported workflow step tool '{tool}'.")

        current_files = [step_out]
        trace.append({"step": idx, "tool": tool, "details": info})

    final_out = out_dir / f"{base}_workflow.pdf"
    current_files[0].replace(final_out)
    # Clean temporary intermediate step files
    for tmp in out_dir.glob("_wf_*"):
        tmp.unlink(missing_ok=True)

    return final_out, {"steps_executed": len(trace), "trace": trace}
