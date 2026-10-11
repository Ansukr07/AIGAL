# AIGAL Phase 1: Lawyer workspace

**Scope:** The professional dashboard at `/app/lawyer`, its section views, and the research workflow at `/app/lawyer/research`. This describes the code in this repository as of 11 October 2026. “Working” means implemented for the local development environment. It does not mean that a source, legal conclusion, lawyer account, or client relationship has been independently verified.

## End-to-end lawyer workflow

1. Open the dashboard, review local matters and documents, or create a matter.
2. Enter a legal research question. The dashboard carries it to the dedicated research workflow.
3. Receive a deterministic research plan and any matching excerpts from the local PDF index. Search results are explicitly unchecked.
4. Import a primary-source PDF from an allowed official-source URL, or enter source metadata manually. Inspect the original and mark chosen sources checked for the current draft.
5. Build a local memo **outline** from selected sources. Optionally, after separate consent and with indexed PDF pages including a statute, request an AI memo **draft**.
6. Review the draft and its quoted pages yourself. Mark review in the browser session before exporting the AI draft as TXT.

The screen exposes workflow status for these stages. The checkboxes record user assertions in the browser; they are not an automated verification or a professional approval audit trail.

## Dashboard features

### Overview and navigation

**How it works:** `App.tsx` loads `/api/health`, `/api/matters`, `/api/documents`, `/api/research`, and `/api/saved-sources`. It combines stored matters with three clearly marked sample matters, then displays active-matter, document, saved-library, and leads counts. Research CTAs navigate to `/app/lawyer/research`; a typed question is passed through `sessionStorage` as a seed. Dashboard sections include Overview, My matters, Documents, Saved library, Leads, Profile, and Lawyer directory. A direct `/app/lawyer?view=...` URL selects a section on initial load.

**Current status:** Working as a local dashboard. The three example matters and the account identity are fixtures. Internal section clicks change React state; they do not currently rewrite the `view` URL, so refreshing after an internal click may return to Overview. The leads count is a fixed zero. Notifications show a sample empty state, not live deadlines.

**Future work:** Add real authentication, persistent route state, role permissions, matter-linked counts, notifications from actual events, and live deadline management.

### Create and browse matters

**How it works:** New matter opens a form for title, client name, and the currently fixed Consumer protection domain. `POST /api/matters` assigns a UUID and Active status and stores the record in SQLite. `GET /api/matters` lists stored records. My matters supports local text filtering and a detail view. Start research seeds a question from the selected matter title and opens the research workflow.

**Current status:** Local creation, listing, filtering, and navigation work. Sample matters remain mixed with real local records but are identified in their detail view. There is no matter editing, client record, document-to-matter association, permissions, or secure collaboration.

**Future work:** Add full matter lifecycle, client and team ownership, conflict checks, audit history, document associations, deadlines, and access controls.

### Dashboard documents

**How it works:** The dashboard uploads PDF, DOCX, TXT, PNG, JPG, and JPEG files through `POST /api/documents`. FastAPI limits uploads to 10 MB, writes file bytes under `backend/data` using a UUID, and saves metadata in SQLite. The dashboard lists names and sizes. The research workspace also offers preview and reading aids on its Documents screen.

**Current status:** Upload and list work locally. The dashboard list itself does not open a document preview. Storage is not tied to a matter or authenticated lawyer; this backend must remain local for development.

**Future work:** Add secure document ownership, malware scanning, encryption and retention policy, matter attachment, versioning, OCR, and a dashboard-to-preview link.

### Saved library

**How it works:** The dashboard fetches saved research plans from `GET /api/research` and lawyer-entered source records from `GET /api/saved-sources`. Both are stored in SQLite. Selecting a plan opens its question in the research workflow; selecting a source opens its original URL. A saved source can also be reused in a later research session, where it must be checked again.

**Current status:** Local saving and retrieval work. Research plans are planning previews, not legal answers. Source records are lawyer-entered metadata; a saved URL or prior check does not prove authenticity, currency, or relevance.

**Future work:** Add version history, source provenance, verified citation and current-law status, tagging, matter-specific collections, and permissioned sharing.

### Leads, profile, directory, settings, and help

**How it works:** Leads shows an empty state and links to Profile. Profile displays a read-only example advocate identity, practice area, and jurisdiction. The directory searches three hard-coded illustrative profiles. Settings has a read-only sample workspace and an English-only language selector. Help explains the prototype boundaries.

**Current status:** Navigable demo screens. There is no verified advocate enrollment, real public listing, client lead, contact action, billing, subscription, or multilingual setting.

**Future work:** Build advocate verification and onboarding, opt-in public profiles, consented lead matching and contact, editable account settings, subscription handling, and multilingual support.

## Research workflow features

### Question intake and research plan

**How it works:** The lawyer enters a question at `/app/lawyer/research`. `POST /api/research` runs local source retrieval and returns a fixed research summary and task list: confirm facts and jurisdiction, retrieve statutes, find judgments, and prepare a source-grounded memo. If imported PDF pages match, the response includes up to eight page-linked source cards. It can also rank locally saved, lawyer-entered source metadata by query words. The plan can be saved to SQLite through `/api/research/save` or exported by the browser as TXT.

**Current status:** Working as a planning preview. It does not generate a legal finding, determine current law, or verify citations. Lawyer-entered library matches are shown as unchecked, and public users do not see those private library entries in their research results. Recent workflow results are retained in `sessionStorage` for the current tab, up to 20.

**Future work:** Build a vetted corpus and source review queue, improve question decomposition, persist research to authenticated matters, and introduce supervised answer drafting only after evidence and citation checks are reliable.

### Local PDF corpus import

**How it works:** A lawyer can upload a PDF with material type, title, court/publisher, citation, date, and original source URL. `POST /api/corpus/import` requires an HTTPS URL on an allowlisted India Code, court, or government host. It accepts PDFs up to 20 MB, rejects encrypted or unextractable files, extracts selectable text from bounded pages, computes a SHA-256 file hash, and stores source metadata and page text in SQLite FTS5. Duplicate URL-and-hash pairs are rejected. The original URL, page number, and hash travel with search results.

**Current status:** Working for manually obtained PDFs with selectable text. The URL is metadata supplied by the uploader; AIGAL does not download that URL and compare its bytes with the uploaded file. Indexing is bounded to at most 120 pages, 5,000 characters per page, and roughly 250,000 characters overall. Scanned PDFs require OCR. Imported material is not an approved or current-law corpus.

**Future work:** Add authenticated import permissions, portal ingestion, byte-for-byte comparison with official originals, update monitoring, OCR, richer layout extraction, and an editorial approval process.

### Source retrieval and filters

**How it works:** SQLite FTS5 searches indexed PDF pages using query tokens and ranks matches, with an exact citation match prioritized when present. Results mix statute and case pages and include excerpts. The lawyer can filter displayed results by Supreme Court, Delhi High Court, a five-year recent window, text, material type, and court/publisher. Some filters act on results already returned, rather than running a new server-side search.

**Current status:** Keyword retrieval works without an API key, but coverage depends entirely on local imports. Search ranking is a discovery aid only. A search hit or a five-year date filter says nothing about binding authority, overruling, amendments, or applicability.

**Future work:** Expand source coverage, move filters into indexed server-side search where appropriate, add court hierarchy and legal-status signals, and give each cited passage a reviewed provenance trail.

### Optional semantic search

**How it works:** The source screen can send batches of up to 16 indexed PDF pages to OpenAI's `text-embedding-3-small` after explicit consent. Vectors are stored in SQLite. When a lawyer separately allows semantic search for a question, the backend can embed the question and combine semantic and FTS5 ranks by reciprocal-rank fusion. If the key, index, or consent is absent, it falls back to keyword search.

**Current status:** Implemented but requires a separate `OPENAI_API_KEY` and a built index. The configured Groq text-generation key does not provide this embedding path. Similarity scores do not verify law or source authenticity.

**Future work:** Add index lifecycle management, permissioned embedding jobs, cost and privacy controls, retrieval evaluation, and transparent ranking diagnostics.

### Manual source entry, review, and checking

**How it works:** The source-review screen accepts a lawyer-entered case or statute, citation, court/publisher, HTTPS original URL, optional date, and optional facts/issues/holding/ratio text. Sources can be selected for the current research. A separate checkbox records “I checked the original source and citation” for that session. All selected sources must be marked checked before the local memo outline button is enabled. Lawyer-entered entries can be saved to the local library and reused later; reuse requires a fresh check.

**Current status:** Entry, filtering, selection, checkboxes, and reuse work. The entered content is unverified metadata. The check is a browser-state assertion, not a server-side verification record or guarantee that the source is current or relevant.

**Future work:** Add source comparison to originals, citation parsing, legal-status review, reviewer identity and timestamps, and durable matter-level approval records.

### Case reading draft

**How it works:** On an indexed judgment, after consent, `POST /api/corpus/{document_id}/case-reading` sends text sampled from up to six opening and eight closing indexed pages to the configured text model. The response attempts to separate facts, issue, holding, and ratio. Unsupported fields should be null. The backend requires each populated field to cite a sampled PDF page and checks that its quote occurs in the indexed page text.

**Current status:** Implemented as an optional, unverified AI draft when the text provider responds successfully. The model currently selected for local text generation is Groq `openai/gpt-oss-120b` when `GROQ_API_KEY` is set; OpenAI is a fallback if configured. Quote checks do not prove that a passage was correctly characterized as a holding or ratio. Sampling may miss decisive pages, and the service can return an error when its structured or quote validation fails.

**Future work:** Improve page selection, model reliability and error handling, show full surrounding context, and require a lawyer's signed review before a characterization is reused.

### Memo outline

**How it works:** Once selected sources have been marked checked, React assembles a text outline containing the question, research tasks, selected source metadata, lawyer-entered details, and an explicit open-work section. The outline is created in the browser without a model call. A checkbox marks it reviewed in the current session.

**Current status:** Working as an organizational outline. The checkbox is not a durable approval record. The outline does not determine how authorities apply to facts and does not create a final legal memo.

**Future work:** Store outlines under authenticated matters, support revisions and comments, record approval provenance, and connect verified source snapshots.

### Optional source-grounded AI memo draft and TXT export

**How it works:** From selected, checked indexed PDF pages, the lawyer can request an AI draft after separate consent. `POST /api/research/memo-draft` allows up to six selected page IDs and requires at least one statute page. It sends the question and bounded page text to the configured text provider. The draft has Issue, Law, Precedent, Analysis for lawyer review, Open questions, and Limits. The backend checks section counts, source types, and that each claim's quote occurs in its cited page excerpt. The browser enables TXT export only after the lawyer marks the returned draft reviewed; export includes quotes, original links, and indexed hashes.

**Current status:** Implemented and provider-dependent. Lawyer-entered metadata alone cannot be used for this AI draft; it needs indexed PDF pages. The review check and export are session actions. Exact quote matching does not validate interpretation, relevance, current law, or the legal conclusion. Provider or validation failures may still return an error; this should be presented as an optional draft, not a guaranteed completed memo.

**Future work:** Improve structured-output reliability, add claim-to-source review tools, persist drafts and approvals, verify original-source bytes and current-law status, and require accountable lawyer sign-off before use.

### Document drafting and strategy reports

**How it works:** The Memo screen mentions these as later workflow stages. There is no implementation that drafts a legal document or produces a strategy report.

**Current status:** Planned only.

**Future work:** Design source and fact review, templates, versioning, client permissions, and mandatory lawyer approval before release.

## Technology stack and integration boundaries

| Layer | Current implementation |
| --- | --- |
| Frontend | React 19, TypeScript, Vite 6, CSS, Lucide icons. `App.tsx` renders the dashboard; `GuidedWorkspace.tsx` renders lawyer research. |
| Local API | Python FastAPI with Uvicorn. In development, Vite proxies `/api` to `127.0.0.1:8000`. |
| Storage | SQLite for matters, document metadata, saved research/source records, PDF page index, and optional vectors; document bytes under `backend/data`; browser `sessionStorage` for current research state and review checkboxes. |
| PDF processing | `pypdf` extracts selectable page text. SHA-256 identifies the uploaded bytes. SQLite FTS5 indexes pages. |
| AI text | The backend uses an OpenAI-compatible client with Groq when `GROQ_API_KEY` is configured (`openai/gpt-oss-120b` locally). OpenAI is a separate fallback. AI calls require explicit per-action consent. |
| Embeddings | OpenAI `text-embedding-3-small` with separate `OPENAI_API_KEY`; vectors stored locally and fused with lexical results when consent and indexing are available. |

**API key map:** Dashboard navigation, matter creation, document upload, manual source entry, keyword retrieval, planning previews, saved library, and local memo outline need no key. Case reading and AI memo drafting need a text-provider key and consent. Embedding/index construction and semantic query ranking specifically need an OpenAI key and consent. Keys live in the backend environment or ignored `backend/.env`, never in frontend code.

**Phase 1 limit:** This is a local prototype focused on Indian consumer protection. It has no authenticated accounts, matter-level permissions, verified lawyer enrollment, approved and continuously updated legal corpus, automatic citation validation, or production document-security controls. A saved check or AI-generated draft is not a verified legal opinion.
