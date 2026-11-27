"""Shared LangGraph state for the lawyer-side graph (spec section 7).

Handoffs between nodes are structured JSON only. Every claim carries a
``source_id`` from retrieval; freeform citations are not accepted anywhere.
"""

from __future__ import annotations

from typing import Literal, TypedDict


class ClaimDict(TypedDict):
    id: str
    text: str
    source_id: str
    span: str
    status: Literal["pending", "verified", "failed"]


class CitationDict(TypedDict, total=False):
    marker: int
    claim_id: str
    source_id: str
    formatted: str
    court: str
    year: int
    pinpoint: str
    link: str
    link_status: str  # verified | dead | mismatch | unverified
    as_of: str


class LawyerState(TypedDict, total=False):
    """Single source of truth for the whole lawyer-side run."""

    session_id: str
    lang: str
    query: str
    intent: Literal["research", "drafting", "strategy", "similar_cases"]
    domain: str
    jurisdiction: str

    # Drafting-specific inputs
    facts: str
    doc_type: str
    reference_date: str | None
    matter_context: str

    sub_issues: list[str]
    retrieved: list[dict]

    # Worker handoff (memo | draft | strategy_report | matches payload)
    worker: str
    worker_output: dict
    claims: list[ClaimDict]

    # Verification output
    failed_claims: list[dict]
    loop_count: int

    # Citation Provider output
    cited_outcome: dict

    # Compliance/Ethics output
    compliance: dict  # {"pass": bool, "flags": [{"rule": ..., "issue": ...}]}

    # Approval gate output + audit trail
    approval: dict  # {"status": ..., "by": ..., "at": ...}
    audit: list[dict]

    confidence: float
    flags: list[str]
    error: str | None
