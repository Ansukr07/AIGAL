# Knowledge base, ingestion, and chunk flow

How the `knowledge_base/` corpus becomes registry sources and chunks, and how
those chunks reach the agents and the LangGraph orchestration.

Source of truth: `legal_ai_agents/shared/ingest_kb.py`,
`legal_ai_agents/shared/source_provider.py`, `knowledge_base/README.md`, and
`demo/app.py`.

## 1. Architecture at a glance

```mermaid
flowchart TB
    subgraph CORPUS["knowledge_base/ — immutable originals"]
        LEG["01_legislation/<br/>central acts + Karnataka acts"]
        CONST["06_constitutional_law/"]
        RULES["05_court_rules/"]
        PROC["04_legal_procedures/"]
        CASES["03_precedent_citation/<br/>excluded unless --include-cases"]
    end

    subgraph GOV["00_governance/source_registry/"]
        MANIFEST["resource_manifest.csv<br/>id, kind, path, authority, url, status"]
        IREPORT["ingestion_report.json<br/>counts + per-file result"]
    end

    CLI["ingest_kb CLI<br/>python -m legal_ai_agents.shared.ingest_kb"]
    EXTRACT["Text extraction<br/>PDFium pages / UTF-8"]
    PROV["Provenance record<br/>SHA-256, manifest metadata, review flags"]
    CHUNK["Section-aware chunker<br/>1200 chars / 200 tokens"]
    EMBED["Optional dense vectors<br/>Chroma collection aigal_legal_chunks"]

    subgraph DB["SQLite registry — aigal_demo_kb.sqlite3"]
        SOURCES[("sources<br/>stable source_id + full text<br/>+ metadata + provenance_json")]
        CHUNKS[("chunks<br/>chunk_id, source_id,<br/>section, page, text")]
        CVECS[("chunk_vectors<br/>optional custom-embedder vectors")]
    end

    subgraph IDX["Retrieval indexes"]
        BM25["BM25 index<br/>lazy, in memory"]
        CHROMA[("Chroma .chroma/<br/>cosine HNSW")]
    end

    subgraph AGENTS["Agents and orchestration"]
        TOOLS["SourceProvider tools()<br/>hybrid_search, get_statute,<br/>get_case, get_chunk, get_span, ..."]
        CREWS["CrewAI crews<br/>Research / Drafting / Strategy"]
        NODES["LangGraph nodes<br/>SimilarCase, Verification,<br/>Citation, Compliance, Approval"]
        GRAPH["build_lawyer_graph()"]
    end

    CORPUS --> CLI
    CASES -.->|"skipped by default"| CLI
    MANIFEST --> CLI
    CLI --> EXTRACT --> PROV --> CHUNK
    CHUNK --> SOURCES
    CHUNK --> CHUNKS
    CHUNK --> BM25
    CHUNK --> EMBED --> CHROMA
    CHUNKS --> CVECS
    CLI --> IREPORT
    SOURCES --> TOOLS
    CHUNKS --> TOOLS
    BM25 --> TOOLS
    CHROMA --> TOOLS
    TOOLS --> CREWS
    TOOLS --> NODES
    CREWS --> GRAPH
    NODES --> GRAPH
```

The important boundary: **the corpus files are never modified**. All derived
state (extracted text, chunks, vectors, provenance) lives in SQLite plus the
optional adjacent Chroma directory.

## 2. Ingestion pipeline

Entry point: `python -m legal_ai_agents.shared.ingest_kb`.

```mermaid
flowchart TD
    A["ingest_kb CLI"] --> B["load_manifest()<br/>read resource_manifest.csv<br/>keyed by relative path"]
    B --> C["open SourceProvider(db)<br/>create/upgrade schema<br/>attach db.chroma if present"]
    C --> D["remove legacy README.md sources<br/>policy docs are not legal authority"]
    D --> E{"walk rglob('*')<br/>files: .pdf .txt .md"}

    E -->|"00_governance/ or 99_quarantine/"| S1["skip"]
    E -->|"03_precedent_citation/<br/>and not --include-cases"| S2["skipped:<br/>case corpus excluded by KB scope"]
    E -->|"unregistered .txt/.md<br/>and not manifest / extracted_text"| S3["skipped:<br/>unregistered explanatory text"]
    E --> F["sha256(file bytes)"]

    F --> G{"same path + same sha256<br/>already registered?"}
    G -->|"yes"| H["remove superseded versions for path<br/>status: unchanged"]
    G -->|"no"| I["ingest_file(path, manifest row)"]

    I --> J{"file type"}
    J -->|".pdf"| J1["PDFium: extract every page<br/>join with [PAGE n] markers"]
    J -->|".txt / .md"| J2["read UTF-8"]
    J1 --> K{"extractable text?"}
    J2 --> K
    K -->|"no — likely scanned"| Q["report status: quarantined<br/>original file untouched"]
    K -->|"yes"| L["build provenance<br/>path, sha256, authority, url,<br/>manifest_status, page_count,<br/>legal_review=pending,<br/>currentness=unverified,<br/>licence=unverified"]
    L --> M["ingest_source()"]

    M --> N["stable source_id<br/>SRC- prefix + kind + sha1[:10]<br/>idempotent on title + text hash"]
    N --> O["section-aware chunking"]
    O --> P["INSERT sources + chunks<br/>+ optional vectors"]
    P --> R["remove superseded versions<br/>for the same file path"]
    R --> E
    H --> E
    S1 --> E
    S2 --> E
    S3 --> E
    Q --> E
    E -->|"done"| T["write ingestion_report.json<br/>print summary counts"]
```

### CLI options

| Flag | Default | Meaning |
| --- | --- | --- |
| `--root` | `knowledge_base` | Corpus root to walk |
| `--db` | `aigal_demo_kb.sqlite3` | SQLite registry path |
| `--include-cases` | off | Overrides the manifest's case-law exclusion |
| `--vectors` | off | Also build/update the persistent Chroma index |
| `--report` | `knowledge_base/00_governance/source_registry/ingestion_report.json` | Where to write the run report |

Vector directory resolution:

- `--vectors` → `Path(str(db) + ".chroma")`
- otherwise auto-attach only if `db.chroma` already exists
- the demo honours `AIGAL_KB_PATH` and `AIGAL_VECTOR_DB_PATH` overrides

### Provenance captured per file

`resource_id`, `path`, `sha256`, `authority`, `canonical_url`,
`manifest_status`, `acquired_at`, `extraction` (`pypdfium2` or `utf-8`),
`page_count`, `legal_review` (`pending`), `currentness` (`unverified`),
`language`, `licence` (`unverified`).

Nothing is marked legally verified just because ingestion succeeded; review and
currentness remain operator tasks.

## 3. How a document becomes chunks

```mermaid
flowchart LR
    TEXT["Extracted source text<br/>PDF pages marked [PAGE n]"] --> KIND{"source kind"}

    KIND -->|"statute"| SPLIT["split at headings<br/>Section / CHAPTER / ARTICLE"]
    KIND -->|"case, rules, template"| PARA["split at blank lines<br/>merge paragraphs under 1200 chars"]

    SPLIT --> PAGES["split into [PAGE n] blocks"]
    PARA --> PAGES

    PAGES --> LIMIT{"under 1200 chars<br/>and 200 tokens?"}
    LIMIT -->|"yes"| MAKE["chunk"]
    LIMIT -->|"no"| SENT["split on sentence boundaries<br/>30-word overlap between chunks"]
    SENT --> MAKE

    MAKE --> ID["chunk_id = CHK- + first 12 hex of sha1(...)<br/>keeps section label + page anchor"]
    ID --> TABLE[("chunks table")]
    ID --> BM["BM25 in-memory index"]
    ID --> VEC[("chunk_vectors and/or Chroma")]
```

Chunking constants (`source_provider.py`):

| Constant | Value | Effect |
| --- | --- | --- |
| `_CHUNKER_VERSION` | `legal-1200c-200w-v3-hard-page` | Changing it rebuilds all chunks on next open |
| `_MAX_CHUNK_CHARS` | 1200 | Chunk character ceiling |
| `_MAX_CHUNK_TOKENS` | 200 | Fits the 256-token MiniLM window |
| Overlap | last 30 words | Preserves context across sentence splits |
| `_TOOL_CHUNK_CHARS` | 600 | Chunk text truncation at the tool boundary |
| `_TOOL_SEARCH_TOP_K` | 6 | Default `hybrid_search` results |
| `_TOOL_SOURCE_TOP_K` | 3 | Default statute/case chunk results |
| `_TOOL_MAX_TOP_K` | 20 | Hard cap on any tool `top_k` |

Chunk identity is deterministic: `CHK-` + first 12 hex of
`sha1("{source_id}|{section}|{i}|{page}|{sub_index}")`. Re-ingesting identical
text therefore yields identical chunk IDs, and `INSERT OR REPLACE` makes the
run idempotent.

If the chunker version changes, `SourceProvider.__init__` calls
`_upgrade_chunks()`: it deletes the source's old chunks and vectors, re-chunks,
and re-upserts into Chroma in batches of 256.

## 4. Registry schema

| Table | Key columns | Purpose |
| --- | --- | --- |
| `sources` | `source_id` PK, kind, title, citation, court, year, url, jurisdiction, domain, version, effective_date, text_hash, text, created_at, provenance_json | One row per statute, case, rules document, or template; holds **full text** for audit and span checks |
| `chunks` | `chunk_id` PK, source_id FK, section, text, page, metadata_json | Derived, section-aware chunks; indexed by `idx_chunks_source` |
| `chunk_vectors` | `chunk_id` PK, model, vector_json | Optional vectors from a custom `embedder` |

Chroma runs beside SQLite:

- directory: `<db>.chroma/`
- collection: `aigal_legal_chunks`
- distance: cosine
- metadata: `source_id`, `section`
- default embedding function: `all-MiniLM-L6-v2` via Chroma's ONNX function

Current checked-in demo snapshot (`ingestion_report.json`):

| Metric | Value |
| --- | --- |
| Sources | 21 |
| Chunks | 9,655 |
| SQLite embeddings | 0 |
| Chroma vectors | 9,655 |

## 5. From chunks to agents

```mermaid
flowchart LR
    subgraph CONSUMERS["Agent layer"]
        RC["ResearchCrew"]
        DC["DraftingCrew"]
        STC["StrategyCrew"]
        SCA["SimilarCaseAgent"]
        VA["VerificationAgent"]
        CP["CitationProvider"]
        CA["ComplianceAgent"]
    end

    subgraph TOOLS["SourceProvider tool surface"]
        HS["hybrid_search(query, top_k=6)"]
        GSC["get_statute / get_case<br/>(ref, query, top_k=3)"]
        GC["get_chunk(chunk_id)"]
        RCIT["resolve_citation(citation)"]
        GSP["get_span(source_id + span)"]
        FSC["find_similar_cases(query)"]
    end

    subgraph RETRIEVAL["SourceProvider internals"]
        TOK["tokenize + metadata filters<br/>kind, jurisdiction, domain, court, year"]
        BM["BM25 score"]
        DENSE["dense score × 2.0<br/>Chroma or chunk_vectors"]
        PHRASE["exact phrase +0.75<br/>jurisdiction match +0.30"]
        RANK["rank desc → top_k"]
        PAYLOAD["bounded payload<br/>text truncated to 600 chars"]
    end

    subgraph STORE["SQLite + Chroma"]
        SRC[("sources")]
        CH[("chunks")]
        VEC[("vectors")]
    end

    RC --> HS
    RC --> GSC
    RC --> GC
    DC --> HS
    DC --> GSC
    STC --> HS
    STC --> GSC
    STC --> FSC
    SCA --> FSC
    VA --> GSP
    VA --> SRC
    CP --> SRC
    CA --> SRC

    HS --> TOK
    GSC --> TOK
    FSC --> TOK
    TOK --> BM
    TOK --> DENSE
    BM --> PHRASE
    DENSE --> PHRASE
    PHRASE --> RANK --> PAYLOAD
    HS --> CH
    GSC --> CH
    DENSE --> VEC
    VA --> CH
    CP --> CH
```

### Retrieval scoring

`hybrid_search()` runs BM25 over the lazy in-memory index and, when available,
adds dense similarity:

```text
score = BM25(query, chunk)
      + 2.0 × max(0, dense_similarity)
      + 0.75 if the query phrase appears verbatim
      + 0.30 if the chunk's source jurisdiction matches
```

Dense similarity is `1 - cosine_distance` from Chroma, or cosine similarity
from `chunk_vectors` when a custom embedder is supplied. Metadata filters only
exclude rows whose metadata is set and differs, so untagged sources remain
searchable. Chunks scoring `<= 0` are dropped; no hits means callers must report
"insufficient sources", never guess.

### Tool access by agent

| Agent | Tools / direct provider calls |
| --- | --- |
| ResearchCrew | `decompose_query`, `get_statute`, `get_case`, `get_chunk`, `hybrid_search`, `summarize_case` |
| DraftingCrew | `extract_facts`, `ocr_parse_doc`, `hybrid_search`, `get_statute`, `get_case`, `get_chunk`, `template_store` |
| StrategyCrew | `hybrid_search`, `get_statute`, `get_case`, `get_chunk`, `find_similar_cases` |
| SimilarCaseAgent | `provider.find_similar_cases()` directly |
| VerificationAgent | `provider.get_source()`, `provider.get_span()`, `provider.resolve_citation()` |
| CitationProvider | `provider.get_source()` — formats registry fields only |
| ComplianceAgent | `provider.rules_lookup()` — bar-council rules only |

`tool_contracts.named_tools()` enforces each crew's allowlist and fails fast if
a required tool is missing.

## 6. End-to-end: corpus → chunks → verified output

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant CLI as ingest_kb
    participant FS as knowledge_base files
    participant SP as SourceProvider
    participant DB as SQLite
    participant CH as Chroma
    participant Crew as CrewAI worker
    participant Graph as LangGraph
    participant Ver as VerificationAgent
    participant Cite as CitationProvider
    participant Comp as ComplianceAgent
    actor Lawyer

    Operator->>CLI: --root knowledge_base --db ... --vectors
    CLI->>FS: read PDFs / registered text
    CLI->>SP: ingest_file + manifest provenance
    SP->>DB: INSERT sources + chunks
    SP->>CH: upsert chunk vectors
    CLI->>FS: write ingestion_report.json

    Note over Crew,SP: Later, at question time
    Crew->>SP: hybrid_search(query) / get_statute / get_case
    SP->>DB: BM25 over chunks + metadata filters
    SP->>CH: dense query
    CH-->>SP: nearest chunk IDs
    SP-->>Crew: bounded chunk payloads<br/>source_id, chunk_id, section, page, score, text
    Crew-->>Graph: output + claims[]<br/>each claim carries source_id + span

    Graph->>Ver: verify claims
    Ver->>SP: get_source(source_id), get_span(source_id, span)
    SP->>DB: exact registry text
    DB-->>SP: source + exact span
    SP-->>Ver: resolved or none
    alt claim does not resolve
        Ver-->>Graph: failed_claims → retry worker
    else claim verified
        Ver-->>Graph: verified claims
        Graph->>Cite: attach citations
        Cite->>SP: get_source for registry fields
        Cite-->>Graph: cited_outcome
        Graph->>Comp: rules_lookup + conduct check
        Comp-->>Graph: compliance {pass, flags}
        Graph->>Lawyer: interrupt() at Approval Gate
    end
```

The chain that makes the system auditable:

1. **Original file** → SHA-256 in `provenance_json`.
2. **Extracted text** → hashed into a deterministic `source_id`.
3. **Chunk** → deterministic `chunk_id` with section and page anchors.
4. **Claim** → `source_id` + exact `span`, never a freeform citation.
5. **Verification** → re-fetches the span from the registry and fails closed.
6. **Citation** → formats only registry fields; never invents a citation.
7. **Approval** → human decision recorded in the audit trail.
