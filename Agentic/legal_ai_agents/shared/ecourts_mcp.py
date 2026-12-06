"""Live case-law source for the Similar Case Agent, backed by eCourtsIndia's MCP server.

The local ``SourceProvider`` indexes statutes and rules only: its case-law
retrieval returns nothing because the checked-in KB holds no ``kind='case'``
rows. This module gives the same ``find_similar_cases`` surface a live source,
so ``SimilarCaseAgent`` can rank real High Court and Supreme Court decisions.

Transport is a small standard-library MCP Streamable HTTP client: ``initialize``,
``notifications/initialized``, ``tools/call``. Same wire behaviour as
``demo/ecourts_mcp_demo.py``; that script stays dependency-free on purpose.

Auth: set ``ECOURTS_MCP_TOKEN`` to an ``eci_live_...`` Partner API key.
Each search is one paid ``search_cases`` call (Rs 0.20 base rate, 3x on
Pay-As-You-Go). Results are court records to verify, never a substitute for
reading the order.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from .source_provider import RetrievedChunk

__all__ = ["EcourtsCaseProvider", "EcourtsError", "MCP_URL"]

MCP_URL = os.environ.get("ECOURTS_MCP_URL", "https://mcp.ecourtsindia.com/mcp")
_PROTOCOL = "2025-03-26"
_TIMEOUT = 90
_COURT_LEVELS = {"SC", "HC", "DC", "TRIBUNAL"}
_FIELDS = (
    "cnr,caseType,courtCode,courtName,decisionDate,judges,"
    "petitioners,respondents,orderCount"
)


class EcourtsError(RuntimeError):
    """Raised when the MCP server rejects a call or cannot be reached."""


def _parse_body(text: str, content_type: str) -> dict[str, Any]:
    if "text/event-stream" in content_type:
        for line in reversed(text.splitlines()):
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload:
                    try:
                        return json.loads(payload)
                    except json.JSONDecodeError:
                        continue
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise EcourtsError(f"unparseable MCP response: {text[:200]}") from exc


class _Client:
    """Minimal MCP Streamable HTTP client with one reused session."""

    def __init__(self, url: str, token: str, timeout: int = _TIMEOUT) -> None:
        self.url = url
        self.timeout = timeout
        self.session_id: str | None = None
        self._next_id = 0
        self._headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
        }

    def _post(self, body: dict[str, Any], notify: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {"jsonrpc": "2.0", **body}
        if not notify:
            self._next_id += 1
            payload["id"] = self._next_id
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode(),
            headers=dict(self._headers),
            method="POST",
        )
        if self.session_id:
            request.add_header("Mcp-Session-Id", self.session_id)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                self.session_id = response.headers.get("Mcp-Session-Id", self.session_id)
                raw = response.read().decode("utf-8", "replace")
                content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            hint = ""
            if exc.code == 401:
                hint = " (token rejected: set ECOURTS_MCP_TOKEN to an eci_live_... key)"
            elif "INSUFFICIENT_CREDITS" in detail:
                hint = " (out of credits: top up at ecourtsindia.com)"
            raise EcourtsError(f"HTTP {exc.code}{hint}: {detail}") from exc
        except OSError as exc:
            raise EcourtsError(f"MCP server unreachable: {exc}") from exc
        if notify or not raw.strip():
            return {}
        parsed = _parse_body(raw, content_type)
        if "error" in parsed:
            raise EcourtsError(json.dumps(parsed["error"])[:400])
        return parsed

    def initialize(self) -> None:
        self._post(
            {
                "method": "initialize",
                "params": {
                    "protocolVersion": _PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "aigal-similar-case", "version": "0.1.0"},
                },
            }
        )
        self._post({"method": "notifications/initialized"}, notify=True)

    def call(self, name: str, arguments: dict[str, Any]) -> str:
        result = self._post(
            {"method": "tools/call", "params": {"name": name, "arguments": arguments}}
        )["result"]
        text = "\n".join(
            block.get("text", "")
            for block in result.get("content", [])
            if block.get("type") == "text"
        )
        if result.get("isError"):
            raise EcourtsError(text[:400] or f"{name} failed")
        return text


class EcourtsCaseProvider:
    """``find_similar_cases`` over live eCourtsIndia case data.

    Duck-types the one method ``SimilarCaseAgent`` uses, so it can replace the
    local ``SourceProvider`` for that node without changing the agent.
    """

    def __init__(
        self,
        token: str | None = None,
        *,
        url: str | None = None,
        court_levels: str = "HC,SC",
        timeout: int = _TIMEOUT,
        detail_limit: int = 3,
    ) -> None:
        token = (token or os.environ.get("ECOURTS_MCP_TOKEN", "")).strip()
        if not token:
            raise EcourtsError(
                "ECOURTS_MCP_TOKEN is not set; add an eci_live_... Partner API key."
            )
        self.court_levels = court_levels
        self.detail_limit = max(0, detail_limit)
        self.last_error: str | None = None
        self.last_total: int | None = None
        self.last_detail_errors: list[str] = []
        self.records: dict[str, dict[str, Any]] = {}
        self._court_names: dict[str, str] = {}
        self._client = _Client(url or MCP_URL, token, timeout)
        self._ready = False

    # ------------------------------------------------------------- transport

    def _ensure_session(self) -> None:
        if not self._ready:
            self._client.initialize()
            self._ready = True

    def _call(self, name: str, arguments: dict[str, Any]) -> str:
        self._ensure_session()
        try:
            return self._client.call(name, arguments)
        except EcourtsError:
            # A dropped/expired session is cheap to rebuild; retry once.
            self._ready = False
            self._ensure_session()
            return self._client.call(name, arguments)

    # ------------------------------------------------------------- interface

    def find_similar_cases(
        self,
        query: str,
        *,
        jurisdiction: str | None = None,
        domain: str | None = None,
        court: str | None = None,
        year: int | None = None,
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Search decided cases matching the fact pattern.

        ``jurisdiction``/``domain`` are accepted for interface parity; only a
        court level (SC, HC, DC, TRIBUNAL) narrows the live search, because
        eCourts codes are not the KB's taxonomy. A failed call records
        ``last_error`` and returns an empty list so the node degrades honestly.
        """
        text = " ".join((query or "").split())
        if not text:
            return []
        arguments: dict[str, Any] = {
            "query": text[:500],
            "hasJudgments": True,
            "pageSize": max(1, min(top_k * 2, 50)),
            "page": 1,
            "fields": _FIELDS,
            "sortBy": "score",
        }
        level = (jurisdiction or "").strip().upper()
        arguments["courtLevels"] = level if level in _COURT_LEVELS else self.court_levels
        if year:
            arguments["decisionYears"] = str(year)
        self.last_detail_errors = []
        self.records = {}
        self._court_names = {}
        try:
            text_out = self._call("search_cases", arguments)
        except EcourtsError as exc:
            self.last_error = str(exc)
            return []
        self.last_error = None
        return self._to_chunks(text_out)

    # --------------------------------------------------------------- details

    def load_records(
        self,
        source_ids: list[str],
        *,
        limit: int | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Hearing history and order index for the named cases.

        Call once, after ranking, so reformulation rounds never buy the same
        case brief twice. Each unseen CNR costs one ``get_case_brief`` call.
        """
        wanted = list(dict.fromkeys(str(s) for s in source_ids if s))
        cap = self.detail_limit if limit is None else max(0, limit)
        loaded: dict[str, dict[str, Any]] = {}
        for cnr in wanted[:cap]:
            record = self.records.get(cnr) or self._fetch_record(cnr)
            if record is None:
                continue
            self.records[cnr] = record
            loaded[cnr] = record
        return loaded

    def brief_case(self, cnr: str) -> dict[str, Any]:
        """Anchor brief: normalized record plus the display fields the card needs."""
        text_out = self._call("get_case_brief", {"cnr": cnr, "raw_full": True})
        match = re.search(r"<raw_json>\s*(.*?)\s*</raw_json>", text_out, re.S)
        if not match:
            raise EcourtsError(f"{cnr}: no structured payload")
        try:
            raw = json.loads(match.group(1))
        except json.JSONDecodeError as exc:
            raise EcourtsError(f"{cnr}: unparseable payload") from exc
        case = ((raw.get("data") or {}).get("courtCaseData") or {})
        if not case:
            raise EcourtsError(f"{cnr}: empty case record")
        human = text_out.split("<raw_json>")[0]
        record = _record_from_case(cnr, case, _human_line(human, "Court"))
        petitioners = case.get("petitioners") or []
        respondents = case.get("respondents") or []
        title = (
            _structured_title(human)
            or f"{petitioners[0] if petitioners else 'Petitioner'}"
            f" v {respondents[0] if respondents else 'Respondent'}"
        )
        acts = _human_line(human, "Acts/Sections")
        category = _human_line(human, "Category")
        case_label = _human_line(human, "Case")
        record.update(
            {
                "title": title,
                "case_label": case_label,
                "acts": acts,
                "category": category,
                "provisions": _provision_paths(raw),
                # Deterministic fallback when the user types no subject terms.
                "search_text": _search_terms(acts, category, case_label),
            }
        )
        self.records[cnr] = record
        return record

    def fetch_order(
        self,
        cnr: str,
        filename: str,
        *,
        include_pdf: bool = True,
        max_wait: int = 55,
    ) -> dict[str, Any]:
        """One order: extracted markdown plus a 24-hour signed-PDF link.

        The server cross-checks the PDF's internal date against the order index
        and states the verdict at the top; ``wrong_document`` mirrors it so the
        UI can refuse to present a reused filename as the indexed order.
        """
        text_out = self._call(
            "get_order_markdown",
            {
                "cnr": cnr,
                "filename": filename,
                "includePdf": include_pdf,
                "maxWaitSeconds": max_wait,
            },
        )
        raw: dict[str, Any] = {}
        match = re.search(r"<raw_json>\s*(.*?)\s*</raw_json>", text_out, re.S)
        if match:
            try:
                raw = json.loads(match.group(1))
            except json.JSONDecodeError:
                raw = {}
        data = raw.get("data") or {}
        notice = text_out.split("<raw_json>")[0].strip()
        if "WRONG DOCUMENT" in notice:
            # Keep only the date verdict; the rest duplicates the header block.
            notice = notice.split("📄 Order markdown")[0].strip()
        return {
            "cnr": cnr,
            "filename": filename,
            "markdown": str(data.get("markdownContent") or ""),
            "pdf_url": str(data.get("pdfDownloadUrl") or ""),
            "date_verified": "DATE VERIFIED" in notice and "WRONG DOCUMENT" not in notice,
            "wrong_document": "WRONG DOCUMENT" in notice,
            "notice": notice[:1500],
        }

    def _fetch_record(self, cnr: str) -> dict[str, Any] | None:
        """Hearing history and order index for one case (``get_case_brief``)."""
        try:
            text_out = self._call("get_case_brief", {"cnr": cnr, "raw_full": True})
        except EcourtsError as exc:
            self.last_detail_errors.append(f"{cnr}: {exc}")
            return None
        match = re.search(r"<raw_json>\s*(.*?)\s*</raw_json>", text_out, re.S)
        if not match:
            self.last_detail_errors.append(f"{cnr}: no structured payload")
            return None
        try:
            raw = json.loads(match.group(1))
        except json.JSONDecodeError:
            self.last_detail_errors.append(f"{cnr}: unparseable payload")
            return None
        case = ((raw.get("data") or {}).get("courtCaseData") or {})
        if not case:
            self.last_detail_errors.append(f"{cnr}: empty case record")
            return None
        return _record_from_case(cnr, case, self._court_names.get(cnr, ""))

    def _to_chunks(self, text_out: str) -> list[RetrievedChunk]:
        match = re.search(r"<raw_json>\s*(.*?)\s*</raw_json>", text_out, re.S)
        json_doc = None
        if match:
            try:
                json_doc = json.loads(match.group(1))
            except json.JSONDecodeError:
                json_doc = None
        data = ((json_doc or {}).get("data") or {})
        rows = data.get("results") or []
        self.last_total = data.get("totalHits")
        chunks: list[RetrievedChunk] = []
        for rank, row in enumerate(rows):
            cnr = str(row.get("cnr") or "").strip()
            if not cnr:
                continue
            petitioners = ", ".join(row.get("petitioners") or []) or "Petitioner"
            respondents = ", ".join(row.get("respondents") or []) or "Respondent"
            court = row.get("courtName") or row.get("courtCode") or "Court"
            decided = row.get("decisionDate") or "date not recorded"
            case_type = row.get("caseType") or "case"
            self._court_names[cnr] = str(court)
            summary = (
                f"{case_type} {cnr} — {court} — decided {decided}. "
                f"{petitioners} v {respondents}."
            )
            chunks.append(
                RetrievedChunk(
                    source_id=cnr,
                    chunk_id=cnr,
                    section="case",
                    text=summary,
                    score=round(max(0.05, 1.0 - 0.08 * rank), 4),
                    page=None,
                )
            )
        return chunks


def _human_line(text: str, label: str) -> str:
    """One ``Label: value`` line from the brief's human-readable header."""
    match = re.search(rf"^{re.escape(label)}:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _search_terms(*parts: str) -> str:
    """Join brief fields into a Solr-safe fallback query."""
    text = " ".join(part for part in parts if part)
    text = re.sub(r"[|\[\](){}:;]", " ", text)
    return " ".join(text.split())[:500]


def _structured_title(text: str) -> str:
    match = re.search(r'"title"\s*:\s*"([^"]+)"', text)
    return match.group(1).strip() if match else ""


def _provision_paths(payload: Any) -> list[str]:
    """Provision paths (``1881/26|s|138``) from structured record entries."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            act_key = node.get("actKey") or node.get("act_key")
            number = node.get("number") or node.get("section")
            if act_key and number:
                found.add(f"{act_key}|{node.get('unit') or 's'}|{number}")
            for value in node.values():
                walk(value)

    walk(payload)
    return sorted(found)


def _record_from_case(
    cnr: str, case: dict[str, Any], fallback_court: str = ""
) -> dict[str, Any]:
    """Normalise ``courtCaseData`` into the hearing and order view the UI shows."""
    court = str(case.get("courtName") or "")
    if fallback_court and (not court or court.isupper()):
        # Older records store the court code alone ("DLHC"); the search row
        # carries the full name.
        court = fallback_court
    hearings: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for entry in case.get("historyOfCaseHearings") or []:
        date = str(entry.get("businessOnDate") or entry.get("hearingDate") or "")
        purpose = str(entry.get("purposeOfListing") or "")
        judge = str(entry.get("judge") or "")
        if not date or (date, purpose, judge) in seen:
            continue
        seen.add((date, purpose, judge))
        hearings.append({"date": date, "purpose": purpose, "judge": judge})
    hearings.sort(key=lambda row: row["date"])

    orders: list[dict[str, str]] = []
    for key, label in (("judgmentOrders", "Judgment"), ("interimOrders", "Interim")):
        for entry in case.get(key) or []:
            orders.append(
                {
                    "date": str(entry.get("orderDate") or ""),
                    "type": str(entry.get("orderType") or label),
                    "file": str(entry.get("orderUrl") or ""),
                }
            )
    orders.sort(key=lambda row: row["date"], reverse=True)

    return {
        "cnr": cnr,
        "status": str(case.get("caseStatus") or ""),
        "court": court,
        "decision_date": str(case.get("decisionDate") or ""),
        "first_hearing": str(case.get("firstHearingDate") or ""),
        "last_hearing": str(case.get("lastHearingDate") or ""),
        "next_hearing": str(case.get("nextHearingDate") or ""),
        "hearing_count": case.get("hearingCount"),
        "hearings": hearings,
        "orders": orders,
    }
