<div align="center">

# PDF Ki Duniya

### A complete PDF workshop you can run yourself.

Organize, convert, edit, secure, and understand PDF files with a modern web
interface and a Python processing engine you control.

[![Deployment branch](https://img.shields.io/badge/GitHub-deployment-181717?style=flat-square&logo=github)](https://github.com/vikaschauhan0721/PDF-ki-duniya-/tree/deployment)
![React](https://img.shields.io/badge/React-18-149eca?style=flat-square&logo=react)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178c6?style=flat-square&logo=typescript)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi)

</div>

<p align="center">
  <img src="assets/readme/hero.svg" alt="Illustrated preview of PDF Ki Duniya and its PDF tool dashboard" width="100%">
</p>

> **Your files, your deployment.** Run the app locally, with Docker, or host the
> frontend and processing API separately.

## What you can do

| Organize | Convert | Optimize |
| --- | --- | --- |
| Merge, split, extract, remove, reorder, and rotate pages | Images, Office documents, and web pages to PDF; PDF to images, Office formats, or Markdown | Compress, repair, OCR, and create PDF/A files |

| Edit | Protect | Work smarter |
| --- | --- | --- |
| Add text, drawings, shapes, images, watermarks, and page numbers | Password protection, signatures, redaction, and PDF comparison | Summaries, Q&A, translation, and reusable multi-step workflows |

The app also includes PDF forms, camera scanning, batch operations, and a
history of recent jobs. Some conversion engines depend on optional system tools;
the app reports which capabilities are available in its settings.

## How it works

The browser provides the interface; the FastAPI service processes files. When
deployed online, Vercel can host the frontend and a Docker-capable service can
host the backend.

<p align="center">
  <img src="assets/readme/architecture.svg" alt="Architecture diagram showing the browser, Vercel frontend, FastAPI backend, PDF processing tools, and persistent storage" width="100%">
</p>

## Run locally

### Windows

Install Python 3.12+ and Node.js 20+; then run from the repository root:

```powershell
.\start.ps1
```

The script creates the Python virtual environment, installs backend
requirements, builds the frontend, and starts the app. Open
<http://127.0.0.1:8000>.

You can also double-click `start.bat`.

### Docker

With Docker Desktop running:

```bash
docker compose up -d --build
```

Then open <http://localhost:8000>. Docker Compose keeps app data in `./data`.

## Deploy online

The project is in the repository root on the **`deployment`** branch. The
frontend and backend are separate services: Vercel serves the static frontend;
the Python API needs a Docker host.

### 1. Deploy the backend

Create a Docker web service from this GitHub repository and select the
`deployment` branch. Use the repository root as the service root; its
`Dockerfile` builds the frontend and backend together.

Set:

| Variable | Value |
| --- | --- |
| `CORS_ORIGINS` | Your exact Vercel site origin, such as `https://your-site.vercel.app` |
| `PKD_DATA_DIR` | `/app/data` |

The container listens on the host-provided `PORT`. For persistent settings,
workflow presets, history, and job files, attach a persistent disk at `/app/data`.

### 2. Deploy the frontend

Import the same GitHub repository into Vercel:

- **Production branch:** `deployment`
- **Root directory:** `frontend`
- **Framework preset:** Vite
- **Environment variable:** `VITE_API_BASE_URL` = your backend URL, for example
  `https://your-service.onrender.com`

Deploy, then add the final Vercel origin to the backend's `CORS_ORIGINS` and
redeploy the backend if needed. If you change `VITE_API_BASE_URL`, redeploy the
frontend too.

For local development, leave `VITE_API_BASE_URL` unset. Vite proxies `/api`
requests to `http://127.0.0.1:8000`.

## Privacy and security

- The project does not include user accounts or authentication. Anyone who can
  access a public deployment may be able to use its tools and stored settings.
- Avoid uploading sensitive documents to a public instance until you add
  authentication and review your host's retention and access controls.
- Files are processed by your backend host. If you configure a third-party AI
  provider, information sent to that provider is subject to its own policies.
- Keep API keys in the backend's settings or host environment; never put secrets
  in frontend `VITE_*` variables or commit them to Git.

## Development and tests

Build the frontend:

```powershell
cd frontend
npm ci
npm run build
```

Run backend tests from the repository root on Windows:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v
```

## Project layout

```text
.
├── assets/readme/       # README illustrations
├── backend/             # FastAPI API, PDF services, and tests
├── frontend/            # React + TypeScript + Vite app
├── data/                # Local settings and processed jobs (not committed)
├── Dockerfile
├── docker-compose.yml
└── start.ps1
```

## Built with

**React · TypeScript · Vite · FastAPI · PyMuPDF · Docker**

---

<div align="center">

Made for people who want practical PDF tools and control over where they run.

</div>
