# AIGAL

AIGAL is a React, TypeScript, and FastAPI prototype with separate public-user and lawyer workspaces. It supports issue organization, document previews, local legal-PDF search, and reviewable research planning. It does not provide verified legal advice or production lawyer matching.

## Run locally on Windows

Requires Node.js 22+, pnpm (or npm), and Python 3.11+.

### Backend

In PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Add a provider key to .env only if you want the optional, consent-gated AI features.
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --env-file .env
```

### Frontend

In a second PowerShell terminal from the repository root:

```powershell
pnpm install
pnpm dev -- --port 5174
```

Open <http://127.0.0.1:5174>. Vite proxies `/api` to the local FastAPI service on port 8000. FastAPI documentation is at <http://127.0.0.1:8000/docs>.

## Optional AI configuration

Set `GROQ_API_KEY` in `backend/.env` to enable the consent-gated text features. The default Groq model is `openai/gpt-oss-120b`; `AIGAL_GROQ_MODEL` can override it. OpenAI can be configured as a text fallback. Semantic embeddings use a separate `OPENAI_API_KEY` and default to `text-embedding-3-small`. Never commit `.env` or place keys in frontend code.

AI-generated reading drafts are unverified. Search results can be incomplete or out of date; lawyers must inspect original sources and independently assess the law.

## Product walkthroughs

- [Public user workflow](non-lawyer.md)
- [Lawyer features](lawyer.md)
- [Presentation workflow](workflow.md)

## Project structure

- `src/`: React and TypeScript frontend
- `backend/app/`: FastAPI routes, document processing, and local research services
- `backend/scripts/`: local corpus setup utilities
- `backend/data/`: local database, imported PDFs, and uploaded documents; excluded from Git
