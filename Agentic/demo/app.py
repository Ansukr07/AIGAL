"""AIGAL Agent Lab: a visual demo of every agent built so far.

Pick an agent from the sidebar dropdown and run it against the shared legal KB
and, when selected, a separate private matter workspace.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from uuid import uuid4

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from langgraph.types import Command

from legal_ai_agents.lawyer_side.models import (
    DraftingInput,
    ResearchInput,
    StrategyInput,
)
from legal_ai_agents.shared.matter_store import MatterStore

load_dotenv()
KB_PATH = Path(os.environ.get("AIGAL_KB_PATH", "aigal_demo_kb.sqlite3"))
_VECTOR_PATH_SETTING = os.environ.get("AIGAL_VECTOR_DB_PATH")
VECTOR_PATH = _VECTOR_PATH_SETTING or str(KB_PATH) + ".chroma"
MATTER_DB_PATH = Path(
    os.environ.get("AIGAL_MATTER_DB_PATH", "aigal_matters.sqlite3")
)
_MATTER_VECTOR_PATH_SETTING = os.environ.get("AIGAL_MATTER_VECTOR_DB_PATH")
MATTER_VECTOR_PATH = _MATTER_VECTOR_PATH_SETTING or str(MATTER_DB_PATH) + ".chroma"
if MATTER_DB_PATH.resolve() == KB_PATH.resolve():
    raise RuntimeError("Matter files must use a database separate from the shared legal KB.")
if Path(MATTER_VECTOR_PATH).resolve() == Path(VECTOR_PATH).resolve():
    raise RuntimeError("Matter files must use a vector database separate from the shared legal KB.")

st.set_page_config(page_title="AIGAL Agent Lab", page_icon="⚖️", layout="wide")

LAWYER, USER, SHARED = "⚖️ Lawyer side", "👤 User side", "🧰 Shared"

AGENTS = [
    (LAWYER, "Research Crew (CrewAI)"),
    (LAWYER, "Drafting Crew (CrewAI)"),
    (LAWYER, "Strategy Crew (CrewAI)"),
    (LAWYER, "Similar Case Agent"),
    (LAWYER, "Verification Agent"),
    (LAWYER, "Citation Provider"),
    (LAWYER, "Compliance Agent"),
    (LAWYER, "Approval Gate"),
    (LAWYER, "Full Pipeline (LangGraph)"),
    (SHARED, "Source Provider (KB)"),
    (SHARED, "Matter Workspace"),
    (USER, "Intent Router"),
    (USER, "Guidance Agent"),
    (USER, "Clarification Agent"),
    (USER, "Matchmaking"),
]


# ----------------------------------------------------------------- resources


@st.cache_resource
def get_kb():
    from legal_ai_agents.shared.source_provider import (
        SourceProvider,
        set_default_provider,
    )

    kb = SourceProvider(KB_PATH, vector_store_path=VECTOR_PATH)
    set_default_provider(kb)
    return kb


@st.cache_resource
def get_matter_store() -> MatterStore:
    return MatterStore(
        MATTER_DB_PATH,
        vector_store_path=MATTER_VECTOR_PATH,
    )


def _active_matter() -> tuple[str | None, str | None]:
    matter_id = st.session_state.get("active_matter_id")
    if not matter_id:
        return None, None
    for matter in get_matter_store().list_matters():
        if matter["matter_id"] == matter_id:
            return matter_id, matter["title"]
    return None, None


def _matter_context(query: str) -> tuple[str | None, list]:
    matter_id, _ = _active_matter()
    if not matter_id:
        return None, []
    prepared = get_matter_store().prepare_context(
        matter_id,
        query,
        candidate_k=24,
        top_k=6,
    )
    return prepared.augmented_context, prepared.selected


def _show_matter_hits(hits: list) -> None:
    if not hits:
        return
    with st.expander(
        f"Matter evidence retrieved and reranked ({len(hits)} selected chunks)",
        expanded=False,
    ):
        for hit in hits:
            page = f" · page {hit.page}" if hit.page is not None else ""
            st.caption(
                f"{hit.filename}{page} · semantic {hit.score:.3f} · "
                f"rerank {hit.rerank_score:.3f} · "
                f"document {hit.document_id}"
            )
            st.write(hit.text)


def _matter_status() -> None:
    _, title = _active_matter()
    if title:
        st.caption(
            f"Active matter: **{title}**. RAG flow: retrieve up to 24 candidates → "
            "rerank by semantic similarity and query-term coverage → augment "
            "with evidence provenance → generate with the selected Crew."
        )
    else:
        st.caption("No active matter selected. This run will use the shared legal KB only.")


@st.cache_resource
def get_llm():
    if not os.environ.get("GROQ_API_KEY"):
        return None
    try:
        from legal_ai_agents.lawyer_side.settings import lawyer_llm

        return lawyer_llm()
    except Exception:  # noqa: BLE001 - surfaced in the sidebar status
        return None


def _crew(kind: str):
    llm = get_llm()
    if llm is None:
        return None
    from legal_ai_agents.lawyer_side.crew import (
        DraftingCrew,
        ResearchCrew,
        StrategyCrew,
    )
    from legal_ai_agents.lawyer_side.tool_contracts import (
        DRAFTING_TOOLS,
        RESEARCH_TOOLS,
        STRATEGY_TOOLS,
        named_tools,
    )
    from legal_ai_agents.shared.source_provider import tools as sp_tools

    crew_cls = {"research": ResearchCrew, "drafting": DraftingCrew, "strategy": StrategyCrew}[kind]
    allowed = {"research": RESEARCH_TOOLS, "drafting": DRAFTING_TOOLS, "strategy": STRATEGY_TOOLS}[kind]
    return crew_cls(llm=llm, tools=named_tools(sp_tools(get_kb(), llm), allowed))


def _run_crew(kind: str, inputs, spinner: str):
    """Run a crew with a readable failure instead of a Streamlit traceback."""
    crew = _crew(kind)
    if crew is None:
        st.error("Set GROQ_API_KEY in .env and reload to run the CrewAI crews.")
        return None
    try:
        with st.spinner(spinner):
            return crew.run(inputs)
    except Exception as error:  # noqa: BLE001 - surfaced in the demo UI
        st.error(f"Crew run failed: {type(error).__name__}: {error}")
        st.info(
            "Groq's free tier allows 30 requests and 8,000 tokens per minute. "
            "Wait a minute and retry; the demo retries rate limits automatically "
            "but a long crew can exhaust the daily token budget."
        )
        return None


def _show_claims(claims: list[dict]) -> None:
    if not claims:
        st.info("No claims were produced (or all were dropped: insufficient sources).")
        return
    st.markdown("**Provenance — every claim carries a registry source + exact span**")
    rows = [
        {
            "id": c.get("id"),
            "claim": (c.get("text") or "")[:140],
            "source_id": c.get("source_id"),
            "span": (c.get("span") or "")[:120],
            "status": c.get("status", "pending"),
        }
        for c in claims
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def _pool_claims(claims: list[dict], body: str) -> None:
    st.session_state["claims_pool"] = claims
    st.session_state["last_body"] = body


def _claims_source() -> tuple[list[dict], str]:
    """Claims for verification/citation demos: last agent output or manual."""
    kb = get_kb()
    sources = kb.list_sources()
    mode = "Last agent output" if st.session_state.get("claims_pool") else "Manual claim"
    mode = st.radio("Claims source", ["Last agent output", "Manual claim"], index=0 if mode == "Last agent output" else 1, horizontal=True)
    if mode == "Last agent output" and st.session_state.get("claims_pool"):
        return st.session_state["claims_pool"], ""
    titles = [f"{s['source_id']} — {s['title']}" for s in sources] or ["(ingest a source first)"]
    pick = st.selectbox("Registry source", titles)
    claim_text = st.text_area("Claim text", "The employer must pay all wages.")
    span = st.text_area(
        "Exact supporting span (or a pinpoint like 's. 5')",
        "",
        help="Leave empty to auto-fill from the first part of the source text.",
    )
    if not titles[0].startswith("("):
        source_id = pick.split(" — ")[0]
        source = kb.get_source(source_id)
        auto_span = source.text[:240] if source and not span else span
        return (
            [
                {
                    "id": "M-01",
                    "text": claim_text,
                    "source_id": source_id,
                    "span": auto_span,
                    "status": "pending",
                }
            ],
            source_id,
        )
    return [], ""


# ------------------------------------------------------------------- pages


def page_research() -> None:
    st.header("⚖️ Research Crew — CrewAI role-team")
    st.caption(
        "Query Decomposer → Statute Retriever → Case Retriever → Memo Synthesizer. "
        "Every claim is grounded in the registry KB."
    )
    query = st.text_area("Research query", "Is delayed payment of wages actionable, and under which provision?")
    c1, c2 = st.columns(2)
    jurisdiction = c1.text_input("Jurisdiction", "SC")
    domain = c2.text_input("Practice domain", "labour")
    _matter_status()
    if st.button("▶ Run Research Crew", type="primary", disabled=get_llm() is None):
        try:
            matter_context, matter_hits = _matter_context(query)
        except Exception as error:  # noqa: BLE001 - don't run without selected matter context
            st.error(f"Matter retrieval failed; agent run stopped: {type(error).__name__}: {error}")
            return
        output = _run_crew(
            "research",
            ResearchInput(
                query=query,
                jurisdiction=jurisdiction,
                domain=domain,
                matter_context=matter_context or "",
            ),
            "Crew running: decompose → retrieve → synthesize…",
        )
        if output is None:
            return
        _show_matter_hits(matter_hits)
        st.success("Memo ready")
        st.markdown(output.memo)
        _show_claims([c.model_dump() for c in output.claims])
        _pool_claims([c.model_dump() for c in output.claims], output.memo)


def page_drafting() -> None:
    st.header("⚖️ Drafting Crew — CrewAI role-team")
    st.caption("Fact Intake → Cause-of-Action Mapper → Drafter → Citation Inserter.")
    facts = st.text_area("Fact narrative", "")
    c1, c2, c3 = st.columns([2, 1, 1])
    doc_type = c1.selectbox("Document type", ["legal notice", "petition", "contract", "reply", "application"])
    jurisdiction = c2.text_input("Jurisdiction", "SC")
    use_ref = c3.checkbox("Reference date")
    ref_date = st.date_input("Reference date (limitation basis)", value=None, disabled=not use_ref)
    _matter_status()
    if st.button("▶ Run Drafting Crew", type="primary", disabled=get_llm() is None or not facts.strip()):
        try:
            matter_context, matter_hits = _matter_context(facts)
        except Exception as error:  # noqa: BLE001 - don't run without selected matter context
            st.error(f"Matter retrieval failed; agent run stopped: {type(error).__name__}: {error}")
            return
        output = _run_crew(
            "drafting",
            DraftingInput(
                facts=facts,
                doc_type=doc_type,
                jurisdiction=jurisdiction,
                reference_date=ref_date if use_ref else None,
                matter_context=matter_context or "",
            ),
            "Crew running: facts → mapping → drafting → citations…",
        )
        if output is None:
            return
        _show_matter_hits(matter_hits)
        st.success("Draft ready (ends at Lawyer Approval; never auto-filed)")
        st.markdown(output.draft)
        if output.limitation_dates:
            st.info("Limitation dates: " + "; ".join(output.limitation_dates))
        _show_claims([c.model_dump() for c in output.claims])
        _pool_claims([c.model_dump() for c in output.claims], output.draft)


def page_strategy() -> None:
    st.header("⚖️ Strategy Crew — CrewAI role-team")
    st.caption("Case Theorist → Risk Analyst → Opposing-Counsel Simulator → Recommender.")
    facts = st.text_area("Facts", "")
    memo = st.text_area("Optional research memo to build on", st.session_state.get("last_body", ""), height=140)
    jurisdiction = st.text_input("Jurisdiction", "SC")
    _matter_status()
    if st.button("▶ Run Strategy Crew", type="primary", disabled=get_llm() is None or not facts.strip()):
        try:
            matter_context, matter_hits = _matter_context(facts)
        except Exception as error:  # noqa: BLE001 - don't run without selected matter context
            st.error(f"Matter retrieval failed; agent run stopped: {type(error).__name__}: {error}")
            return
        output = _run_crew(
            "strategy",
            StrategyInput(
                facts=facts,
                jurisdiction=jurisdiction,
                memo=memo or None,
                matter_context=matter_context or "",
            ),
            "Crew running: theory → risk → simulation → recommendation…",
        )
        if output is None:
            return
        _show_matter_hits(matter_hits)
        st.success("Strategy report ready (primary + fallback mandatory)")
        st.markdown(output.strategy_report)
        _show_claims([c.model_dump() for c in output.claims])
        _pool_claims([c.model_dump() for c in output.claims], output.strategy_report)


def page_similar_cases() -> None:
    st.header("⚖️ Similar Case Agent — LangGraph node")
    st.caption("Fact pattern → hybrid search → rerank → compare. KB only, rank + reason.")
    facts = st.text_area("Fact pattern", "")
    c1, c2 = st.columns(2)
    jurisdiction = c1.text_input("Jurisdiction filter (optional)", "")
    domain = c2.text_input("Domain filter (optional)", "")
    _matter_status()
    if st.button("▶ Find similar cases", type="primary", disabled=not facts.strip()):
        from legal_ai_agents.lawyer_side.graph.nodes.similar_cases import SimilarCaseAgent

        try:
            matter_context, matter_hits = _matter_context(facts)
        except Exception as error:  # noqa: BLE001 - don't run without selected matter context
            st.error(f"Matter retrieval failed; agent run stopped: {type(error).__name__}: {error}")
            return
        agent = SimilarCaseAgent(get_kb(), get_llm())
        with st.spinner("Extracting pattern, searching and comparing…"):
            result = agent({
                "facts": facts,
                "matter_context": matter_context or "",
                "jurisdiction": jurisdiction or None,
                "domain": domain or None,
            })
        _show_matter_hits(matter_hits)
        matches = result.get("worker_output", {}).get("matches", [])
        if not matches:
            st.warning("No similar cases in the KB (or empty result: 'insufficient sources').")
        else:
            rows = [
                {
                    "source_id": m["source_id"],
                    "similarity": m["similarity"],
                    "supports_or_hurts": m.get("supports_or_hurts", ""),
                    "matched_facts": "; ".join(m.get("matched_facts", []))[:100],
                    "differing_facts": "; ".join(m.get("differing_facts", []))[:100],
                    "relevance_note": m.get("relevance_note", "")[:140],
                }
                for m in matches
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        _show_claims(result.get("claims", []))
        _pool_claims(result.get("claims", []), json.dumps(matches, indent=2)[:4000])


def page_verification() -> None:
    st.header("⚖️ Verification Agent — the gate")
    st.caption("Deterministic first (resolve → span), LLM support-check last. No verified source_id → claim dropped.")
    claims, _ = _claims_source()
    if st.button("▶ Verify claims", type="primary", disabled=not claims):
        from legal_ai_agents.lawyer_side.graph.nodes.verification import VerificationAgent

        agent = VerificationAgent(get_kb(), get_llm())
        patch = agent({"claims": claims, "loop_count": 0})
        col1, col2 = st.columns(2)
        col1.metric("Verified", len(patch["claims"]))
        col2.metric("Dropped", len(patch["failed_claims"]))
        col1.metric("Confidence", patch.get("confidence", 0.0))
        for failed in patch["failed_claims"]:
            st.error(f"❌ {failed['id']}: {failed.get('reason')}")
        for flag in patch.get("flags", []):
            st.warning(f"Flag: {flag}")
        if patch["claims"]:
            st.success("✅ Verified claims")
            st.dataframe(pd.DataFrame(patch["claims"])[["id", "text", "source_id", "span", "status"]], use_container_width=True, hide_index=True)
        st.session_state["verified_claims"] = patch["claims"]
        if not patch["claims"]:
            st.info("Empty verified set ⇒ downstream must say 'insufficient sources'.")


def page_citations() -> None:
    st.header("⚖️ Citation Provider — deterministic, no LLM")
    st.caption("Formats only registry-backed citations; dead/missing links flagged, never fabricated.")
    claims, _ = _claims_source()
    use_verified = st.session_state.get("verified_claims")
    if use_verified:
        st.info(f"{len(use_verified)} verified claim(s) available from the Verification step.")
        claims = use_verified
    if st.button("▶ Build citations", type="primary", disabled=not claims):
        from legal_ai_agents.lawyer_side.graph.nodes.citations import CitationProvider

        provider = CitationProvider(get_kb(), check_links=True)
        with st.spinner("Formatting and link-checking…"):
            patch = provider({"claims": claims, "worker_output": {"memo": st.session_state.get("last_body", "")}})
        outcome = patch["cited_outcome"]
        st.markdown("**Annotated text**")
        st.markdown(outcome.get("text") or "_(empty)_" )
        st.markdown("**Citations**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "marker": c["marker"],
                        "formatted": c.get("formatted"),
                        "court": c.get("court"),
                        "year": c.get("year"),
                        "pinpoint": c.get("pinpoint"),
                        "link": c.get("link"),
                        "link_status": c.get("link_status"),
                    }
                    for c in outcome.get("citations", [])
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
        if outcome.get("unverified_claims"):
            st.warning("Unverified: " + ", ".join(outcome["unverified_claims"]))
        st.session_state["cited_outcome"] = outcome


def page_compliance() -> None:
    st.header("⚖️ Compliance/Ethics Agent — bar-council check")
    st.caption("Rule-by-rule conduct check of the work product before the lawyer sees it.")
    subject = st.text_area("Work product to audit", st.session_state.get("last_body", ""), height=200)
    rules = get_kb().rules_lookup()
    st.caption(f"{len(rules)} rule source(s) ingested (kind='rules'). Add them in the Source Provider tab.")
    if st.button("▶ Run compliance check", type="primary", disabled=not subject.strip()):
        from legal_ai_agents.lawyer_side.graph.nodes.compliance import ComplianceAgent

        agent = ComplianceAgent(get_kb(), get_llm())
        with st.spinner("Checking rule by rule…"):
            patch = agent({"cited_outcome": {"text": subject}, "worker_output": {}})
        result = patch["compliance"]
        if result["pass"] and not any(f["rule"] != "no_rules_registered" for f in result["flags"]):
            st.success("Pass")
        else:
            st.error("Violations flagged")
        st.dataframe(pd.DataFrame(result["flags"]), use_container_width=True, hide_index=True)


def page_approval() -> None:
    st.header("⚖️ Approval Gate — human-in-the-loop")
    st.caption("In the pipeline this is a real LangGraph interrupt(); here it is simulated for the UI.")
    payload = st.session_state.get("cited_outcome") or {
        "text": "Sample output awaiting approval…",
        "citations": [],
        "unverified_claims": [],
    }
    st.json(payload if isinstance(payload, dict) else {"text": str(payload)[:2000]})
    c1, c2, c3 = st.columns(3)
    decision = None
    if c1.button("✅ Approve"):
        decision = "approved"
    if c2.button("✍️ Edited"):
        decision = "edited"
    if c3.button("❌ Reject"):
        decision = "rejected"
    if decision:
        record = {
            "at": date.today().isoformat(),
            "status": decision,
            "by": "demo-lawyer",
            "ai_generated": True,
        }
        st.session_state.setdefault("audit", []).append(record)
        st.success(f"Recorded: {decision}. Audit log below.")
    if st.session_state.get("audit"):
        st.markdown("**Audit log (AI-generated vs lawyer-reviewed)**")
        st.dataframe(pd.DataFrame(st.session_state["audit"]), use_container_width=True, hide_index=True)


def page_pipeline() -> None:
    st.header("⚖️ Full Pipeline — LangGraph")
    st.code("worker → verify ─fail→ worker (≤2) → cite → comply → approve(interrupt) → END", language="text")
    llm = get_llm()
    kb = get_kb()
    graph = _pipeline_graph(kb, llm)
    available = list(graph.get_graph().nodes) if graph else []
    intents = [i for i in ["similar_cases", "research", "drafting", "strategy"] if i in available]
    if not intents:
        st.error("No workers available (ingest sources and/or set GROQ_API_KEY).")
        return
    intent = st.selectbox("Worker", intents)
    query = st.text_input("Query (research)", value=st.session_state.get("last_body", "")[:200])
    facts = st.text_area("Facts (drafting/strategy/similar_cases)", "")
    c1, c2 = st.columns(2)
    jurisdiction = c1.text_input("Jurisdiction", "SC")
    domain = c2.text_input("Domain", "labour")
    _matter_status()
    inputs = {"intent": intent, "jurisdiction": jurisdiction, "domain": domain,
              "query": query, "facts": facts}
    config = {"configurable": {"thread_id": st.session_state.setdefault("thread_id", uuid4().hex)}}
    if st.button("▶ Run pipeline", type="primary"):
        try:
            matter_query = query if intent == "research" else facts
            matter_context, matter_hits = _matter_context(matter_query)
        except Exception as error:  # noqa: BLE001 - don't run without selected matter context
            st.error(f"Matter retrieval failed; pipeline stopped: {type(error).__name__}: {error}")
            return
        inputs["matter_context"] = matter_context or ""
        with st.spinner("Pipeline running…"):
            state = graph.invoke(inputs, config)
        st.session_state["pipeline_state"] = state
        _show_matter_hits(matter_hits)
    state = st.session_state.get("pipeline_state")
    if not state:
        return
    if "__interrupt__" in state:
        payload = state["__interrupt__"][0].value
        st.warning("⏸ Paused at the Approval Gate (LangGraph interrupt)")
        cited = payload.get("cited_outcome", {})
        st.markdown(cited.get("text") or "_(no text)_")
        if cited.get("citations"):
            st.dataframe(pd.DataFrame(cited["citations"]), use_container_width=True, hide_index=True)
        if payload.get("compliance", {}).get("flags"):
            st.caption("Compliance flags: " + json.dumps(payload["compliance"]["flags"])[:400])
        c1, c2 = st.columns(2)
        if c1.button("✅ Lawyer approves", type="primary"):
            state = graph.invoke(Command(resume={"status": "approved", "by": "demo-lawyer"}), config)
            st.session_state["pipeline_state"] = state
            st.rerun()
        if c2.button("❌ Lawyer rejects"):
            state = graph.invoke(Command(resume={"status": "rejected", "by": "demo-lawyer"}), config)
            st.session_state["pipeline_state"] = state
            st.rerun()
    else:
        st.success("Pipeline complete")
        if state.get("approval"):
            st.metric("Approval", state["approval"]["status"])
        if state.get("compliance", {}).get("flags"):
            st.caption("Compliance: " + json.dumps(state["compliance"]["flags"])[:400])
        st.markdown((state.get("cited_outcome") or {}).get("text") or "_(no output)_")
        _show_claims(state.get("claims", []))


@st.cache_resource
def _pipeline_graph(_kb, _llm):
    from legal_ai_agents.lawyer_side.graph import build_lawyer_graph
    from legal_ai_agents.lawyer_side.graph import run_worker

    workers = {"similar_cases": _similar_agent()}
    for kind in ("research", "drafting", "strategy"):
        crew = _crew(kind)
        if crew is not None:
            workers[kind] = run_worker(crew, kind)
    return build_lawyer_graph(provider=_kb, llm=_llm, workers=workers, approval_required=True)


def _similar_agent():
    from legal_ai_agents.lawyer_side.graph.nodes.similar_cases import SimilarCaseAgent

    return SimilarCaseAgent(get_kb(), get_llm())


def page_source_provider() -> None:
    st.header("🧰 Source Provider — the KB every agent reads")
    st.caption("Spec §6.7: registry + hybrid index + citation resolver + span fetcher. Sources retain file hashes and acquisition provenance.")
    kb = get_kb()

    st.markdown("### Registry")
    sources = kb.list_sources()
    if sources:
        st.dataframe(pd.DataFrame(sources), use_container_width=True, hide_index=True)
    else:
        st.info("KB is empty. Ingest statutes, rules, or templates below.")

    with st.expander("➕ Ingest a source", expanded=not sources):
        c1, c2 = st.columns(2)
        kind = c1.selectbox("Kind", ["statute", "case", "rules", "template"])
        title = c2.text_input("Title", key="ing_title")
        c1, c2, c3 = st.columns(3)
        citation = c1.text_input("Citation", key="ing_cite")
        court = c2.text_input("Court", key="ing_court")
        year = c3.number_input("Year", min_value=1800, max_value=2100, value=None, key="ing_year")
        c1, c2, c3 = st.columns(3)
        url = c1.text_input("Canonical URL", key="ing_url")
        jurisdiction = c2.text_input("Jurisdiction", key="ing_jur")
        domain = c3.text_input("Domain", key="ing_dom")
        text = st.text_area("Full text (verbatim; never invent)", height=220, key="ing_text")
        if st.button("⬆ Ingest", type="primary", disabled=not (title and text.strip())):
            try:
                source_id = kb.ingest_source(
                    kind=kind, title=title, text=text, citation=citation or None,
                    court=court or None, year=int(year) if year else None,
                    url=url or None, jurisdiction=jurisdiction or None,
                    domain=domain or None,
                )
                st.success(f"Ingested as `{source_id}`")
                st.cache_resource.clear()
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    st.markdown("### Search playground")
    q = st.text_input("Query", key="search_q")
    kind_filter = st.selectbox("Kind filter", ["any", "statute", "case", "rules"], key="search_kind")
    if q:
        hits = kb.hybrid_search(q, kind=None if kind_filter == "any" else kind_filter)
        if hits:
            st.dataframe(
                pd.DataFrame(
                    [{"source_id": h.source_id, "section": h.section, "score": h.score, "text": h.text[:180]}
                     for h in hits]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.warning("No hits — callers must report 'insufficient sources', never guess.")


def page_matter_workspace() -> None:
    st.header("🗂️ Matter Workspace — case-specific documents")
    st.caption(
        "Client files and notes are stored separately from the shared legal KB. "
        "They are chunked and embedded for matter-scoped semantic retrieval."
    )
    st.warning(
        "Local demo storage is unencrypted and this app has no user sign-in or "
        "matter-level authorization yet. Do not expose this demo to multiple "
        "lawyers or use it as a production client-data system. When you run an "
        "LLM agent, the retrieved evidence excerpts are sent to the configured "
        "LLM provider; embeddings are computed locally."
    )
    store = get_matter_store()
    st.caption(
        f"Matter database: `{MATTER_DB_PATH}` · vector database: "
        f"`{MATTER_VECTOR_PATH}` · embedding model: `{store.embedding_model}`"
    )

    with st.form("create_matter_form"):
        title = st.text_input("New matter name", placeholder="Client or matter label")
        create = st.form_submit_button("＋ Create matter", type="primary")
    if create:
        try:
            matter_id = store.create_matter(title)
            st.session_state["pending_active_matter_id"] = matter_id
            st.success("Matter created and selected.")
            st.rerun()
        except ValueError as error:
            st.error(str(error))

    matter_id, matter_title = _active_matter()
    if not matter_id:
        st.info("Create a matter, then select it from the sidebar to add documents.")
        return
    st.subheader(matter_title)

    uploads = st.file_uploader(
        "Upload matter files (PDF with text layer, TXT, or Markdown)",
        type=["pdf", "txt", "md"],
        accept_multiple_files=True,
        key=f"matter_upload_{matter_id}",
    )
    if st.button(
        "⬆ Save files to this matter",
        type="primary",
        disabled=not uploads,
        key=f"save_matter_files_{matter_id}",
    ):
        saved = 0
        for upload in uploads or []:
            try:
                document = store.ingest_file_bytes(
                    matter_id,
                    upload.name,
                    upload.getvalue(),
                    mime_type=upload.type,
                )
                st.success(f"Saved {document.filename} · {document.document_id}")
                saved += 1
            except Exception as error:  # noqa: BLE001 - report one rejected upload and continue
                st.error(f"{upload.name}: {type(error).__name__}: {error}")
        if saved:
            st.rerun()

    with st.expander("＋ Add matter text or notes"):
        text_title = st.text_input(
            "Document label", value="Matter notes", key=f"matter_text_title_{matter_id}"
        )
        text = st.text_area(
            "Paste client facts, correspondence, or notes",
            height=180,
            key=f"matter_text_{matter_id}",
        )
        if st.button(
            "Save text to this matter",
            disabled=not text.strip(),
            key=f"save_matter_text_{matter_id}",
        ):
            try:
                document = store.ingest_text(matter_id, text_title, text)
                st.success(f"Saved {document.filename} · {document.document_id}")
                st.rerun()
            except Exception as error:  # noqa: BLE001 - show indexing failures
                st.error(f"Could not save matter text: {type(error).__name__}: {error}")

    documents = store.list_documents(matter_id)
    st.markdown("### Saved documents")
    if documents:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Document": doc.filename,
                        "Document ID": doc.document_id,
                        "Pages": doc.page_count,
                        "Saved": doc.created_at,
                    }
                    for doc in documents
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No documents saved to this matter yet.")

    st.markdown("### Matter semantic search")
    search_query = st.text_input(
        "Search only this matter's documents", key=f"matter_search_{matter_id}"
    )
    if search_query:
        try:
            hits = store.search(matter_id, search_query, top_k=8)
            if hits:
                for hit in hits:
                    page = f" · page {hit.page}" if hit.page is not None else ""
                    st.markdown(
                        f"**{hit.filename}{page}** · similarity {hit.score:.3f}"
                    )
                    st.write(hit.text)
            else:
                st.info("No chunks are available for this matter yet.")
        except Exception as error:  # noqa: BLE001 - surface local model/index setup failures
            st.error(f"Matter search failed: {type(error).__name__}: {error}")


def page_user_side(name: str) -> None:
    st.header(f"👤 {name} — not built yet")
    st.info(
        "Spec §5/§6 places this on the user side; it is next in the build order after "
        "the lawyer side is wired end-to-end."
    )
    plans = {
        "Intent Router": "InLegalBERT classifier → intent + practice area + confidence; low confidence → Clarification.",
        "Guidance Agent": "Plain-language Q&A, document simplification, 'do I need a lawyer?' triage; UPL guard.",
        "Clarification Agent": "detect_missing_fields + interrupt() to ask for jurisdiction/dates/parties (max 2 questions).",
        "Matchmaking": "No-LLM directory match to verified lawyers by domain + jurisdiction; consent-gated summary sharing.",
    }
    st.markdown(f"**Plan:** {plans.get(name, '')}")
    st.markdown("It will reuse `legal_ai_agents/shared/source_provider.py` and the same LangGraph state.")


# ------------------------------------------------------------------- shell

PAGES = {
    "Research Crew (CrewAI)": page_research,
    "Drafting Crew (CrewAI)": page_drafting,
    "Strategy Crew (CrewAI)": page_strategy,
    "Similar Case Agent": page_similar_cases,
    "Verification Agent": page_verification,
    "Citation Provider": page_citations,
    "Compliance Agent": page_compliance,
    "Approval Gate": page_approval,
    "Full Pipeline (LangGraph)": page_pipeline,
    "Source Provider (KB)": page_source_provider,
    "Matter Workspace": page_matter_workspace,
}

USER_PLANS = ["Intent Router", "Guidance Agent", "Clarification Agent", "Matchmaking"]

with st.sidebar:
    st.title("⚖️ AIGAL Agent Lab")
    st.caption("Legal AI platform (India) — agent demo, spec §2-6")
    options = [f"{side} · {name}" for side, name in AGENTS]
    choice = st.selectbox("Agent", options, index=0)
    st.divider()
    matters = get_matter_store().list_matters()
    matter_labels = {
        matter["matter_id"]: (
            f"{matter['title']} ({matter['document_count']} files)"
        )
        for matter in matters
    }
    matter_options = [None, *matter_labels.keys()]
    pending_matter_id = st.session_state.pop("pending_active_matter_id", None)
    if pending_matter_id in matter_options:
        st.session_state["active_matter_selection"] = pending_matter_id
    if st.session_state.get("active_matter_selection") not in matter_options:
        active_matter_id = st.session_state.get("active_matter_id")
        st.session_state["active_matter_selection"] = (
            active_matter_id if active_matter_id in matter_options else None
        )
    selected_matter_id = st.selectbox(
        "Active matter context",
        options=matter_options,
        format_func=lambda matter_id: (
            "No matter selected"
            if matter_id is None
            else matter_labels[matter_id]
        ),
        key="active_matter_selection",
        help="When selected, relevant evidence is retrieved only from this matter for research, strategy, and drafting.",
    )
    st.session_state["active_matter_id"] = selected_matter_id
    kb_count = get_kb().count()
    llm = get_llm()
    st.metric("KB sources", kb_count)
    model_name = str(getattr(llm, "model", "LLM")) if llm else "not connected"
    st.metric("LLM", f"{model_name.split('/')[-1]} ✓" if llm else model_name)
    if llm is None:
        st.caption("Set GROQ_API_KEY in .env to run the CrewAI crews and LLM-backed checks. "
                   "LangGraph nodes work without it (deterministic mode).")
    st.caption("Legal authorities use the shared KB; client evidence uses a separate matter store.")

side, name = choice.split(" · ")
if side == USER:
    page_user_side(name)
else:
    PAGES[name]()
