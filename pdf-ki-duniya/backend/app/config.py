"""Application paths, settings persistence, and runtime capability detection."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
DATA_DIR = Path(os.environ.get("PKD_DATA_DIR", str(PROJECT_ROOT / "data")))
JOBS_DIR = DATA_DIR / "jobs"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
SETTINGS_FILE = DATA_DIR / "settings.json"
WORKFLOWS_FILE = DATA_DIR / "workflows.json"
HISTORY_FILE = DATA_DIR / "history.json"


def ensure_data_dirs() -> None:
    """Ensure local data and job directories exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)


def find_browser_executable() -> str | None:
    """Locate Chromium/Edge binary for HTML-to-PDF rendering."""
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        shutil.which("chromium"),
        shutil.which("google-chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    return None


def find_soffice_executable() -> str | None:
    """Locate LibreOffice soffice binary if installed."""
    candidates = [
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    return None


def find_ghostscript_executable() -> str | None:
    """Locate Ghostscript binary if installed."""
    for name in ("gswin64c", "gswin32c", "gs"):
        found = shutil.which(name)
        if found:
            return found
    return None


def detect_windows_office() -> dict[str, bool]:
    """Check whether native Microsoft Office desktop binaries are present on Windows."""
    if os.name != "nt":
        return {"word": False, "excel": False, "powerpoint": False}
    roots = [
        Path(r"C:\Program Files\Microsoft Office\root\Office16"),
        Path(r"C:\Program Files (x86)\Microsoft Office\root\Office16"),
    ]
    def has(exe: str) -> bool:
        return any((root / exe).is_file() for root in roots)

    return {
        "word": has("WINWORD.EXE"),
        "excel": has("EXCEL.EXE"),
        "powerpoint": has("POWERPNT.EXE"),
    }


def detect_capabilities() -> dict[str, Any]:
    """Inspect installed engines and optional tools for self-hosting diagnostics."""
    def has_mod(mod: str) -> bool:
        try:
            __import__(mod)
            return True
        except Exception:
            return False

    browser = find_browser_executable()
    soffice = find_soffice_executable()
    ghostscript = find_ghostscript_executable()
    ms_office = detect_windows_office()
    return {
        "pymupdf": has_mod("fitz"),
        "pikepdf": has_mod("pikepdf"),
        "rapidocr": has_mod("rapidocr_onnxruntime"),
        "pdf2docx": has_mod("pdf2docx"),
        "pdfplumber": has_mod("pdfplumber"),
        "pyhanko": has_mod("pyhanko"),
        "browser_html_pdf": browser is not None,
        "browser_path": browser,
        "libreoffice": soffice is not None,
        "ghostscript": ghostscript is not None,
        "ms_office": ms_office,
    }


DEFAULT_SETTINGS: dict[str, Any] = {
    "ai_provider": "none",  # none | gemini | openai | ollama
    "ai_model": "",
    "ai_api_key": "",
    "ai_base_url": "http://localhost:11434",
    "default_compression": "recommended",
    "default_ocr_lang": "en",
    "retain_history": True,
    "auto_cleanup_hours": 24,
}


def load_settings() -> dict[str, Any]:
    """Load persisted settings merged with defaults."""
    ensure_data_dirs()
    if not SETTINGS_FILE.is_file():
        return dict(DEFAULT_SETTINGS)
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return {**DEFAULT_SETTINGS, **(saved if isinstance(saved, dict) else {})}
    except Exception:
        return dict(DEFAULT_SETTINGS)


def save_settings(updates: dict[str, Any]) -> dict[str, Any]:
    """Persist settings updates safely."""
    ensure_data_dirs()
    current = load_settings()
    for key, val in updates.items():
        if key not in DEFAULT_SETTINGS:
            continue
        # Do not overwrite an existing API key with a masked placeholder.
        if key == "ai_api_key" and isinstance(val, str) and val.startswith("****"):
            continue
        current[key] = val
    SETTINGS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current


def public_settings(settings: dict[str, Any]) -> dict[str, Any]:
    """Return settings with API key masked for frontend display."""
    out = dict(settings)
    raw_key = str(out.get("ai_api_key") or "")
    if raw_key:
        tail = raw_key[-4:] if len(raw_key) >= 4 else ""
        out["ai_api_key"] = f"****{tail}"
        out["has_api_key"] = True
    else:
        out["has_api_key"] = False
    return out


def cleanup_old_jobs(max_age_hours: int = 24) -> int:
    """Remove temporary job output folders older than max_age_hours."""
    ensure_data_dirs()
    if max_age_hours <= 0:
        return 0
    cutoff = time.time() - (max_age_hours * 3600)
    removed = 0
    for item in JOBS_DIR.iterdir():
        if item.is_dir():
            try:
                if item.stat().st_mtime < cutoff:
                    shutil.rmtree(item, ignore_errors=True)
                    removed += 1
            except OSError:
                pass
    return removed
