"""System health, capabilities, settings, history, and workflow preset endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..config import (
    JOBS_DIR,
    cleanup_old_jobs,
    detect_capabilities,
    load_settings,
    public_settings,
    save_settings,
)
from ..models import SettingsUpdate, WorkflowPreset
from ..services.common import PdfProcessingError, clear_history, read_history
from ..services.workflow import delete_workflow, list_workflows, save_workflow

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "app": "PDF Ki Duniya"}


@router.get("/capabilities")
def capabilities() -> dict[str, Any]:
    return detect_capabilities()


@router.get("/settings")
def get_settings() -> dict[str, Any]:
    return public_settings(load_settings())


@router.put("/settings")
def update_settings(payload: SettingsUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    saved = save_settings(updates)
    return public_settings(saved)


@router.get("/history")
def get_history() -> list[dict[str, Any]]:
    return read_history()


@router.delete("/history")
def wipe_history() -> dict[str, Any]:
    clear_history()
    removed = cleanup_old_jobs(0)
    return {"cleared": True, "jobs_removed": removed}


@router.get("/workflows")
def get_workflows() -> list[dict[str, Any]]:
    return list_workflows()


@router.post("/workflows")
def upsert_workflow(preset: WorkflowPreset) -> list[dict[str, Any]]:
    try:
        return save_workflow(preset.model_dump())
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/workflows/{wf_id}")
def remove_workflow(wf_id: str) -> list[dict[str, Any]]:
    return delete_workflow(wf_id)


@router.get("/jobs/{job_id}/file/{filename}")
def download_job_file(job_id: str, filename: str) -> FileResponse:
    """Serve a processed file or preview artifact safely from the job directory."""
    if not job_id.isalnum():
        raise HTTPException(status_code=400, detail="Invalid job ID.")
    job_dir = (JOBS_DIR / job_id).resolve()
    target = (job_dir / filename).resolve()
    if job_dir not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Output file not found or expired.")
    return FileResponse(path=str(target), filename=target.name)
