"""Tests for the LangGraph lawyer-side pipeline nodes and wiring.

Runs the full graph with a stub worker (no LLM, no network) to prove the
flow: worker -> verify -> cite -> comply -> approve (interrupt) -> resume.
"""

from __future__ import annotations

from typing import Any

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from legal_ai_agents.lawyer_side.graph import build_lawyer_graph
from legal_ai_agents.lawyer_side.graph.nodes import VerificationAgent
from legal_ai_agents.lawyer_side.graph.nodes.citations import CitationProvider
from legal_ai_agents.shared.source_provider import SourceProvider

STATUTE_TEXT = """The Payment of Wages Act, 1936

Section 5. Time and mode of payment of wages.
Every employer shall be responsible for payment of all wages.
"""


@pytest.fixture()
def kb() -> SourceProvider:
    provider = SourceProvider()
    provider.ingest_source(
        kind="statute",
        title="The Payment of Wages Act, 1936",
        text=STATUTE_TEXT,
        jurisdiction="India",
        domain="labour",
        year=1936,
    )
    return provider


def _stub_worker(text: str, claims: list[dict[str, Any]]):
    def worker(state: dict) -> dict:
        return {"worker": "research", "worker_output": {"memo": text}, "claims": claims}

    return worker


def _claim(claim_id: str, text: str, source_id: str, span: str) -> dict[str, Any]:
    return {"id": claim_id, "text": text, "source_id": source_id, "span": span, "status": "pending"}


def test_verification_drops_unresolvable_and_span_mismatch(kb: SourceProvider) -> None:
    statute = kb.get_source("The Payment of Wages Act, 1936")
    assert statute is not None
    verify = VerificationAgent(kb)
    claims = [
        _claim("C1", "Employer pays wages.", statute.source_id,
               "Every employer shall be responsible for payment of all wages."),
        _claim("C2", "Employer pays wages.", "SRC-STA-DOESNOTEXIST",
               "Every employer shall be responsible for payment of all wages."),
        _claim("C3", "Employer pays wages.", statute.source_id, "a span not in the source"),
    ]
    patch = verify({"claims": claims, "loop_count": 0})
    assert len(patch["claims"]) == 1
    assert patch["claims"][0]["id"] == "C1"
    assert len(patch["failed_claims"]) == 2
    reasons = {c["reason"] for c in patch["failed_claims"]}
    assert reasons == {"unresolved_source", "span_mismatch"}
    assert patch["confidence"] == pytest.approx(1 / 3, abs=1e-3)


def test_verification_all_failed_sets_insufficient_sources(kb: SourceProvider) -> None:
    verify = VerificationAgent(kb)
    patch = verify(
        {"claims": [_claim("C1", "x", "SRC-STA-NOPE", "y")], "loop_count": 0}
    )
    assert patch["claims"] == []
    assert patch["error"] == "insufficient_sources"
    assert patch["loop_count"] == 1


def test_citation_provider_formats_from_registry(kb: SourceProvider) -> None:
    statute = kb.get_source("The Payment of Wages Act, 1936")
    assert statute is not None
    cite = CitationProvider(kb, check_links=False)
    claims = [
        _claim("C1", "Employer must pay all wages.", statute.source_id,
               "Every employer shall be responsible for payment of all wages.")
    ]
    patch = cite({"claims": claims, "worker_output": {"memo": "Employer must pay all wages."}})
    outcome = patch["cited_outcome"]
    assert "[1]" in outcome["text"]
    formatted = outcome["citations"][0]["formatted"]
    # statute citation format is built from registry title + year only
    assert "Payment of Wages Act" in formatted and "(1936)" in formatted
    assert outcome["citations"][0]["link_status"] == "unverified"  # no URL registered


def _build(kb: SourceProvider, claims: list[dict[str, Any]]):
    graph = build_lawyer_graph(
        provider=kb,
        llm=None,
        workers={"research": _stub_worker("Employer must pay all wages.", claims)},
        approval_required=True,
    )
    return graph


def test_full_graph_reaches_approval_interrupt_and_resumes(kb: SourceProvider) -> None:
    statute = kb.get_source("The Payment of Wages Act, 1936")
    assert statute is not None
    claims = [
        _claim("C1", "Employer must pay all wages.", statute.source_id,
               "Every employer shall be responsible for payment of all wages.")
    ]
    graph = _build(kb, claims)
    config = {"configurable": {"thread_id": "t1"}}
    state = graph.invoke(
        {"query": "wages", "intent": "research", "jurisdiction": "India", "domain": "labour"},
        config,
    )
    # paused at the approval gate
    assert state["cited_outcome"]["citations"]
    assert not state.get("approval")  # gate not passed yet
    assert state["claims"][0]["status"] == "verified"

    resumed = graph.invoke(
        Command(resume={"status": "approved", "by": "adv_sharma"}), config
    )
    assert resumed["approval"]["status"] == "approved"
    assert resumed["audit"][0]["ai_generated"] is True
    assert resumed["compliance"]["pass"] is True
    assert resumed["compliance"]["flags"][0]["rule"] == "no_rules_registered"


def test_verify_failure_loops_back_to_same_worker(kb: SourceProvider) -> None:
    calls: list[int] = []

    def flaky_worker(state: dict) -> dict:
        calls.append(1)
        round_no = len(calls)
        if round_no == 1:
            # bad claim first: verification should send it back to this worker
            bad = _claim("C1", "made up", "SRC-STA-NOPE", "nope")
            return {"worker": "research", "worker_output": {"memo": "x"},
                    "claims": [bad]}
        statute = kb.get_source("The Payment of Wages Act, 1936")
        assert statute is not None
        good = _claim("C1", "Employer must pay all wages.", statute.source_id,
                      "Every employer shall be responsible for payment of all wages.")
        return {"worker": "research", "worker_output": {"memo": "x"}, "claims": [good]}

    graph = build_lawyer_graph(
        provider=kb, llm=None, workers={"research": flaky_worker},
        approval_required=False,
    )
    final = graph.invoke(
        {"query": "wages", "intent": "research", "jurisdiction": "India", "domain": "labour"},
        {"configurable": {"thread_id": "t2"}},
    )
    assert len(calls) == 2  # exactly one verify-failure loop
    assert final["claims"][0]["status"] == "verified"
    assert final["cited_outcome"]["citations"]


def test_intent_without_worker_is_rejected(kb: SourceProvider) -> None:
    graph = _build(kb, [])
    with pytest.raises(ValueError):
        graph.invoke(
            {"query": "q", "intent": "user_qa", "jurisdiction": "SC", "domain": "labour"},
            {"configurable": {"thread_id": "t3"}},
        )
