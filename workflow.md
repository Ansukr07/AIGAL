# AIGAL Phase 1: Presentation workflow

**Purpose:** Walk an audience through what a public user and a lawyer can do in the current local prototype. This reflects the implementation as of 11 October 2026. AIGAL organizes information and supports source review; it does not yet deliver verified legal advice or a real user-to-lawyer referral.

## One-minute opening

> AIGAL has two workspaces. The public workspace helps a person describe a problem, organize documents and questions, and decide whether to seek professional help. The lawyer workspace helps an advocate manage local matters, search imported legal PDFs, review sources, and prepare a research outline or optional AI draft. Every retrieved source and AI interpretation still requires human checking.

## The two journeys at a glance

```mermaid
flowchart LR
  U[Public user describes issue] --> T[Confirms suggested topic]
  T --> Q[Question planning preview]
  T --> D[Document preview and reading aid]
  T --> R[Rule-based triage]
  Q --> H[My matters: session history]
  D --> H
  R --> S[Self-help or example lawyer profiles]

  L[Lawyer opens dashboard] --> M[Creates or selects a matter]
  M --> LQ[Research question]
  LQ --> X[Local PDF search and research plan]
  X --> V[Checks original sources and citations]
  V --> O[Local memo outline]
  O --> A[Optional consent-gated AI memo draft]
  A --> E[Lawyer reviews and exports TXT]
```

**Important handoff boundary:** The public “Find a lawyer” profiles are illustrative. There is no live contact, booking, lead creation, or automatic transfer of a public user's question or files into a lawyer matter. The two flows can be presented side by side, but a cross-role handoff is future work.

## Public user journey: screen-by-screen

### 1. Start at Home — describe the situation

**Route:** `/app/user`

The user types what happened. At least ten characters are required to continue. A keyword-based function suggests Property, Employment, Consumer, Family, Criminal, or Other. This is a navigation aid, not an AI or legal diagnosis. The user can also go directly to a question, document upload, triage, or example profiles. Browser-supported speech recognition can fill the text field; it depends on the browser and is not AIGAL transcription infrastructure.

**Presenter action:** Enter a short consumer refund scenario and click Continue.

### 2. Confirm the topic and choose a path

**Route:** `/app/user/understand`

The page repeats the user's description and shows the suggested topic in an editable menu. The user corrects it if needed, then chooses Ask a question, Upload a document, Do I need a lawyer?, or Explore lawyer profiles. The intake text and topic are kept in this tab's `sessionStorage` across refreshes.

**Presenter line:** “The person stays in control of the topic; the suggestion is based on words in their description.”

### 3A. Ask a legal question

**Route:** `/app/user/ask`

The browser posts the question to the local FastAPI research endpoint. The response contains a fixed plain-language preparation summary and steps, such as collecting dates, agreements, notices, and questions for an advocate. SQLite FTS5 searches any manually imported PDF pages and may add unchecked, page-linked excerpts. If the local index has no match, the steps still appear. Suggested follow-up buttons rerun the endpoint with a fixed follow-up question. This is a planning preview; it does not decide the user's rights.

If excerpts are present, an **optional source reading draft** appears. The user must consent before the question and retrieved excerpts go to the configured text provider. The backend displays only AI points with quotes found in the cited excerpt, or a clearly labeled literal excerpt if the draft cannot be grounded. Quote matching does not verify the legal interpretation or current law.

**Presenter action:** Run a question, show the preparation steps and source labels, then explain the optional consent step. Provider-dependent AI output should be treated as a bonus, not the sole demonstration path.

### 3B. Upload and understand a document

**Route:** `/app/user/documents`

The user uploads a PDF, DOCX, TXT, PNG, or JPG file up to 10 MB. The backend saves the bytes locally and returns an ID. TXT, DOCX, and selectable PDFs receive a bounded text preview; PDFs and images also get a visual preview. A browser-side reading aid highlights date-like and rupee amount-like strings without interpreting them. Scanned PDFs and images do not receive OCR text in Phase 1.

For a document with selectable text, the user may consent to an **AI plain-language guide**. The backend sends up to 8,000 extracted characters to the configured text model and returns sections on what the text says, dates and amounts to check, and questions for a lawyer. The guide is unverified and must be compared with the original. The document remains in the local backend; its list entry remains in this browser tab's session history.

**Presenter action:** Upload a nonsensitive example TXT or selectable PDF, show preview and reading aid, then describe the optional AI guide and its consent.

### 3C. Check whether to speak with a lawyer

**Route:** `/app/user/triage`

The user describes the situation and selects an issue category, whether a hearing/notice/safety concern/deadline is near, and whether direct resolution has been tried. See guidance validates that all inputs are present and scrolls to a result. A reported urgent concern or Criminal category prompts professional guidance. A nonurgent consumer issue with no direct resolution attempt offers self-help first. Other combinations suggest a lawyer may help assess the facts. The decision is a simple rule in React, not an AI assessment of an actual deadline or emergency.

**Presenter action:** Show a nonurgent consumer example, then change urgency to Yes to show how the result changes.

### 4. Explore self-help and example lawyers

**Routes:** `/app/user/self-help` and `/app/user/lawyers`

Self-help offers four static preparation steps: create a timeline, gather documents, identify dates, and prepare questions. Find a lawyer filters three hard-coded sample profiles by practice and location. Profile details explicitly say that connection is unavailable. There is no verified advocate enrollment, live matching, contact, or booking.

**Presenter line:** “These screens show the intended next step, while the real referral service is still planned.”

### 5. Return to My matters

**Route:** `/app/user/matters`

Questions and uploaded documents create activity entries. Clicking a question reopens its saved preview while it remains in this tab's research history; clicking a document reloads its preview by stored ID. This is session activity, not an authenticated, shared, or permanent case file. The Lawyer connections area is an honest empty state.

## Lawyer journey: screen-by-screen

### 1. Open the professional dashboard

**Route:** `/app/lawyer`

The overview shows counts for local matters, saved research/source records, and documents, alongside three labeled sample matters. Leads is fixed at zero. Navigation opens My matters, Documents, Saved library, Leads, Profile, and Lawyer directory. Direct `?view=...` links load those sections; internal clicks currently change the screen without updating the URL, so a refresh may return to Overview.

**Presenter action:** Point out the sample tags, then open My matters.

### 2. Create or select a matter

**Route:** `/app/lawyer?view=My%20matters`

New matter collects title, client name, and the currently fixed Consumer protection domain. FastAPI assigns a UUID and stores the record in local SQLite. The list can be searched. Selecting a matter shows a basic detail page; Start research carries a suggested question based on its title into the research workflow. There is no client portal, team access, or matter-document link yet.

**Presenter action:** Create a clearly fictional matter and use Start research.

### 3. Organize the research question

**Route:** `/app/lawyer/research`

The lawyer enters or edits a question. The endpoint returns a deterministic research task list, not a legal finding. It searches the local PDF index and may show page-linked statute and case excerpts; it may also surface matching lawyer-entered library records, marked unchecked. The lawyer can filter displayed sources by court and recent date, save the plan to SQLite, or export the plan as TXT. Recent research results remain in this tab's `sessionStorage`.

**Presenter line:** “The tool accelerates organizing and finding candidate material; the advocate still establishes what the sources mean.”

### 4. Build or inspect the source index

**Route:** `/app/lawyer/research/sources`

The lawyer can import a selectable-text PDF with source type, title, citation, court/publisher, date, and an HTTPS original-source link from an allowed official domain. The backend records the uploaded PDF's SHA-256 hash and indexes bounded page text in SQLite FTS5. The link identifies where to inspect the original; AIGAL does not compare the uploaded bytes with the web original or determine whether the law is current. Scanned PDFs need OCR.

Alternatively, the lawyer may enter source metadata and facts/issues/holding/ratio manually, save it in the local library, and reuse it later. Such entries remain lawyer supplied and unchecked until reviewed again in the current research.

**Presenter action:** Show an already imported example PDF and its page-linked excerpt, then show the import form without depending on a live upload.

### 5. Select and check sources

The source review screen filters by material, court/publisher, text, and a five-year recent window. The lawyer opens an original link, checks the citation and relevant page, selects sources, and marks each chosen source checked. These checkboxes enable the memo outline. They record a browser-session assertion; they do not perform an automated citation or current-law check.

For an indexed judgment, the lawyer can optionally consent to an AI **case reading draft**. It samples opening and closing indexed pages and attempts Facts, Issue, Holding, and Ratio. Each populated point must quote a sampled page. The lawyer must still distinguish a court holding from submissions and review the full judgment.

### 6. Prepare the memo outline

**Route:** `/app/lawyer/research/memo`

After selected sources are marked checked, React assembles a local text outline from the question, research tasks, and entered source details. It contains open work and awaits review. This step needs no AI key and does not produce a final legal conclusion. The review checkbox applies only to the current session.

### 7. Optionally request an AI memo draft, review, and export

The optional AI draft requires selected and checked **indexed PDF pages**, including at least one statute page, plus explicit consent. The backend sends up to six pages and the question to the configured text provider. It asks for Issue, Law, Precedent, Analysis for lawyer review, Open questions, and Limits. It validates the section structure and checks each cited quote against the selected page excerpt. Provider or quote-validation errors can stop this optional step.

The lawyer compares every point with the original pages and the matter facts, marks the draft reviewed in the browser, and can export TXT containing quotes, original links, and indexed hashes. This is a reviewable draft, not an approved legal opinion. Formal sign-off, document drafting, and strategy reports are later phases.

## Shared technology and where AI appears

| Capability | Implementation | API key needed? |
| --- | --- | --- |
| Interface and navigation | React 19, TypeScript, Vite, CSS, Lucide icons | No |
| Local services | FastAPI and Uvicorn; Vite proxies `/api` to port 8000 | No |
| Matters, metadata, saved plans | SQLite | No |
| Document and PDF text extraction | Local file storage, `pypdf`, DOCX XML extraction | No |
| Primary-source keyword search | SQLite FTS5 over manually imported PDF pages | No |
| Source reading, document guide, case reading, AI memo draft | Consent-gated text generation; locally configured Groq `openai/gpt-oss-120b`, with OpenAI fallback | Yes, text-provider key |
| Optional semantic PDF ranking | OpenAI embeddings stored locally and combined with keyword ranks | Yes, separate `OPENAI_API_KEY` and consent |
| Triage, topic suggestion, self-help, example profiles | React rules or static data | No |

The API key stays in the backend environment, not in browser code. AI features depend on provider availability. Basic planning and keyword search continue without text generation.

## Suggested live presentation order

1. **Public intake:** Describe a fictional consumer issue and correct the suggested topic.
2. **Public preparation:** Ask a question, show steps and unchecked sources, and explain optional source reading consent.
3. **Public documents and choice:** Preview a safe sample document, show the dates/amounts aid, then run triage. Show the self-help and sample lawyer end states.
4. **Lawyer dashboard:** Create a fictional local matter and open research from it.
5. **Lawyer evidence path:** Show imported PDF excerpts, original links, manual citation check, and source selection.
6. **Lawyer output:** Create the local outline. Explain the optional AI case reading and memo draft, then show the review and TXT export conditions.
7. **Close with the boundary:** The public and lawyer workspaces are separate today. Verified sources, real matching, secure accounts, and formal review are the next production milestones.

## Honest Phase 1 status to state aloud

**Working locally:** Public intake, rule-based topic suggestion and triage, planning previews, document upload and preview, date/amount pattern aid, session history, lawyer matter creation, saved plans/source metadata, manual PDF indexing and keyword retrieval, source selection, local memo outline, and TXT export.

**Optional and provider-dependent:** Plain-language document guides, source reading drafts, case reading drafts, AI memo drafts, and separately configured semantic embeddings.

**Demo or planned:** Real lawyer identity verification, public-to-lawyer handoff, leads, contact/booking, authenticated accounts, verified and continuously updated law, formal legal approval, legal document drafting, and strategy reports.
