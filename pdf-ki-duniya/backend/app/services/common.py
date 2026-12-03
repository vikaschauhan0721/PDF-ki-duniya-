"""Shared helpers for job storage, page-range parsing, packaging, and history."""
from __future__ import annotations

import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitz

from ..config import HISTORY_FILE, JOBS_DIR, ensure_data_dirs, load_settings


class PdfProcessingError(ValueError):
    """Domain error raised when a PDF or document cannot be processed."""


def create_job_dir() -> tuple[str, Path]:
    """Create a fresh isolated directory for a single tool invocation."""
    ensure_data_dirs()
    job_id = uuid.uuid4().hex[:12]
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    return job_id, job_dir


def safe_filename(name: str | None, fallback: str = "document.pdf") -> str:
    """Sanitize uploaded filenames against path traversal and invalid OS characters."""
    base = Path(name or fallback).name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip(" .")
    return cleaned or fallback


def stem_of(name: str | None, fallback: str = "document") -> str:
    """Return a clean filename stem."""
    return Path(safe_filename(name, f"{fallback}.pdf")).stem or fallback


def open_fitz_doc(path: Path, password: str | None = None) -> fitz.Document:
    """Open a PDF with PyMuPDF and authenticate if encrypted."""
    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        raise PdfProcessingError(f"Could not open PDF '{path.name}': {exc}") from exc

    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise PdfProcessingError(
                f"'{path.name}' is password-protected. Provide the password or unlock it first."
            )
    return doc


def parse_page_spec(
    spec: str | None,
    total_pages: int,
    *,
    deduplicate: bool = True,
    preserve_order: bool = False,
) -> list[int]:
    """Parse 1-based page ranges like '1-3, 5, 7-end' into 0-based indices."""
    if total_pages <= 0:
        return []
    raw = (spec or "").strip().lower()
    if not raw or raw == "all":
        return list(range(total_pages))

    selected: list[int] = []
    seen: set[int] = set()
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            left, right = token.split("-", 1)
            start_num = 1 if left.strip() in ("", "start") else _parse_pos_int(left, token)
            end_num = total_pages if right.strip() in ("", "end", "last") else _parse_pos_int(right, token)
            step = 1 if start_num <= end_num else -1
            for page_1 in range(start_num, end_num + step, step):
                _append_page(page_1, total_pages, selected, seen, deduplicate)
        else:
            page_1 = total_pages if token in ("end", "last") else _parse_pos_int(token, token)
            _append_page(page_1, total_pages, selected, seen, deduplicate)

    if not selected:
        raise PdfProcessingError(f"No valid pages matched '{spec}' (document has {total_pages} pages).")
    return selected if preserve_order else (sorted(selected) if deduplicate else selected)


def _parse_pos_int(val: str, context: str) -> int:
    try:
        num = int(val.strip())
    except ValueError as exc:
        raise PdfProcessingError(f"Invalid page number '{val}' in '{context}'.") from exc
    if num < 1:
        raise PdfProcessingError(f"Page numbers must be >= 1 (got {num}).")
    return num


def _append_page(
    page_1: int,
    total_pages: int,
    selected: list[int],
    seen: set[int],
    deduplicate: bool,
) -> None:
    if page_1 > total_pages:
        raise PdfProcessingError(f"Page {page_1} exceeds total pages ({total_pages}).")
    idx = page_1 - 1
    if deduplicate:
        if idx not in seen:
            seen.add(idx)
            selected.append(idx)
    else:
        selected.append(idx)


def parse_split_ranges(spec: str, total_pages: int) -> list[list[int]]:
    """Parse comma-separated groups like '1-3, 4-5, 6-end' into page index groups."""
    groups: list[list[int]] = []
    for part in (spec or "").split(","):
        token = part.strip()
        if not token:
            continue
        groups.append(parse_page_spec(token, total_pages, deduplicate=True, preserve_order=True))
    if not groups:
        raise PdfProcessingError("Specify at least one valid page range (for example: 1-3, 4-6).")
    return groups


def zip_files(files: list[Path], out_zip: Path) -> Path:
    """Create a compressed ZIP archive containing the provided files."""
    used_names: set[str] = set()
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            arcname = file_path.name
            if arcname in used_names:
                stem, suf = file_path.stem, file_path.suffix
                counter = 2
                while f"{stem}_{counter}{suf}" in used_names:
                    counter += 1
                arcname = f"{stem}_{counter}{suf}"
            used_names.add(arcname)
            zf.write(file_path, arcname=arcname)
    return out_zip


def package_batch_outputs(
    files: list[Path],
    job_dir: Path,
    zip_filename: str,
    *,
    force_zip: bool = False,
) -> tuple[Path, str]:
    """Return a single file directly or package multiple files into a ZIP."""
    if not files:
        raise PdfProcessingError("No output files were produced.")
    if len(files) == 1 and not force_zip:
        return files[0], _guess_mime(files[0])
    out_zip = job_dir / safe_filename(zip_filename, "results.zip")
    zip_files(files, out_zip)
    return out_zip, "application/zip"


def _guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".pdf": "application/pdf",
        ".zip": "application/zip",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".md": "text/markdown; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".json": "application/json",
    }.get(ext, "application/octet-stream")


def record_history(entry: dict[str, Any]) -> None:
    """Append a job entry to local history if retention is enabled."""
    settings = load_settings()
    if not settings.get("retain_history", True):
        return
    ensure_data_dirs()
    history = read_history()
    entry_with_ts = {
        **entry,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    history.insert(0, entry_with_ts)
    history = history[:50]
    HISTORY_FILE.write_text(json.dumps(history, indent=2), encoding="utf-8")


def read_history() -> list[dict[str, Any]]:
    """Return recent locally processed jobs whose output files still exist."""
    ensure_data_dirs()
    if not HISTORY_FILE.is_file():
        return []
    try:
        raw = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        valid: list[dict[str, Any]] = []
        for item in raw:
            if isinstance(item, dict) and item.get("job_id") and item.get("filename"):
                out_file = JOBS_DIR / str(item["job_id"]) / str(item["filename"])
                item["available"] = out_file.is_file()
                valid.append(item)
        return valid
    except Exception:
        return []


def clear_history() -> None:
    """Clear saved history metadata."""
    ensure_data_dirs()
    HISTORY_FILE.write_text("[]", encoding="utf-8")
