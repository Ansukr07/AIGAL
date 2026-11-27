"""Shared LLM plumbing for LangGraph nodes (Verification NLI, Similar Case,
Compliance). Uses the same CrewAI LLM adapter as the crews so there is exactly
one LLM factory, per spec 8 ("keep agent logic in plain functions")."""

from __future__ import annotations

import json
from typing import Any

try:  # json-repair is already pinned; it rescues near-JSON LLM output.
    from json_repair import repair_json
except ImportError:  # pragma: no cover - dependency is pinned in requirements
    repair_json = None

__all__ = ["llm_call", "llm_json"]


def llm_call(llm: Any, system: str, user: str) -> str:
    """One-shot chat call returning the raw completion string."""
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    response = llm.call(messages)
    return response if isinstance(response, str) else str(response)


def llm_json(llm: Any, system: str, user: str) -> dict[str, Any]:
    """Chat call that must produce a JSON object; raises on hopeless output so
    callers can fall back to deterministic behaviour."""
    raw = llm_call(llm, system, user)
    for attempt in (raw, _extract_first_object(raw)):
        try:
            parsed = json.loads(attempt)
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            continue
    if repair_json is not None:
        try:
            parsed = json.loads(repair_json(raw))
            if isinstance(parsed, dict):
                return parsed
        except Exception:  # noqa: BLE001 - best-effort repair
            pass
    raise ValueError("LLM did not return a JSON object.")


def _extract_first_object(raw: str) -> str:
    """Pull the outermost {...} block when the model wraps JSON in prose or
    fences."""
    start = raw.find("{")
    if start == -1:
        return raw
    depth = 0
    for i in range(start, len(raw)):
        if raw[i] == "{":
            depth += 1
        elif raw[i] == "}":
            depth -= 1
            if depth == 0:
                return raw[start : i + 1]
    return raw
