"""Lawyer Approval Gate (spec 6.5): human-in-the-loop LangGraph node.

Pauses the graph with ``interrupt()`` on every Drafting/Strategy output (and
research memos when configured). The lawyer approves, edits, or rejects; an
audit record captures AI-generated vs lawyer-reviewed content. Nothing is ever
auto-filed or auto-sent.

Requires a checkpointer on the compiled graph: ``interrupt()`` needs one to
persist the pause. Resume the graph with::

    graph.invoke(Command(resume={"status": "approved", "by": "..."}), config)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..state import LawyerState

__all__ = ["ApprovalGate", "VALID_DECISIONS"]

VALID_DECISIONS = {"approved", "edited", "rejected"}


class ApprovalGate:
    """Callable LangGraph node: pause for the lawyer, then record the verdict."""

    def __init__(self, *, audit_log=None) -> None:
        self.audit_log = audit_log  # optional callable(dict) -> None

    def __call__(self, state: LawyerState) -> dict[str, Any]:
        from langgraph.types import interrupt

        decision = interrupt(
            {
                "cited_outcome": state.get("cited_outcome", {}),
                "compliance": state.get("compliance", {}),
                "confidence": state.get("confidence", 0.0),
                "flags": state.get("flags", []),
                "worker": state.get("worker"),
            }
        )
        if isinstance(decision, str):
            decision = {"status": decision}
        status = str(decision.get("status", "")).strip().lower()
        if status not in VALID_DECISIONS:
            status = "rejected"

        record = {
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": status,
            "by": str(decision.get("by", "lawyer")),
            "note": str(decision.get("note", "")),
            "worker": state.get("worker"),
            "ai_generated": True,
        }
        if self.audit_log is not None:
            self.audit_log(record)

        approval = {
            "status": status,
            "by": record["by"],
            "at": record["at"],
        }
        patch: dict[str, Any] = {"approval": approval, "audit": [record]}
        if status == "rejected":
            patch["error"] = "rejected_by_lawyer"
        return patch
