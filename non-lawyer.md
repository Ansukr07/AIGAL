# AIGAL Phase 1: Non-lawyer workspace

**Scope:** The public workspace at `/app/user` and its related routes. This describes the implementation in this repository as of 11 October 2026. “Working” means implemented in the local development setup; it does not mean legally verified or production ready.

## Public user workflow

1. **Describe the situation** on Home. AIGAL asks for at least ten characters and suggests a topic.
2. **Confirm or change the topic** on the Understand page. The user chooses a question, document upload, triage, or example lawyer profiles.
3. **Review a planning preview.** A question produces preparation steps and, when the local PDF index has matches, unchecked source excerpts. Follow-up buttons run a new question using the original question plus a suggested prompt.
4. **Review documents or triage.** Documents can be previewed and scanned for visible date and amount patterns. An optional AI guide requires consent. Triage gives rule-based next steps.
5. **Return to activity.** My matters links to questions and documents recorded in the current browser tab's session storage.

## Features, implementation, status, and future work

### 1. Describe an issue and confirm a topic

**How it works:** The Home textarea feeds a `suggestTopic` function in `GuidedWorkspace.tsx`. Regular expressions look for words related to property, employment, consumer, family, or criminal issues; anything else becomes Other. The Understand page shows that suggestion in an editable select. The description and selected topic are saved in `sessionStorage` so a refresh of the same tab can restore the intake step. No API or language model is called.

**Current status:** Working as a simple navigation and organization aid. It can misclassify wording, and the user can correct it. It is not a legal assessment.

**Future work:** Improve multilingual intake and accessibility, add clearer handling of overlapping issues, and validate topic quality with real users. A production intake would also need an account or secure anonymous session and a privacy policy for retained descriptions.

### 2. Ask a legal question and get a planning preview

**How it works:** The frontend sends the question, role `user`, and an optional semantic-search consent flag to `POST /api/research`. FastAPI always returns a fixed public summary and four preparation steps. It searches manually imported, page-indexed PDFs using SQLite FTS5. If relevant pages are found, the result includes limited excerpts with source metadata and original links. If none are found, the preparation steps still appear. The endpoint does **not** call a text-generation model to answer the question. The result is recorded in browser `sessionStorage` and My matters.

**Current status:** Working as a research and preparation preview. It does not give a substantive answer, determine rights, confirm a citation, or establish that a PDF reflects current law. Corpus coverage is small and depends on imported documents. Keyword search works without an API key. Optional semantic ranking needs an indexed embedding set, explicit search consent, and a separate `OPENAI_API_KEY`; Groq is not used for embeddings.

**Future work:** Build and maintain an approved Indian-law corpus, verify provenance and updates, improve retrieval quality and citation checks, and add a reviewed answer workflow with clear escalation when evidence is insufficient.

### 3. Optional source reading draft

**How it works:** This panel appears only when a question retrieves indexed PDF excerpts. After the user checks the consent box, `POST /api/research/reading` sends the question and up to four retrieved excerpts to the configured text provider. With the local `GROQ_API_KEY`, it uses Groq's `openai/gpt-oss-120b` model through the OpenAI-compatible client and requests a structured JSON draft. An OpenAI key is a fallback when Groq is absent. The backend checks that each displayed quote occurs in its cited excerpt. It omits generated points whose quotes cannot be checked; if no generated point is usable, it returns a clearly labeled literal source excerpt for review instead of presenting an unsupported AI explanation.

**Current status:** Implemented and connected to the configured local Groq service, subject to provider availability and the quality of retrieved excerpts. Quote matching checks copied text only. It does not establish source authenticity, legal relevance, current law, or sound legal reasoning. The UI consent label currently says “OpenAI” even when Groq is configured; the surrounding copy says “configured AI provider.” That label needs correction before a presentation or wider use.

**Future work:** Show the actual provider consistently in consent copy, improve error handling and observability, use contiguous page text for better quote grounding, and require provenance and legal review before any answer-like output is relied on.

### 4. Suggested follow-up questions

**How it works:** Three fixed buttons ask about documents and dates, questions for a lawyer, or legal sources to check. Clicking one appends `Follow-up: ...` to the original question and calls the same `/api/research` endpoint again. This is a new planning preview, not a conversational memory or autonomous agent.

**Current status:** Working, with fixed suggestions for every topic.

**Future work:** Make suggestions sensitive to the issue and evidence, avoid repeated questions, and retain a coherent conversation only after account, privacy, and review requirements are in place.

### 5. Upload documents

**How it works:** The browser uploads a file using `multipart/form-data` to `POST /api/documents`. FastAPI accepts PDF, DOCX, TXT, PNG, JPG, and JPEG up to 10 MB. It stores the bytes under `backend/data` using a generated UUID and stores filename/size metadata in a local SQLite database. The public document list stores returned IDs and metadata in `sessionStorage`, up to 50 entries.

**Current status:** Working locally. The bytes persist on the backend, while the public list belongs to the current browser tab session. There is no login, ownership check, encrypted cloud storage, or production retention policy; the development API should stay on localhost.

**Future work:** Add authenticated ownership and authorization on every document endpoint, secure storage, malware scanning, retention/deletion controls, upload progress, and clear limits for sensitive records.

### 6. Document preview

**How it works:** On upload or selection, the backend extracts bounded text from TXT, DOCX, and selectable PDFs. It uses `pypdf` for PDF text and reads DOCX XML from the ZIP package. The browser embeds PDF files in an iframe and displays uploaded images through `/api/documents/{id}/file`. A refresh can reload preview text using `/api/documents/{id}/preview` when the document ID remains in the tab session.

**Current status:** Working for selectable text and visual PDFs/images. Scanned PDFs and image text are not OCRed. Extracted text may omit layout or tables, so it must be checked against the original.

**Future work:** Add OCR, page-level citations, robust table/layout extraction, redaction tools, and access controls for previews and files.

### 7. Dates and amounts reading aid

**How it works:** A React component runs regular expressions over extracted preview text. It displays up to eight unique date-like strings and eight rupee or `Rs.` amount-like strings. It does not send the text to an external service.

**Current status:** Working as pattern detection only. It can miss dates or amounts, and it does not determine what a date means, whether a deadline applies, or who owes money.

**Future work:** Add page references, support more formats and Indian languages, distinguish quoted or historical amounts, and require user confirmation before any value enters a matter timeline.

### 8. AI plain-language document guide

**How it works:** For a document with selectable text, the user must explicitly consent. `POST /api/documents/{id}/simplify` extracts text again and sends up to 8,000 characters, plus the document name and restrictive instructions, to the configured text model. The current local configuration uses Groq when `GROQ_API_KEY` is present; otherwise it can use OpenAI when configured. The UI renders the returned Markdown with sections for what the document says, dates and amounts to check, and questions to ask a lawyer.

**Current status:** Implemented and available when the local provider is configured and responding. The guide is labeled unverified. It may make mistakes, does not assess validity or enforceability, and cannot process scanned-image text without OCR. Availability should not be presented as guaranteed because it depends on the external provider.

**Future work:** Add stronger grounding against source spans, better handling of long documents and tables, OCR, provider-specific consent wording, privacy controls, and a way to flag or correct misleading output.

### 9. “Do I need a lawyer?” triage

**How it works:** The form requires a short situation description, an issue type, an urgency answer, and a prior-resolution answer. React rules treat a reported near deadline/safety/hearing/notice concern or Criminal category as a reason to speak with a qualified lawyer promptly. A consumer issue marked nonurgent with no direct resolution attempt suggests self-help first. All other combinations suggest that a lawyer may help assess the situation. The See guidance button validates missing answers, then displays and scrolls to the result. No API key or backend call is involved.

**Current status:** Working as a rule-based informational guide. It cannot evaluate an actual legal deadline, emergency, or case merits. The user must identify urgency themselves.

**Future work:** Improve accessibility and language coverage, add better issue-specific pathways and safe emergency messaging, and review every rule with qualified legal practitioners before broader release.

### 10. Self-help preparation steps

**How it works:** A static React page asks the user to write a timeline, gather documents, identify dates, and prepare questions. A button opens example lawyer profiles. There is no generated advice, backend request, or API key.

**Current status:** Working as general preparation content, not a case-specific plan or legal advice.

**Future work:** Add reviewed, jurisdiction-specific checklists and links to trustworthy official processes, with publication dates and maintenance ownership.

### 11. Find a lawyer

**How it works:** The frontend filters three hard-coded illustrative profiles by name/practice area and location. Clicking View profile opens more sample details. The contact area explicitly says connections are unavailable.

**Current status:** Demo only. The profiles are not verified, searchable real lawyers; there is no contact, booking, payment, or matching service.

**Future work:** Implement advocate enrollment verification, opt-in profiles, privacy-preserving matching and consent, availability/contact workflows, and moderation.

### 12. My matters and activity history

**How it works:** Asking a question or uploading a document adds an item to a `sessionStorage` list. A question item reopens its saved research preview if it remains among the recent session results; a document item reopens its preview using the stored document ID. Research history is capped at 20 previews. The lawyer-connections section is an empty state because connection creation is not implemented.

**Current status:** Working within the same browser tab session and across refreshes of that tab. It is not an account-based matter record and may disappear when the tab session ends. Uploaded files remain on the local backend even if the tab history disappears.

**Future work:** Add accounts, secure cross-device matter persistence, ownership checks, deletion/export, and a real consented lawyer-connection record.

## Technology stack and data flow

| Layer | Current implementation |
| --- | --- |
| Frontend | React 19, TypeScript, Vite 6, CSS, and Lucide icons. Public routes are selected from `window.location.pathname` in `GuidedWorkspace.tsx`. |
| Local API | Python FastAPI served by Uvicorn. Vite proxies `/api` to `127.0.0.1:8000` during local development. |
| Storage | SQLite for local metadata and imported source indexes; document bytes in `backend/data`; browser `sessionStorage` for public history and navigation state. |
| Document processing | `pypdf` for selectable PDF text; Python ZIP/XML processing for DOCX; plain UTF-8 decoding for TXT; browser native PDF/image display. |
| Source retrieval | SQLite FTS5 keyword search over manually imported PDF pages. Optional OpenAI embeddings and local vector storage provide hybrid ranking after separate consent and setup. |
| Text generation | Consent-gated Groq API with `openai/gpt-oss-120b` in the current local configuration; OpenAI is a fallback if separately configured. The key is loaded by the backend from ignored `.env`, never exposed to the frontend. |

**API key boundary:** Basic intake, question planning, keyword retrieval, upload, previews, reading aid, triage, self-help, sample profiles, and session history need no API key. The AI document guide and source reading draft need a configured text-provider key plus per-action consent. Semantic embeddings need `OPENAI_API_KEY` specifically. A configured key does not make legal sources verified.

## Phase 1 presentation language

The public workspace helps someone organize an issue, inspect their own documents, see local source excerpts, and decide which questions to take to a lawyer. Its AI features are optional, consent-gated reading aids. It does not yet provide legal advice, a verified current-law answer, a real lawyer connection, or secure production accounts.
