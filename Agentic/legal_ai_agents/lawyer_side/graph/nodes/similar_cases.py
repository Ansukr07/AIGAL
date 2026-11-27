"""Similar Case Agent (spec 4.2): single-agent LangGraph node.

Finds semantically similar past cases by fact pattern, explains what matches
and what differs, and flags whether each match supports or hurts the position.
Precedents come from the legal KB; optional matter-retrieved evidence can enrich
the client fact pattern but is never returned as legal authority.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ....shared.source_provider import SourceProvider
from ....shared.llm_support import llm_json
from ..state import LawyerState

__all__ = ["SimilarCaseAgent"]

_MAX_REFORMULATIONS = 2
_MAX_MATCHES = 8


class SimilarCaseAgent:
    """Callable LangGraph node: state in, matches + claims out."""

    def __init__(self, provider: SourceProvider, llm: Any = None) -> None:
        self.provider = provider
        self.llm = llm

    def __call__(self, state: LawyerState) -> dict[str, Any]:
        facts = str(state.get("facts") or state.get("query") or "").strip()
        if not facts:
            return {"error": "no_facts", "worker": "similar_cases"}

        matter_context = str(state.get("matter_context") or "").strip()
        if matter_context:
            facts = (
                f"{facts}\n\nRetrieved client-evidence excerpts (not legal authority):\n"
                f"{matter_context}"
            )

        pattern = self._extract_fact_pattern(facts)
        hits, reformulations = self._search(pattern, state)
        matches = self._rerank_and_compare(pattern, hits, facts)

        claims = [
            {
                "id": f"SC-{i:02d}",
                "text": f"Case {match['source_id']} is similar: {match['relevance_note']}",
                "source_id": match["source_id"],
                "span": match["matched_span"],
                "status": "pending",
            }
            for i, match in enumerate(matches, start=1)
        ]
        return {
            "worker": "similar_cases",
            "worker_output": {
                "matches": matches,
                "fact_pattern": pattern,
                "reformulations": reformulations,
            },
            "claims": claims,
            "retrieved": [
                {"source_id": m["source_id"], "type": "case", "score": m["similarity"]}
                for m in matches
            ],
        }

    # ------------------------------------------------------------- steps

    def _extract_fact_pattern(self, facts: str) -> dict[str, Any]:
        """Parties, events, issue, relief, key dates from the fact narrative."""
        if self.llm is not None:
            try:
                data = llm_json(
                    self.llm,
                    "Extract the legal fact pattern as JSON with keys parties, "
                    "events, issue, relief, key_dates. Use only the given text.",
                    facts[:6000],
                )
                if isinstance(data, dict):
                    data.setdefault("raw", facts)
                    return data
            except Exception:  # noqa: BLE001 - deterministic fallback below
                pass
        from ....shared.source_provider import normalize_text

        text = normalize_text(facts)
        parties = sorted(
            {m for m in re.findall(r"([A-Z][\w\s&.]{2,60}?)\s+(?:v\.|vs\.?)", facts)}
        )
        return {
            "raw": facts,
            "parties": parties,
            "events": [],
            "issue": text[:200],
            "relief": None,
            "key_dates": [],
            "backed_by": "heuristic",
        }

    def _search(self, pattern: dict, state: LawyerState) -> tuple[list, int]:
        """Hybrid search over case law with up to 2 query reformulations."""
        jurisdiction = state.get("jurisdiction") or None
        domain = state.get("domain") or None
        query = self._query_from(pattern)
        hits = self.provider.find_similar_cases(
            query, jurisdiction=jurisdiction, domain=domain, top_k=_MAX_MATCHES * 2
        )
        reformulations = 0
        while not hits and reformulations < _MAX_REFORMULATIONS:
            reformulations += 1
            query = self._reformulate(pattern, reformulations)
            hits = self.provider.find_similar_cases(
                query, jurisdiction=jurisdiction, domain=domain, top_k=_MAX_MATCHES * 2
            )
        return hits, reformulations

    @staticmethod
    def _query_from(pattern: dict) -> str:
        parts = [pattern.get("issue") or "", pattern.get("raw") or ""]
        parts.extend(pattern.get("events") or [])
        return " ".join(str(p) for p in parts if p)[:800]

    def _reformulate(self, pattern: dict, round_no: int) -> str:
        if round_no == 1 and pattern.get("issue"):
            return str(pattern["issue"])
        # round 2: fall back to the bare narrative, trimmed
        return str(pattern.get("raw", ""))[:400]

    def _rerank_and_compare(self, pattern: dict, hits: list, facts: str) -> list[dict]:
        """Rerank on fact overlap; explain matched vs differing facts and the
        outcome, and mark whether the precedent supports or hurts the position."""
        if not hits:
            return []
        if self.llm is not None:
            try:
                payload = {
                    "fact_pattern": {k: v for k, v in pattern.items() if k != "raw"},
                    "candidates": [
                        {
                            "source_id": h.source_id,
                            "text": h.text[:2500],
                            "bm25_score": h.score,
                        }
                        for h in hits
                    ],
                }
                data = llm_json(
                    self.llm,
                    "You are a legal comparison engine. For each candidate case "
                    "compare it to the fact pattern and output JSON with a "
                    "'matches' list; each entry has source_id, similarity "
                    "(0-1), matched_facts[], differing_facts[], outcome, "
                    "relevance_note, supports_or_hurts ('supports'|'hurts'|"
                    "'mixed'), matched_span (an exact quote from the candidate "
                    "text). Keep only genuinely similar cases, best first.",
                    json.dumps(payload, ensure_ascii=False),
                )
                matches = self._validated_llm_matches(data, hits)
                if matches:
                    return matches[:_MAX_MATCHES]
            except Exception:  # noqa: BLE001 - deterministic fallback below
                pass
        return self._heuristic_matches(hits)

    def _validated_llm_matches(self, data: dict, hits: list) -> list[dict]:
        known = {h.source_id: h for h in hits}
        matches: list[dict] = []
        for entry in data.get("matches", []):
            source_id = str(entry.get("source_id", ""))
            hit = known.get(source_id)
            if hit is None:  # hallucinated source: never accept
                continue
            span = str(entry.get("matched_span", "") or hit.text[:200])
            if not _span_in(hit.text, span):  # span must exist in the source
                span = hit.text[:200]
            matches.append(
                {
                    "source_id": source_id,
                    "similarity": float(entry.get("similarity", 0.0)),
                    "matched_facts": list(entry.get("matched_facts", [])),
                    "differing_facts": list(entry.get("differing_facts", [])),
                    "outcome": str(entry.get("outcome", "")),
                    "relevance_note": str(entry.get("relevance_note", "")),
                    "supports_or_hurts": str(entry.get("supports_or_hurts", "mixed")),
                    "matched_span": span,
                }
            )
        matches.sort(key=lambda m: m["similarity"], reverse=True)
        return matches

    def _heuristic_matches(self, hits: list) -> list[dict]:
        matches = []
        for rank, hit in enumerate(hits[:_MAX_MATCHES], start=1):
            matches.append(
                {
                    "source_id": hit.source_id,
                    "similarity": round(hit.score, 4),
                    "matched_facts": [],
                    "differing_facts": [],
                    "outcome": "",
                    "relevance_note": f"Ranked #{rank} by retrieval score over "
                    "the fact pattern (no LLM connected: overlap not analysed).",
                    "supports_or_hurts": "mixed",
                    "matched_span": hit.text[:200],
                }
            )
        return matches


def _span_in(text: str, span: str) -> bool:
    from ....shared.source_provider import normalize_text

    return normalize_text(span) in normalize_text(text)
