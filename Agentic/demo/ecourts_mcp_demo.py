"""Demo: drive the eCourtsIndia MCP server for the Similar Case Agent.

The Similar Case Agent in ``legal_ai_agents/lawyer_side/graph/nodes/similar_cases.py``
searches the local knowledge base. This script shows the same job against the
live court corpus over MCP: an anchor case is briefed, its statutory citations
are turned into search filters, and the server returns comparable cases.

Standard library only, so it runs without installing anything.

Setup
-----
Get a Partner API key from https://ecourtsindia.com/dashboard/api/keys, then::

    $env:ECOURTS_MCP_TOKEN = "eci_live_..."          # PowerShell
    export ECOURTS_MCP_TOKEN="eci_live_..."          # bash
    python demo/ecourts_mcp_demo.py tools

Commands
--------
``tools``    List the server's tools (free).
``brief``    Brief one case by CNR (paid).
``search``   Search cases by statute / text (paid).
``similar``  Anchor a CNR, then find cases citing the same provisions (paid).

Every paid command prints its cost and asks before spending credits. Pass
``--yes`` to skip the prompt, or ``--dry-run`` to only print the plan.

Rates are base (Enterprise) rates; Pay-As-You-Go accounts are billed 3x.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any

MCP_URL = os.environ.get("ECOURTS_MCP_URL", "https://mcp.ecourtsindia.com/mcp")
PROTOCOL = "2025-03-26"
TOOL_TIMEOUT = 120

# Base-rate cost in rupees. PAYG is 3x. Free tools are absent on purpose.
COSTS = {
    "get_case_brief": 0.50,
    "get_case_details": 0.50,
    "search_cases": 0.20,
    "search_and_brief_top_cases": 0.20,  # + 0.50 per briefed case
    "lookup_case_provisions": 0.05,      # per distinct section
    "get_order_ai_analysis": 2.50,
    "get_order_markdown": 1.75,
}

PROVISION_RE = re.compile(r"\b\d{4}/\d+\|(?:s|a|r)\|[0-9A-Za-z]+")


class McpError(RuntimeError):
    """A JSON-RPC or tool error returned by the MCP server."""


def _parse_body(text: str, content_type: str) -> dict[str, Any]:
    """MCP Streamable HTTP replies as SSE or plain JSON; accept both."""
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
        raise McpError(f"unparseable MCP response: {text[:300]}") from exc


class EcourtsMCP:
    """Minimal MCP Streamable HTTP client: initialize, list tools, call tools."""

    def __init__(self, token: str, url: str = MCP_URL, timeout: int = TOOL_TIMEOUT) -> None:
        self.url = url
        self.timeout = timeout
        self.banner = ""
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
            detail = exc.read().decode("utf-8", "replace")[:500]
            hint = ""
            if exc.code == 401:
                hint = " — check ECOURTS_MCP_TOKEN (an eci_live_... key)"
            elif "INSUFFICIENT_CREDITS" in detail:
                hint = " — call buy_credits or top up at ecourtsindia.com"
            raise McpError(f"HTTP {exc.code}{hint}: {detail}") from exc
        if notify or not raw.strip():
            return {}
        payload = _parse_body(raw, content_type)
        if "error" in payload:
            raise McpError(json.dumps(payload["error"])[:800])
        return payload

    def initialize(self) -> str:
        result = self._post(
            {
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "aigal-similar-case-demo", "version": "0.1.0"},
                },
            }
        )["result"]
        # The initialized notification has no id and expects no answer.
        self._post({"method": "notifications/initialized"}, notify=True)
        self.banner = f"{result['serverInfo']['name']} v{result['serverInfo']['version']}"
        return self.banner

    def list_tools(self) -> list[dict[str, Any]]:
        return self._post({"method": "tools/list"})["result"]["tools"]

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        result = self._post(
            {"method": "tools/call", "params": {"name": name, "arguments": arguments or {}}}
        )["result"]
        text = "\n".join(
            block.get("text", "") for block in result.get("content", []) if block.get("type") == "text"
        )
        if result.get("isError"):
            raise McpError(text[:800] or f"{name} failed")
        return text


def split_raw(text: str) -> tuple[str, dict[str, Any] | None]:
    """Separate the human-readable summary from the trailing <raw_json> payload."""
    match = re.search(r"<raw_json>\s*(.*?)\s*</raw_json>", text, re.S)
    if not match:
        return text.strip(), None
    try:
        raw = json.loads(match.group(1))
    except json.JSONDecodeError:
        raw = None
    return text[: match.start()].strip(), raw


def find_provisions(*payloads: Any) -> list[str]:
    """Pull provision paths (e.g. '1881/26|s|138') out of any response shape.

    Some tools emit the path as text; case records carry structured entries
    instead: ``{"actKey": "1881/26", "unit": "s", "number": "138"}``.
    """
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

    for payload in payloads:
        walk(payload)
    blob = json.dumps(payloads, ensure_ascii=False, default=str)
    found.update(PROVISION_RE.findall(blob))
    return sorted(found)


def estimate(tools: list[str]) -> float:
    return sum(COSTS.get(tool, 0.0) for tool in tools)


def confirm(tools: list[str], assume_yes: bool) -> bool:
    base = estimate(tools)
    print(f"\nPaid calls: {', '.join(tools)}")
    print(f"Estimated cost: Rs {base:.2f} base / Rs {base * 3:.2f} Pay-As-You-Go")
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print("Non-interactive shell: re-run with --yes to allow the spend.")
        return False
    return input("Continue? [y/N] ").strip().lower() in {"y", "yes"}


def build_search_args(args: argparse.Namespace, provisions: list[str]) -> dict[str, Any]:
    search: dict[str, Any] = {
        "pageSize": args.limit,
        "page": 1,
        "facets": "courtLevel,decisionYear",
        "fields": (
            "cnr,caseType,courtCode,courtName,decisionDate,judges,"
            "petitioners,respondents,orderCount"
        ),
    }
    if args.query:
        search["query"] = args.query
    if provisions:
        search["provisionPaths"] = ",".join(provisions)
    if args.court_level:
        search["courtLevels"] = args.court_level
    if args.case_type:
        search["caseTypes"] = args.case_type
    if args.since:
        search["decisionDateFrom"] = args.since
    if args.until:
        search["decisionDateTo"] = args.until
    if args.judgments_only:
        search["hasJudgments"] = True
        search["sortBy"] = "decisionDate"
        search["sortOrder"] = "desc"
    else:
        search["sortBy"] = "score"
    return search


def print_cases(raw: dict[str, Any] | None) -> None:
    rows = ((raw or {}).get("data") or {}).get("results") or []
    if not rows:
        print("(no rows in the response payload)")
        return
    print(f"\n{'CNR':<18} {'Decided':<12} {'Court':<10} {'Case type':<12} Parties")
    for row in rows:
        parties = f"{', '.join(row.get('petitioners') or [])} v {', '.join(row.get('respondents') or [])}"
        print(
            f"{row.get('cnr', ''):<18} {row.get('decisionDate') or '-':<12} "
            f"{row.get('courtCode', ''):<10} {row.get('caseType', ''):<12} {parties[:70]}"
        )


def cmd_tools(client: EcourtsMCP) -> int:
    tools = client.list_tools()
    print(f"{len(tools)} tools\n")
    for tool in tools:
        first_line = (tool.get("description") or "").splitlines()[0]
        print(f"  {tool['name']:<32} {first_line[:100]}")
    return 0


def cmd_brief(client: EcourtsMCP, args: argparse.Namespace) -> int:
    if not args.dry_run and not confirm(["get_case_brief"], args.yes):
        return 1
    if args.dry_run:
        print(json.dumps({"tool": "get_case_brief", "arguments": {"cnr": args.cnr}}, indent=2))
        return 0
    text = client.call("get_case_brief", {"cnr": args.cnr})
    human, raw = split_raw(text)
    print(human)
    provisions = find_provisions(raw)
    if provisions:
        print(f"\nProvision paths on the record: {', '.join(provisions)}")
    return 0


def cmd_search(client: EcourtsMCP, args: argparse.Namespace) -> int:
    provisions = [p.strip() for p in (args.provision or []) if p.strip()]
    search = build_search_args(args, provisions)
    if args.dry_run:
        print(json.dumps({"tool": "search_cases", "arguments": search}, indent=2))
        return 0
    if not confirm(["search_cases"], args.yes):
        return 1
    human, raw = split_raw(client.call("search_cases", search))
    print(human)
    print_cases(raw)
    return 0


def cmd_similar(client: EcourtsMCP, args: argparse.Namespace) -> int:
    provisions = [p.strip() for p in (args.provision or []) if p.strip()]
    planned = [] if args.no_anchor else ["get_case_brief"]
    planned.append("search_cases")
    search = None

    if args.dry_run:
        if not args.no_anchor:
            print(json.dumps({"tool": "get_case_brief", "arguments": {"cnr": args.cnr}}, indent=2))
        print(json.dumps({"tool": "search_cases", "arguments": build_search_args(args, provisions)}, indent=2))
        return 0

    if not confirm(planned, args.yes):
        return 1

    if not args.no_anchor:
        print(f"\nAnchor case {args.cnr}")
        text = client.call("get_case_brief", {"cnr": args.cnr})
        human, raw = split_raw(text)
        print(human[:2000])
        discovered = find_provisions(raw)
        if discovered:
            print(f"\nCitations on the anchor record: {', '.join(discovered)}")
            provisions = sorted(set(provisions + discovered))

    if not provisions and not args.query:
        print("\nNo statutes found on the anchor and no --query given; nothing to match on.")
        return 1

    search = build_search_args(args, provisions)
    print(f"\nSearching with: {json.dumps(search, ensure_ascii=False)}")
    human, raw = split_raw(client.call("search_cases", search))
    print(human)
    print_cases(raw)

    total = ((raw or {}).get("data") or {}).get("totalHits")
    if total is not None:
        print(f"\nTotal comparable cases: {total}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Drive the eCourtsIndia MCP server for the Similar Case Agent.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("tools", help="list server tools (free)")

    brief = sub.add_parser("brief", help="brief one case by CNR (paid)")
    brief.add_argument("--cnr", required=True, help="16-character CNR")
    brief.add_argument("--dry-run", action="store_true")
    brief.add_argument("--yes", action="store_true", help="skip the cost prompt")

    search = sub.add_parser("search", help="search cases (paid)")
    search.add_argument("--provision", action="append", help="provisionPath, e.g. '1881/26|s|138'")
    search.add_argument("--query", help="full-text query over metadata and order text")
    search.add_argument("--court-level", default="", help="SC, HC, DC or TRIBUNAL (comma-separated)")
    search.add_argument("--case-type", default="", help="caseType codes, e.g. CRL_A,WP_C (lookup_enum)")
    search.add_argument("--since", help="decisionDateFrom, YYYY-MM-DD")
    search.add_argument("--until", help="decisionDateTo, YYYY-MM-DD")
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("--include-pending", dest="judgments_only", action="store_false")
    search.add_argument("--dry-run", action="store_true")
    search.add_argument("--yes", action="store_true")

    similar = sub.add_parser("similar", help="anchor a CNR, then find cases on the same law (paid)")
    similar.add_argument("--cnr", help="anchor CNR; omit with --no-anchor")
    similar.add_argument("--no-anchor", action="store_true", help="skip the brief, use --provision/--query only")
    similar.add_argument("--provision", action="append", help="extra provisionPath(s) to add")
    similar.add_argument("--query", help="extra full-text query")
    similar.add_argument("--court-level", default="HC", help="SC, HC, DC or TRIBUNAL (default HC)")
    similar.add_argument("--case-type", default="", help="caseType codes, e.g. CRL_A,WP_C (lookup_enum)")
    similar.add_argument("--since", help="decisionDateFrom, YYYY-MM-DD")
    similar.add_argument("--until", help="decisionDateTo, YYYY-MM-DD")
    similar.add_argument("--limit", type=int, default=5)
    similar.add_argument("--include-pending", dest="judgments_only", action="store_false")
    similar.add_argument("--dry-run", action="store_true")
    similar.add_argument("--yes", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    # Tool descriptions contain emoji; keep legacy Windows consoles from crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = build_parser()
    args = parser.parse_args(argv)

    token = os.environ.get("ECOURTS_MCP_TOKEN", "").strip()
    if not token:
        parser.error("set ECOURTS_MCP_TOKEN to an eci_live_... Partner API key")

    with _Client(token) as client:
        print(f"Connected to {client.banner}\n")
        if args.command == "tools":
            return cmd_tools(client)
        if args.command == "brief":
            return cmd_brief(client, args)
        if args.command == "search":
            return cmd_search(client, args)
        if args.command == "similar":
            if not args.no_anchor and not args.cnr:
                parser.error("--cnr is required unless --no-anchor is set")
            return cmd_similar(client, args)
    return 2


class _Client:
    """Context manager that performs the MCP handshake on entry."""

    def __init__(self, token: str) -> None:
        self._inner = EcourtsMCP(token)

    def __enter__(self) -> EcourtsMCP:
        self._inner.initialize()
        return self._inner

    def __exit__(self, *exc: object) -> None:
        return None


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except McpError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
