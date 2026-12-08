# Legal AI lawyer-side crews

This package implements the lawyer-side pipeline from the specification:
three CrewAI role-teams wrapped as LangGraph worker nodes, plus the LangGraph
gate layer (verification, citations, compliance, approval) and the Source
Provider that owns every legal source.

- `ResearchCrew`: query decomposition, statute retrieval, case retrieval, and memo synthesis.
- `DraftingCrew`: fact intake, cause-of-action mapping, drafting, and citation insertion.
- `StrategyCrew`: case theory, risk analysis, opposing-counsel simulation, and recommendation.
- `SimilarCaseAgent`: single-agent LangGraph node (fact pattern → hybrid search → rerank → compare).
- `VerificationAgent`: deterministic span check first, LLM support check last; drops unverified claims.
- `CitationProvider`: deterministic, formats registry citations only; never invents one.
- `ComplianceAgent`: bar-council conduct check against rules ingested in the KB.
- `ApprovalGate`: `interrupt()` for the lawyer; audit-logs AI vs lawyer-reviewed content.
- `SourceProvider`: SQLite registry, section-aware ingestion, BM25 + Chroma dense search, citation resolver, span fetcher.

All crews are stateless (`memory=False`) and return structured handoffs.

## Pipeline

```
START ─► worker (research | drafting | strategy | similar_cases)
          │ typed handoff with claims[]
          ▼
        verify ──fail (≤ 2 loops)──► same worker with failed_claims
          │ pass
          ▼
        cite ─► comply ─► approve (interrupt) ─► END
```

## Install

```powershell
uv venv .venv --python 3.12
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
```

Supply an LLM accepted by CrewAI and Source Provider tools when constructing a crew. The tool names expected by the crews are in `legal_ai_agents/lawyer_side/tool_contracts.py`; `legal_ai_agents/shared/source_provider.py` provides that surface on top of the local SQLite knowledge base. Legal currentness and review still require operator validation.

## Knowledge-base ingestion

The local source corpus is under `knowledge_base/`. Extract it into the shared registry used by all agents:

```powershell
.\.venv\Scripts\python.exe -m legal_ai_agents.shared.ingest_kb
```

This extracts local PDFs with PDFium, chunks long sections at sentence boundaries, stores source hashes and manifest provenance, and writes an ingestion report under `knowledge_base/00_governance/source_registry/`. Re-running is idempotent. Unreadable or scanned files are listed as quarantined; the original files are never modified. Case law remains excluded as declared in the KB README.

The default index is SQLite with BM25 retrieval. To add a persistent local Chroma vector index, install the optional dependency and run:

```powershell
uv pip install --python .\.venv\Scripts\python.exe ".[vector]"
.\.venv\Scripts\python.exe -m legal_ai_agents.shared.ingest_kb --vectors
```

Chroma uses `all-MiniLM-L6-v2` through its ONNX embedding function on first use, which may download model files. The shared chunker keeps chunks below that model's 256-token input window and records page anchors. The demo and `SourceProvider` automatically use the adjacent `.chroma` directory when it exists; set `AIGAL_VECTOR_DB_PATH` only to override that location. Keep source review and currentness status in the provenance record; ingestion does not establish legal authority or completeness.

## Private matter documents

Use **Shared · Matter Workspace** in the demo to create a matter, upload PDF/TXT/Markdown files, or save pasted notes. Matter files are stored in `aigal_matters.sqlite3` and `aigal_matters.sqlite3.chroma` by default, separate from the shared legal KB database and vector index. Each matter has its own Chroma collection. Chunks use the local Sentence Transformers model `sentence-transformers/all-mpnet-base-v2`, distinct from the KB's `all-MiniLM-L6-v2`; override the model or paths with `AIGAL_MATTER_EMBEDDING_MODEL`, `AIGAL_MATTER_DB_PATH`, and `AIGAL_MATTER_VECTOR_DB_PATH`.

Select an active matter in the sidebar. Research, strategy, drafting, similar-case, and full-pipeline runs retrieve up to 24 semantic candidates from only that matter, rerank them using semantic similarity plus query-term coverage, and augment the generation context with the six highest-ranked excerpts and their document/page/chunk provenance. CrewAI then generates the response while its legal research tools search the shared legal KB; legal propositions and citations must still come from that KB. Original uploads and extracted text are persisted locally. The local demo does not encrypt this store and has no sign-in or matter-level authorization, so it is not ready for multi-user or production client data. Retrieved excerpts are sent to the configured LLM provider when an agent runs. Scanned PDFs without a text layer need OCR before ingestion.

Layout:

```
legal_ai_agents/
├── lawyer_side/      # lawyer-side pipeline
│   ├── crew/         # CrewAI role-teams: research.py, drafting.py, strategy.py
│   ├── graph/        # LangGraph pipeline: state, builder, and the
│   │                 # verification/citation/compliance/approval/similar-case nodes
│   ├── base.py, models.py          # stateless crew wrapper + typed handoffs
│   └── settings.py, tool_contracts.py
├── user_side/        # Intent Router, Clarification, Guidance, Matchmaking (deterministic first pass)
└── shared/           # Source Provider + LLM plumbing (used by both sides)
```

Running the lawyer graph end-to-end:

```python
from legal_ai_agents import (
    SourceProvider, build_lawyer_graph, lawyer_llm,
    set_default_provider,
)

kb = SourceProvider("legal_kb.sqlite3")   # then kb.ingest_source(...) your material
set_default_provider(kb)

graph = build_lawyer_graph(provider=kb, llm=lawyer_llm())
state = graph.invoke(
    {"query": "...", "intent": "research", "jurisdiction": "SC", "domain": "labour"},
    {"configurable": {"thread_id": "matter-1"}},
)  # pauses at the approval gate
state = graph.invoke(
    __import__("langgraph.types", fromlist=["Command"]).Command(
        resume={"status": "approved", "by": "adv_sharma"}
    ),
    {"configurable": {"thread_id": "matter-1"}},
)
```

The default LLM factory runs Qwen 3.8 27B (`groq/qwen/qwen3.8-27b`) for every
agent except the Drafting crew, which keeps GPT-OSS 120B
(`groq/openai/gpt-oss-120b`). Copy `.env.example` to `.env`, set `GROQ_API_KEY`,
and load it with your deployment's secret manager. Override the defaults with
`LEGAL_AI_MODEL` (all non-drafting agents) and `LEGAL_AI_DRAFTING_MODEL` (the
Drafting crew); lower `AIGAL_MAX_TOKENS` when the account enforces a 1,000
output-token/minute cap. The LLM wrapper retries Groq's per-minute rate limits
automatically.

## Demo workspace

Run the Streamlit **Agent Lab**:

```powershell
.\.venv\Scripts\streamlit.exe run demo/app.py
```

Pick an agent from the sidebar dropdown (grouped **⚖️ Lawyer side / 🧰 Shared / 👤 User side**):

- **Lawyer side** — Research, Drafting, and Strategy crews (CrewAI), Similar Case Agent,
  Verification Agent, Citation Provider, Compliance Agent, Approval Gate, and the
  full LangGraph pipeline (worker → verify → cite → comply → approve with a real
  `interrupt()` pause you can approve/reject in the UI).
- **Shared** — the Source Provider KB: ingest your own statutes, case law, and
  bar-council rules, browse the registry, and try hybrid search.
- **User side** — Intent Router, Guidance, Clarification, Matchmaking: shown with
  their build plans; not built yet.

### Live court data for the Similar Case Agent

`demo/ecourts_mcp_demo.py` runs the Similar Case Agent's retrieval step against
live Indian court records through the eCourtsIndia MCP server
(`https://mcp.ecourtsindia.com/mcp`): it briefs an anchor CNR, reads the statutes
on the record, and searches decided cases citing the same provisions. Standard
library only, so it needs no extra install; set a Partner API key first.

```powershell
$env:ECOURTS_MCP_TOKEN = "eci_live_..."   # https://ecourtsindia.com/dashboard/api/keys
python demo/ecourts_mcp_demo.py tools     # free: list the server's 45 tools
python demo/ecourts_mcp_demo.py similar --cnr KAHC020147022026 --since 2023-01-01
```

Every paid command prints its cost and asks first; `--dry-run` prints the exact
request without spending, and `--yes` skips the prompt in scripts. Rates shown
are base rates, so Pay-As-You-Go accounts see 3x. The token is read from the
environment and never written to the repository. Retrieved court data is a
source of record for the lawyer to verify, not an automated citation.

The Streamlit Similar Case Agent exposes the same live source behind a **Live
eCourtsIndia case law** toggle. Enter a CNR in **Anchor CNR (optional)** to brief
that case — parties, statutes on the record, hearings and order index — and use
the fact-pattern box as the subject terms for the similarity search; with no
subject terms it falls back to the brief's own fields. **Include final hearings
and orders** fetches each match's hearing history and order index with
`get_case_brief`; **Fetch final order PDF** calls `get_order_markdown` with
`includePdf: true` and returns a 24-hour link to the signed true copy. The server
also checks whether the PDF's internal date matches the order index — court
portals reuse `order-N.pdf` names — and the UI shows that verdict instead of
hiding it.

The application contains no mock facts, prompts, or output. The checked-in legal
corpus is indexed in the shared registry; every agent grounds its claims in that
registry (`source_id` + exact span). Set `GROQ_API_KEY` in `.env` to run the CrewAI
crews and LLM-backed checks; the LangGraph nodes still run in deterministic mode
without it.

