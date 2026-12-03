"""Pydantic schemas and job result helpers."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class JobResult(BaseModel):
    job_id: str
    tool: str
    filename: str
    download_url: str
    mime_type: str
    input_bytes: int
    output_bytes: int
    page_count: int | None = None
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class SettingsUpdate(BaseModel):
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None
    ai_base_url: str | None = None
    default_compression: str | None = None
    default_ocr_lang: str | None = None
    retain_history: bool | None = None
    auto_cleanup_hours: int | None = None


class WorkflowStep(BaseModel):
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)


class WorkflowPreset(BaseModel):
    id: str
    name: str
    description: str
    steps: list[WorkflowStep]
