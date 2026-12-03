# PDF Ki Duniya

A self-hostable personal PDF toolkit inspired by [iLovePDF](https://www.ilovepdf.com/), with all standard and premium features available locally with no file limits or ads.

## Features

- **Organize:** Merge PDF (with per-file page ranges), Split PDF, Remove Pages, Extract Pages, Organize PDF (visual reorder/rotate/duplicate/insert), Scan to PDF (camera or file upload with B&W / Grayscale / Magic Color filters).
- **Optimize:** Compress PDF (Extreme / Recommended / Light + batch ZIP), Repair PDF, OCR PDF (offline RapidOCR inserting an invisible searchable text layer), PDF/A archival conversion (`1b` / `2b`).
- **Convert to PDF:** JPG/PNG/WebP/TIFF to PDF, Word (`.docx`/`.doc`) to PDF, PowerPoint (`.pptx`/`.ppt`) to PDF, Excel (`.xlsx`/`.xls`/`.csv`) to PDF, HTML/URL to PDF.
- **Convert from PDF:** PDF to JPG/PNG (page render or embedded image extraction), PDF to Word (`.docx` with optional OCR), PDF to PowerPoint (`.pptx`), PDF to Excel (`.xlsx`), PDF to Markdown (`.md`).
- **Edit:** Visual PDF Editor (text, freehand draw, highlights, shapes, images), Watermark (text or image, 3x3/tiled, over/under), Rotate PDF, Page Numbers, Interactive Crop PDF, PDF Forms (fill detected fields or add text/checkbox/dropdown fields).
- **Security:** Protect PDF (AES-256 + permissions), Unlock PDF, Sign PDF (draw/type/upload signature + optional self-signed PKCS#7 digital signature), Redact PDF (visual boxes + smart PII regex presets for emails, phones, cards, PAN, Aadhaar, SSN), Compare PDF (visual pixel diff + unified text diff).
- **Intelligence & Workflows:** AI Summarizer & Q&A (works offline locally via extractive scoring, or connect your own Gemini / OpenAI / Ollama key in **Settings**), Translate PDF (via configured AI provider), and Custom Workflows (chain tools & save presets).

## Quick Start (Windows)

Double-click `start.bat` or run in PowerShell:

```powershell
.\start.ps1
```

Open `http://127.0.0.1:8000` in your browser.

### Host on Your Local Network (LAN)

```powershell
.\start.ps1 -HostAddress 0.0.0.0 -Port 8000
```

Then open `http://<your-pc-ip>:8000` from your phone or other devices on the same network.

## Self-Host with Docker

```bash
docker compose up -d --build
```

The container serves the full app at `http://localhost:8000` and persists settings, workflows, and history in `./data`.

## Deploy Online (Vercel + Render)

The frontend is a Vite app and can be deployed on Vercel. The Python PDF-processing
backend uses system tools such as LibreOffice and Ghostscript, so deploy it as a
Docker service on Render (rather than as a Vercel Function).

### 1. Push the project to GitHub

Create a GitHub repository and push the project. The project directory is
`pdf-ki-duniya`; when configuring either host, use that directory as the project
root. Do not commit `frontend/node_modules`, `.venv`, `data`, or environment files
containing real secrets. The existing `.gitignore` excludes these local files.

### 2. Deploy the backend on Render

1. In Render, create a **Web Service** from the GitHub repository and select
   **Docker** as the runtime.
2. Set the **Root Directory** to `pdf-ki-duniya` if the repository contains the
   project in that subdirectory. Render will use its `Dockerfile`.
3. Add the environment variable `CORS_ORIGINS` with the exact Vercel site origin,
   for example `https://your-project.vercel.app` (no trailing slash).
4. Deploy and copy the backend URL, for example
   `https://your-service.onrender.com`.

The service listens on Render's assigned `PORT`. For persistent settings,
workflow presets, and job files, attach a persistent disk mounted at `/app/data`
and set `PKD_DATA_DIR=/app/data`. Without a disk, data on hosts with ephemeral
filesystems can disappear when the service restarts or redeploys.

### 3. Deploy the frontend on Vercel

1. Import the same GitHub repository into Vercel.
2. Set the **Root Directory** to `pdf-ki-duniya/frontend` if needed. Vercel uses
   the included Vite configuration and `vercel.json` SPA fallback.
3. Add the environment variable `VITE_API_BASE_URL` with the backend URL copied
   from Render, for example `https://your-service.onrender.com` (no trailing
   slash).
4. Deploy. Every time you change this environment variable, redeploy the
   frontend.
5. Copy the final Vercel site origin and add it to Render's `CORS_ORIGINS`
   variable if you did not set it before; then redeploy the backend.

For local development, leave `VITE_API_BASE_URL` unset: Vite proxies `/api`
requests to `http://127.0.0.1:8000`.

### Important before making it public

This app currently has no user authentication: anyone who can reach the site may
use its PDF tools, and the backend stores settings and job history for that
deployment. Do not put sensitive PDFs or personal AI API keys in a public
instance unless you first add access control and review the host's data and
retention policies. Vercel serves only the frontend; all file processing happens
on the backend host.

### Git staging note

If `frontend/node_modules` was already added to Git's staging area, `.gitignore`
will not remove it from the staged changes. Before the first commit, remove only
that directory and the generated TypeScript build cache from the index while
keeping the local files:

```powershell
git rm -r --cached pdf-ki-duniya/frontend/node_modules
git rm --cached pdf-ki-duniya/frontend/tsconfig.tsbuildinfo
```

Then check `git status` before committing and pushing. Do not stage `.env` files
or real API keys.

## Running Tests

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v
```
