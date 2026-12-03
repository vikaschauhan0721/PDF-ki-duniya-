"""PDF Ki Duniya FastAPI application entry point."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIST_DIR, cleanup_old_jobs, ensure_data_dirs, load_settings
from .routers import inspect, system, tools


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_data_dirs()
    settings = load_settings()
    cleanup_old_jobs(int(settings.get("auto_cleanup_hours", 24)))
    yield


app = FastAPI(
    title="PDF Ki Duniya",
    description="Self-hosted personal PDF toolkit inspired by iLovePDF.",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(inspect.router)
app.include_router(tools.router)


if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
        name="static-assets",
    )


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    """Serve built SPA frontend files and fallback non-API paths to index.html."""
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found.")

    index_file = FRONTEND_DIST_DIR / "index.html"
    if not index_file.is_file():
        return {
            "app": "PDF Ki Duniya API",
            "docs": "/docs",
            "note": "Frontend build not found yet. Run 'npm run build' in frontend/.",
        }

    if full_path:
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if FRONTEND_DIST_DIR.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(str(candidate))

    return FileResponse(str(index_file))
