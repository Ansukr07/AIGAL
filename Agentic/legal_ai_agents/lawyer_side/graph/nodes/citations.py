"""Citation Provider (spec 6.2): deterministic node, no LLM.

Attaches registry-backed citations to the verified outcome. It never creates a
citation; it only formats citations that already resolved during verification.
Dead or missing links are flagged rather than fabricated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ....shared.source_provider import SourceProvider
from ..state import LawyerState

__all__ = ["CitationProvider"]

_LINK_TIMEOUT_SECONDS = 4.0


class CitationProvider:
    """Callable LangGraph node: verified claims -> cited_outcome."""

    def __init__(
        self,
        provider: SourceProvider,
        *,
        check_links: bool = True,
        simplified: bool = False,
    ) -> None:
        self.provider = provider
        self.check_links = check_links
        self.simplified = simplified  # user side gets short cites; lawyer side full

    def __call__(self, state: LawyerState) -> dict[str, Any]:
        claims = state.get("claims", [])
        body = self._body_text(state.get("worker_output", {}))
        annotated, markers = self._insert_markers(body, claims)

        citations: list[dict] = []
        unverified: list[str] = []
        for i, claim in enumerate(claims, start=1):
            entry = self._cite(i, claim)
            citations.append(entry)
            if entry["link_status"] != "verified":
                unverified.append(str(claim.get("id")))

        cited_outcome = {
            "text": annotated,
            "citations": citations,
            "unverified_claims": unverified,
        }
        if not claims:
            cited_outcome["note"] = (
                "No verified claims survived verification: insufficient sources."
            )
        return {"cited_outcome": cited_outcome}

    # ------------------------------------------------------------ internals

    @staticmethod
    def _body_text(worker_output: dict) -> str:
        for key in ("memo", "draft", "strategy_report"):
            value = worker_output.get(key)
            if isinstance(value, str):
                return value
        return str(worker_output.get("text", ""))

    def _insert_markers(
        self, body: str, claims: list[dict]
    ) -> tuple[str, list[int]]:
        """Insert [n] after each claim's text where it appears in the body;
        claims not found in the body get an annexure so nothing is lost."""
        markers: list[int] = []
        annotated = body
        missing: list[dict] = []
        for i, claim in enumerate(claims, start=1):
            snippet = str(claim.get("text", "")).strip()
            probe = snippet[:80]
            idx = annotated.find(probe) if probe else -1
            if idx != -1:
                insert_at = idx + len(probe)
                annotated = (
                    annotated[:insert_at] + f" [{i}]" + annotated[insert_at:]
                )
                markers.append(i)
            else:
                missing.append(claim)
        if missing:
            annex = "\n\nAnnexure of claims:\n" + "\n".join(
                f" [{len(markers) + j + 1}] {c.get('text')}" for j, c in enumerate(missing)
            )
            annotated += annex
            markers.extend(len(markers) + j + 1 for j in range(len(missing)))
        return annotated, markers

    def _cite(self, marker: int, claim: dict) -> dict:
        source = self.provider.get_source(str(claim.get("source_id", "")))
        if source is None:  # should not happen post-verification; fail honest
            return {
                "marker": marker,
                "claim_id": claim.get("id"),
                "source_id": claim.get("source_id"),
                "formatted": None,
                "link_status": "unverified",
                "as_of": _now(),
            }
        pinpoint = _pinpoint_of(str(claim.get("span", "")))
        formatted = _format(source.title, source.kind, source.court, source.year,
                            source.citation, pinpoint, simplified=self.simplified)
        link, link_status = self._link_status(source.url)
        return {
            "marker": marker,
            "claim_id": claim.get("id"),
            "source_id": source.source_id,
            "formatted": formatted,
            "court": source.court or "",
            "year": source.year or 0,
            "pinpoint": pinpoint or "",
            "link": link or "",
            "link_status": link_status,
            "as_of": _now(),
        }

    def _link_status(self, url: str | None) -> tuple[str | None, str]:
        if not url:
            return None, "unverified"
        if not self.check_links:
            return url, "unverified"
        import requests

        try:
            response = requests.head(url, timeout=_LINK_TIMEOUT_SECONDS, allow_redirects=True)
            if response.status_code >= 400:
                response = requests.get(url, timeout=_LINK_TIMEOUT_SECONDS, allow_redirects=True,
                                        headers={"Range": "bytes=0-256"})
            if response.status_code < 400:
                return url, "verified"
            return url, "dead"
        except requests.RequestException:
            return url, "dead"


def _pinpoint_of(span: str) -> str | None:
    import re

    match = re.search(r"(?:Section|s\.)\s*(\d+[A-Z]*)", span or "", re.IGNORECASE)
    return match.group(0) if match else None


def _format(
    title: str,
    kind: str,
    court: str | None,
    year: int | None,
    citation: str | None,
    pinpoint: str | None,
    *,
    simplified: bool,
) -> str:
    """Indian-style citation formatting from registry fields only."""
    if kind == "statute":
        base = f"The {title}" if not title.lower().startswith("the ") else title
        pin = f", {pinpoint}" if pinpoint else ""
        year_part = f" ({year})" if year else ""
        return f"{base}{pin}{year_part}"
    base = f"{title}, ({court or ''} {year or ''})".replace("( )", "").replace("  ", " ")
    if simplified:
        return base.strip().rstrip(",")
    return f"{base.strip()} {citation or ''}".strip()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
