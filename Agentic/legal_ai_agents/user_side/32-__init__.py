"""User-side agents: Intent Router, Clarification, Guidance and Matchmaking.

All four run deterministically (no LLM, no network). Retrieval is optional and uses any object
with ``hybrid_search`` such as ``SourceProvider``. ``handle_message`` chains them.
"""
from __future__ import annotations

from typing import Any

from .clarification import Clarification, clarify
from .guidance import Guidance, guide
from .intent import RoutedIntent, route, suggest_topic
from .matchmaking import LawyerProfile, Match, match

__all__ = ["Clarification", "Guidance", "LawyerProfile", "Match", "RoutedIntent", "clarify", "guide",
           "handle_message", "match", "route", "suggest_topic"]


def handle_message(text: str, provider: Any = None, profiles: list[LawyerProfile] | None = None,
                   city: str = "") -> dict[str, Any]:
    """Route a message, then clarify, guide or match. Returns a plain dict for the API/UI."""
    routed = route(text)
    out: dict[str, Any] = {"intent": routed.intent, "topic": routed.topic, "confidence": routed.confidence}
    if routed.intent == "clarify":
        c = clarify(text, routed.topic)
        out["questions"] = c.questions or ["Can you tell me more about what happened?"]
        return out
    if routed.intent == "find_lawyer":
        out["matches"] = match(routed.topic, profiles or [], city)
        return out
    c = clarify(text, routed.topic)
    if c.needs_clarification:
        out["questions"] = c.questions
    g = guide(text, routed.topic, provider)
    out["guidance"] = g
    return out
