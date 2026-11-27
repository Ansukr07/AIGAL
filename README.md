# AIGAL

AIGAL is a local prototype for organizing Indian legal questions and lawyer research. It has a public guidance workspace, a lawyer workspace, and a FastAPI service for local matter, document, and research data. Consumer protection is the initial research domain.

**Prototype boundary:** AIGAL does not provide verified legal advice. Retrieved excerpts, AI reading drafts, citations, and lawyer profiles require independent review. The local API has no authentication or per-user document access controls; keep it bound to localhost.

## What is available

| Area | Routes | Current capabilities |
| --- | --- | --- |
| Landing page | `/` | Product overview and links to both workspaces |
| Public guidance | `/app/user` and its subpages | Describe an issue, organize a question, upload and preview a document, use a guided triage, see self-help steps, and browse illustrative lawyer profiles |
| Lawyer dashboard | `/app/lawyer` | Matter overview, documents, saved research, source library, leads and profile placeholders |
| Lawyer research | `/app/lawyer/research` and its subpages | Research plans, local PDF excerpts, source review, citation checks recorded for a draft, and memo preparation for lawyer review |
| API | `/docs` on port 8000 | Local matters, documents, research, source index, and optional consent-gated AI helpers |

Public activity and some research state live in browser session storage. The backend stores matter records, uploaded files, indexed PDF pages, and saved research locally under `backend/data/`. The directory and environment files are ignored by Git.

## Run locally

Requires Node.js 22+, pnpm, and Python 3.11+. Use two PowerShell terminals from the repository root.

### 1. Start the API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --env-file .env
```

The `.env` file may contain empty provider keys for the local features. Do not commit real keys.

### 2. Start the frontend

```powershell
pnpm install
pnpm dev -- --port 5174
```

Open [the app](http://127.0.0.1:5174) or [the API docs](http://127.0.0.1:8000/docs). Vite proxies `/api` to the local backend.

To check the frontend bundle, run `pnpm build`.

## Optional AI and local source index

- `GROQ_API_KEY` enables consent-gated text reading features. `AIGAL_GROQ_MODEL` defaults to `openai/gpt-oss-120b`.
- `OPENAI_API_KEY` enables OpenAI text fallback and optional semantic embeddings. `AIGAL_OPENAI_MODEL` and `AIGAL_EMBEDDING_MODEL` are set in `backend/.env.example`.
- Without provider keys, the basic planning preview and keyword search still work. AI drafts and semantic ranking are optional.
- The lawyer workflow can manually import a primary-source PDF linked to its original URL. The API stores a SHA-256 hash and searchable page text. That does **not** prove the PDF is authentic, current, or legally relevant.
- `python -m scripts.seed_corpus` from `backend/` attempts to download and index two pinned example PDFs. The script rejects changed upstream files until their hashes are reviewed.

The UI requires explicit consent before sending eligible question text, document text, or excerpts to a configured AI provider. Returned content remains an unverified draft.

## Fonts and assets

The UI uses Cabinet Grotesk ExtraBold for headings and Satoshi for body and controls through [Fontshare's hosted CSS](https://www.fontshare.com/). The supplied local font packages are intentionally ignored by Git because their ITF Free Font License does not permit redistribution through a repository. A network connection to Fontshare is needed to load these faces; the UI falls back to a sans-serif font otherwise.

## Project structure

```text
src/                React routes, workspaces, and styles
public/             Public images, video, and favicon
backend/app/        FastAPI routes, SQLite storage, PDF processing, retrieval
backend/scripts/    Optional local corpus seeding
backend/data/       Local database and uploads (not committed)
```

For product flow details, see [public guidance](non-lawyer.md), [lawyer features](lawyer.md), and [the presentation workflow](workflow.md).

## Agentic legal research module

The separate CrewAI/LangGraph research implementation and its Streamlit lab are in [`Agentic/`](Agentic/README.md). It includes matter-scoped evidence storage, retrieval, reranking, and agent workflows. See its README for setup and local data handling.

## Deployment scope

The included Vite build and `vercel.json` can host the frontend as a static site. Its persistent API features still need the separate FastAPI process and a secure deployment design. Do not expose the current backend or its local document store publicly without authentication, access control, retention rules, and legal review.
