"""Verification Agent (spec 6.1): the gate on every lawyer-side output.

Check order is deterministic-first, LLM-last:

1. ``source_id`` resolves in the Source Provider registry,
2. the claimed ``span`` actually exists in that source (``get_span``),
3. only then an optional LLM support check (does the source support the claim?).

A claim with no verified ``source_id`` is dropped. If every claim is dropped,
the graph is told to say "insufficient sources" instead of shipping prose.
"""

from __future__ import annotations

import re
from typing import Any

from ....shared.source_provider import SourceProvider
from ....shared.llm_support import llm_call
from ..state import LawyerState

__all__ = ["VerificationAgent"]

_FREEFORM_CITATION = re.compile(
    r"\b(?:AIR|SCC|SCR|Cri\s*L\.?J|M\s*L\.?J)\s+\d{4}\b|\(\d{4}\)\s*\d+\s*SCC\b",
    re.IGNORECASE,
)


class VerificationAgent:
    """Callable LangGraph node: state in, verified/failed claim state out."""

    def __init__(
        self,
        provider: SourceProvider,
        llm: Any = None,
        *,
        check_freeform_citations: bool = True,
    ) -> None:
        self.provider = provider
        self.llm = llm
        self.check_freeform_citations = check_freeform_citations

    def __call__(self, state: LawyerState) -> dict[str, Any]:
        claims = state.get("claims", [])
        verified: list[dict] = []
        failed: list[dict] = []
        flags: list[str] = []

        for claim in claims:
            failure = self._check(claim, flags)
            if failure is None:
                verified.append({**claim, "status": "verified"})
            else:
                failed.append({**claim, "status": "failed", "reason": failure})

        patch: dict[str, Any] = {
            "claims": verified,
            "failed_claims": failed,
            "confidence": self._confidence(claims, verified, failed),
        }
        if failed:
            patch["loop_count"] = state.get("loop_count", 0) + 1
        if claims and not verified:
            patch["error"] = "insufficient_sources"
            patch["flags"] = flags + ["insufficient_sources"]
        elif flags:
            patch["flags"] = flags
        return patch

    # ------------------------------------------------------------ checks

    def _check(self, claim: dict, flags: list[str]) -> str | None:
        """Return a failure reason, or None when the claim survives."""
        source_id = str(claim.get("source_id", "") or "")
        if not source_id:
            return "missing_source_id"

        source = self.provider.get_source(source_id)
        if source is None:
            return "unresolved_source"

        span_match = self.provider.get_span(source_id, str(claim.get("span", "") or ""))
        if span_match is None:
            return "span_mismatch"

        if self.check_freeform_citations:
            self._flag_freeform(claim, source_id, flags)

        if self.llm is not None:
            verdict = self._nli(source.text, str(claim.get("span", "")), str(claim.get("text", "")))
            if verdict == "REFUTES":
                return "nli_refuted"
            if verdict == "UNCLEAR":
                flags.append(f"nli_unclear:{claim.get('id')}")
        return None

    def _flag_freeform(self, claim: dict, source_id: str, flags: list[str]) -> None:
        """A claim whose text cites AIR/SCC/... is only allowed if that
        citation resolves to the same registered source it claims."""
        text = str(claim.get("text", ""))
        for match in _FREEFORM_CITATION.finditer(text):
            citation = match.group(0)
            resolved = self.provider.resolve_citation(citation)
            if resolved is None:
                flags.append(f"freeform_citation:{claim.get('id')}:{citation}")
            elif resolved != source_id:
                flags.append(f"citation_source_conflict:{claim.get('id')}:{citation}")

    def _nli(self, source_text: str, span: str, claim_text: str) -> str:
        """Does the source (restricted to the cited span) support the claim?"""
        try:
            answer = llm_call(
                self.llm,
                "You are a strict entailment checker for Indian legal output. "
                "Answer with exactly one word: SUPPORTS, REFUTES, or UNCLEAR.",
                f"Source passage:\n\"\"\"{span[:4000]}\"\"\"\n\nClaim:\n"
                f"\"\"\"{claim_text}\"\"\"\n\nOne word verdict:",
            )
        except Exception:  # noqa: BLE001 - LLM outage must not pass/fail silently
            return "UNCLEAR"
        verdict = answer.strip().upper()
        if verdict.startswith("SUPPORT"):
            return "SUPPORTS"
        if verdict.startswith("REFUTE"):
            return "REFUTES"
        return "UNCLEAR"

    @staticmethod
    def _confidence(claims: list[dict], verified: list[dict], failed: list[dict]) -> float:
        if not claims:
            return 0.0
        return round(len(verified) / len(claims), 3)
