"""Guidance Agent: plain-language preparation steps plus unchecked source excerpts.

Mirrors the backend ``/api/research`` public behaviour. It never states legal rights or
conclusions; with no retrieved sources it says so. An LLM is optional and not used here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .intent import is_english_only_gap

DISCLAIMER = ("AIGAL does not give verified legal advice. Check every excerpt against its original "
              "and current law, and speak to a qualified lawyer.")
STEPS = [
    "Write down what happened and when.",
    "Keep any agreements, notices, receipts, and messages together.",
    "Check whether a notice, hearing, or deadline needs prompt attention.",
    "Prepare specific questions for a qualified lawyer.",
]
TOPIC_STEPS = {
    "consumer": ["Note the seller's name, order ID and your complaint history; many consumer complaints start with a written notice to the seller."],
    "employment": ["Collect offer letter, payslips and any termination or resignation emails."],
    "property": ["Collect the rent or sale agreement, payment receipts and any notices exchanged."],
}


@dataclass
class Guidance:
    summary: str
    steps: list[str]
    sources: list[dict[str, Any]] = field(default_factory=list)
    status: str = "Awaiting verified knowledge base"
    disclaimer: str = DISCLAIMER


def _chunk_to_source(chunk: Any) -> dict[str, Any]:
    return {
        "sourceId": getattr(chunk, "source_id", ""),
        "citation": getattr(chunk, "citation", ""),
        "excerpt": (getattr(chunk, "text", "") or "")[:600],
        "status": "unchecked",
    }


def guide(question: str, topic: str = "other", provider: Any = None, top_k: int = 4) -> Guidance:
    """``provider`` is any object with ``hybrid_search(query, top_k=...)`` (e.g. SourceProvider)."""
    note = ("Legal sources are searchable in English only for now. Try the same question in English. "
            if is_english_only_gap(question) else "")
    steps = STEPS[:1] + TOPIC_STEPS.get(topic, []) + STEPS[1:]
    chunks = []
    if provider is not None and question.strip():
        chunks = list(provider.hybrid_search(question, top_k=top_k))
    if chunks:
        return Guidance(
            note + "The local index found passages that may relate to your question. Check each excerpt "
            "against its original and current law before drawing a conclusion.",
            steps, [_chunk_to_source(c) for c in chunks], "Primary-source excerpts need review")
    return Guidance(
        note + "We can help you organize this question, but cannot yet explain your legal rights or give "
        "an answer. Legal sources and a qualified professional are needed to assess your situation.",
        steps)
