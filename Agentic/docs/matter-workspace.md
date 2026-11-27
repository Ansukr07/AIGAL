# Matter-scoped evidence workspace

Client documents and notes belong to an active legal matter, not to the shared
SourceProvider registry of statutes, rules, and precedent. The Streamlit demo
uses the separate `MatterStore` for this user-provided evidence.

```mermaid
flowchart LR
    UP[Lawyer uploads PDF/TXT/MD or pastes notes] --> EX[Extract text and preserve original]
    EX --> CH[Chunk with page and document provenance]
    CH --> DB[(Separate matter SQLite database)]
    CH --> EMB[Local all-mpnet-base-v2 embeddings]
    EMB --> VC[(Separate Chroma directory<br/>one collection per matter)]
    Q[Research query, facts, or strategy input] --> RET[Retrieve top 24 semantic candidates<br/>scoped to active matter]
    VC --> RET
    RET --> RR[Rerank by semantic score<br/>and query-term coverage]
    RR --> AUG[Augment prompt with top 6<br/>provenanced evidence excerpts]
    AUG --> CREW[Research, Drafting, Strategy, Similar Case]
    KB[(Shared legal KB: all-MiniLM-L6-v2)] --> CREW
    CREW --> GEN[LLM generates structured response<br/>using augmented matter context + legal KB tools]
```

## Storage and retrieval

- Default paths are `aigal_matters.sqlite3` and `aigal_matters.sqlite3.chroma`;
  `AIGAL_MATTER_DB_PATH` and `AIGAL_MATTER_VECTOR_DB_PATH` override them.
- Each matter gets a UUID and a dedicated Chroma collection. Search requires a
  matter ID and only queries that matter's collection.
- Original upload bytes, extracted text, document hashes, page numbers, and
  chunks are persisted in the matter SQLite database. PDF, Markdown, and UTF-8
  text are accepted; image-only PDFs are rejected until OCR is supplied.
- The matter embedding model defaults to
  `sentence-transformers/all-mpnet-base-v2`, configurable with
  `AIGAL_MATTER_EMBEDDING_MODEL`. Sentence Transformers computes vectors on the
  local machine; model weights may download on first use. This model and its
  Chroma directory are separate from the shared KB model and directory.
- Research, Strategy, Drafting, Similar Case, and Full Pipeline use an explicit
  RAG preparation sequence: retrieve up to 24 semantic candidates from the
  selected matter, rerank them using semantic similarity plus lexical query
  term coverage, and augment the worker input with the top six excerpts and
  document/page/chunk provenance. The CrewAI worker then generates the
  structured response with that augmented evidence context. Its legal-source
  tools continue retrieving from the shared SourceProvider. Client documents
  are evidence and never legal authorities.

## Deployment limits

The demo currently stores data locally without database encryption, user
authentication, or matter-level authorization. Matter collections prevent
cross-matter search in the application API, but they do not provide a complete
multi-user security boundary. Do not expose this demo to multiple lawyers or
use it for production client data until identity, authorization, encryption,
retention, and deletion controls are implemented. When an LLM agent runs, its
retrieved evidence excerpts are sent to the configured LLM provider.
