# Agent orchestration

Mermaid diagrams for the agents in this repository and how they are wired
together. Source of truth: `legal_ai_agents/lawyer_side/graph/builder.py`,
`legal_ai_agents/lawyer_side/crew/`, and `legal_ai_agents/user_side/`.

See also: [Knowledge base, ingestion, and chunk flow](kb-ingestion-architecture.md).

## 1. System map

```mermaid
flowchart TB
    subgraph UI["Demo / Agent Lab (demo/app.py)"]
        LAB["Streamlit pages<br/>one page per agent + full pipeline"]
    end

    subgraph LAWYER["Lawyer side — legal_ai_agents/lawyer_side"]
        subgraph CREWS["CrewAI role-teams (stateless, memory=False)"]
            RC["ResearchCrew"]
            DC["DraftingCrew"]
            SC["StrategyCrew"]
        end
        subgraph NODES["LangGraph nodes"]
            SCA["SimilarCaseAgent"]
            VA["VerificationAgent"]
            CP["CitationProvider"]
            CA["ComplianceAgent"]
            AG["ApprovalGate"]
        end
        BUILD["build_lawyer_graph()"]
    end

    subgraph SHARED["Shared — legal_ai_agents/shared"]
        SP["SourceProvider<br/>SQLite registry + BM25 + Chroma"]
        LLM["llm_support / lawyer_llm"]
    end

    subgraph USER["User side — legal_ai_agents/user_side (planned)"]
        IR["Intent Router"]
        GA["Guidance Agent"]
        CLA["Clarification Agent"]
        MM["Matchmaking"]
    end

    LAB --> BUILD
    LAB --> CREWS
    LAB --> NODES
    BUILD --> CREWS
    BUILD --> NODES
    CREWS --> SP
    NODES --> SP
    CREWS --> LLM
    NODES --> LLM
    USER -.-> SHARED
```

## 2. LangGraph orchestration

`build_lawyer_graph()` compiles one graph. The entry edge routes on `intent`;
every worker hands off to the same verification gate, and a failed gate loops
back to the *same* worker with `failed_claims` in its input.

```mermaid
flowchart TD
    START(["START"])
    ENTRY{"entry(state)<br/>route on intent"}

    subgraph WORKERS["Worker layer"]
        R["ResearchCrew<br/>run_worker(..., 'research')"]
        D["DraftingCrew<br/>run_worker(..., 'drafting')"]
        S["StrategyCrew<br/>run_worker(..., 'strategy')"]
        SC["SimilarCaseAgent<br/>single-agent node"]
    end

    V["VerificationAgent<br/>1. source_id resolves<br/>2. span exists<br/>3. optional LLM entailment"]
    C["CitationProvider<br/>deterministic, no LLM"]
    K["ComplianceAgent<br/>bar-council rules from KB"]
    A["ApprovalGate<br/>interrupt() — human-in-the-loop"]
    END(["END"])

    START --> ENTRY
    ENTRY -->|"intent = research"| R
    ENTRY -->|"intent = drafting"| D
    ENTRY -->|"intent = strategy"| S
    ENTRY -->|"intent = similar_cases"| SC

    R --> V
    D --> V
    S --> V
    SC --> V

    V -.->|"fail: failed_claims and<br/>loop_count &lt;= max_loops (default 2)<br/>retry the same worker"| R
    V -.->|"retry"| D
    V -.->|"retry"| S
    V -.->|"retry"| SC

    V -->|"pass, no claims failed,<br/>or loop budget exhausted"| C
    C --> K
    K --> A
    A --> END
    K -.->|"approval_required = False"| END
```

Key behaviours:

- The entry edge raises if `intent` does not match a registered worker
  (`research`, `drafting`, `strategy`, `similar_cases`).
- `run_worker()` adapts each CrewAI team to a LangGraph node: it builds typed
  input from `LawyerState`, appends failed claims to the prompt on a retry, and
  returns `worker`, `worker_output`, and `claims[]`.
- Verification drops unsupported claims. If every claim is dropped, the state
  records `error = "insufficient_sources"` and `flags = ["insufficient_sources"]`
  instead of shipping prose.
- `ApprovalGate` calls `interrupt()` on every Drafting/Strategy output (and
  research memos when configured). With `approval_required=True` the builder
  defaults to an in-memory `MemorySaver` so the pause works out of the box.
- Nothing is auto-filed or auto-sent; the graph always ends at `END` after a
  human decision.

## 3. Crew internals

Each crew is a fixed, sequential CrewAI pipeline (no delegation, no memory,
no cache). The last role emits the validated Pydantic handoff.

```mermaid
flowchart LR
    subgraph RESEARCH["ResearchCrew → ResearchOutput"]
        direction LR
        r1["Legal Query<br/>Decomposer"] --> r2["Indian Statute<br/>Retriever"]
        r2 --> r3["Indian Case Law<br/>Retriever"]
        r3 --> r4["Legal Memo<br/>Synthesizer"]
        r4 --> rout["memo + claims[]"]
    end

    subgraph DRAFTING["DraftingCrew → DraftingOutput"]
        direction LR
        d1["Legal Fact Intake<br/>Specialist"] --> d2["Cause of Action<br/>Mapper"]
        d2 --> d3["Legal Drafter"]
        d3 --> d4["Registry-backed<br/>Citation Inserter"]
        d4 --> dout["draft + claims[]<br/>+ limitation_dates"]
    end

    subgraph STRATEGY["StrategyCrew → StrategyOutput"]
        direction LR
        s1["Case Theorist"] --> s2["Procedural Risk<br/>Analyst"]
        s2 --> s3["Opposing Counsel<br/>Simulator"]
        s3 --> s4["Litigation Strategy<br/>Recommender"]
        s4 --> sout["strategy_report + claims[]"]
    end
```

Tool surface each crew may use (enforced by `tool_contracts.named_tools`, which
fails fast if a tool is missing):

| Crew | Source Provider tools |
| --- | --- |
| Research | `decompose_query`, `get_statute`, `get_case`, `get_chunk`, `hybrid_search`, `summarize_case` |
| Drafting | `extract_facts`, `ocr_parse_doc`, `hybrid_search`, `get_statute`, `get_case`, `get_chunk`, `template_store` |
| Strategy | `hybrid_search`, `get_statute`, `get_case`, `get_chunk`, `find_similar_cases` |

## 4. Human-in-the-loop run

```mermaid
sequenceDiagram
    autonumber
    actor Lawyer
    participant App as Caller / Streamlit
    participant G as LangGraph
    participant W as Worker (crew or SimilarCaseAgent)
    participant V as VerificationAgent
    participant C as CitationProvider
    participant K as ComplianceAgent
    participant A as ApprovalGate
    participant KB as SourceProvider

    App->>G: invoke(state, config{thread_id})
    G->>W: route on intent
    W->>KB: retrieval / spans
    KB-->>W: sources + exact spans
    W-->>G: worker_output + claims[]
    G->>V: verify claims
    V->>KB: get_source / get_span
    KB-->>V: resolve or fail
    alt failed claims and loops remain
        V-->>G: failed_claims
        G->>W: re-run same worker with failed_claims
    else pass or loops exhausted
        V-->>G: verified claims
        G->>C: attach registry citations
        C->>KB: format + link check
        C-->>G: cited_outcome
        G->>K: conduct check
        K-->>G: compliance {pass, flags}
        G->>A: interrupt(payload)
        A-->>Lawyer: pause for review
        Lawyer->>G: Command(resume={status, by})
        G-->>App: approval + audit record
    end
    Note over G,App: Nothing is filed or sent. END is reached after the human decision.
```

## 5. Agent inventory

| Side | Agent | Kind | Status |
| --- | --- | --- | --- |
| Lawyer | ResearchCrew | CrewAI, 4 roles, sequential | Built |
| Lawyer | DraftingCrew | CrewAI, 4 roles, sequential | Built |
| Lawyer | StrategyCrew | CrewAI, 4 roles, sequential | Built |
| Lawyer | SimilarCaseAgent | LangGraph single agent | Built |
| Lawyer | VerificationAgent | LangGraph gate (deterministic first, LLM last) | Built |
| Lawyer | CitationProvider | LangGraph, deterministic | Built |
| Lawyer | ComplianceAgent | LangGraph, rules from KB | Built |
| Lawyer | ApprovalGate | LangGraph `interrupt()` | Built |
| Shared | SourceProvider | Registry + BM25 + Chroma | Built |
| User | Intent Router | Planned | Not built |
| User | Guidance Agent | Planned | Not built |
| User | Clarification Agent | Planned | Not built |
| User | Matchmaking | Planned, no-LLM directory match | Not built |
