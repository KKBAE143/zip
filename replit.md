# Manuscript Converter

A full-stack PDF-to-DOCX manuscript conversion platform with AI-powered text cleanup.

## Architecture

- **Frontend**: React + Vite + TypeScript + Tailwind CSS (port 5000)
- **Backend**: FastAPI + SQLAlchemy + Celery (port 8000)
- **Database**: PostgreSQL (via Replit's managed DB, `DATABASE_URL` env var)
- **Storage**: Local filesystem (`backend/storage/`)
- **Auth**: Firebase (Google auth, disabled by default via `VITE_DISABLE_AUTH=true`)

## Project Structure

```
/
├── src/                    # React frontend source
│   ├── App.tsx             # Root app with routing and auth guard
│   ├── pages/              # Dashboard, Upload, Configuration, Documents, etc.
│   ├── components/         # Sidebar, Header, reusable UI
│   ├── contexts/           # AuthContext (Firebase)
│   ├── lib/api.ts          # Backend API client (proxied via Vite)
│   ├── utils/              # Gemini AI service, PDF processor
│   └── firebase.ts         # Firebase initialization
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI app entry point
│   │   ├── api/            # API routes (documents.py, manuscript.py)
│   │   ├── core/           # Config, database, celery
│   │   ├── models/         # SQLAlchemy models (document.py + manuscript models)
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── services/       # manuscript_pipeline.py, manuscript_assembler.py
│   │   └── tasks/          # Celery task orchestration
│   ├── storage/            # Uploads, outputs, SQLite/Postgres DB
│   └── start.sh            # Backend start script
├── pdf_to_clean_docx.py    # Core PDF-to-DOCX conversion logic
├── vite.config.ts          # Vite config (port 5000, proxy /api to :8000)
└── firebase-applet-config.json  # Firebase config
```

## Core Pipeline Services

- `backend/app/services/chapter_detector.py` — Chapter boundary detection using PyMuPDF font-size analysis and heading pattern matching. Provides `detect_chapter_boundaries()`, `group_chapters_into_chunks()`, `check_table_safety()`. Used when `split_mode` is `chapters` or `hybrid`.
- `backend/app/services/manuscript_pipeline.py` — Main pipeline: chunk planning (page-count or chapter-aware), extraction, cleanup, DOCX generation, merge support, final assembly with front matter.
- `backend/app/services/manuscript_assembler.py` — Draft assembly, section management, review workflow.

## Key Configuration

- Frontend runs on port **5000** (required for Replit webview)
- Backend runs on port **8000** (localhost only)
- Vite proxies all `/api` requests to `http://localhost:8000`
- `VITE_DISABLE_AUTH=true` bypasses Firebase auth in dev
- `DATABASE_URL` environment variable points to PostgreSQL

## Workflows

- **Start application**: `npm run dev` (frontend, port 5000)
- **Backend API**: `bash backend/start.sh` (FastAPI, port 8000)

## Environment Variables

- `GEMINI_API_KEY` - Required for AI text cleanup
- `DATABASE_URL` - PostgreSQL connection string (auto-set by Replit)
- `VITE_DISABLE_AUTH` - Set to `true` to bypass Firebase login
- `VITE_API_BASE_URL` - Override API base URL (defaults to empty = relative, proxied)

## Celery/Redis Note

The backend uses Celery for async task processing. In development on Replit, Redis is not available, so document processing tasks require a Redis instance. The API endpoints for listing/viewing documents work fine without Redis; only the `/process` endpoint that queues Celery tasks will fail without Redis.
