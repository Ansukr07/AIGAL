"""Expected Source Provider tool surface for CrewAI integration."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

RESEARCH_TOOLS = frozenset(
    {"decompose_query", "get_statute", "get_case", "get_chunk", "hybrid_search", "summarize_case"}
)
DRAFTING_TOOLS = frozenset(
    {"extract_facts", "ocr_parse_doc", "hybrid_search", "get_statute", "get_case", "get_chunk", "template_store"}
)
STRATEGY_TOOLS = frozenset(
    {"hybrid_search", "get_statute", "get_case", "get_chunk", "find_similar_cases"}
)


def named_tools(tools: Iterable[Any], allowed: frozenset[str]) -> list[Any]:
    """Return only explicitly allowed tools, failing fast on a missing dependency."""
    indexed = {tool.name: tool for tool in tools}
    missing = allowed - indexed.keys()
    if missing:
        raise ValueError(f"Missing required Source Provider tool(s): {', '.join(sorted(missing))}")
    return [indexed[name] for name in sorted(allowed)]
