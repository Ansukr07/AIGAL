"""Legal AI agents, segregated by side (spec sections 4-6).

- ``legal_ai_agents.lawyer_side`` — crews, pipeline nodes, graph builder.
- ``legal_ai_agents.user_side`` — Intent Router, Clarification, Guidance and Matchmaking agents (deterministic first pass).
- ``legal_ai_agents.shared`` — Source Provider and LLM plumbing.

The lazy aliases below keep the historical flat imports working
(e.g. ``from legal_ai_agents import ResearchCrew``).
"""

from .lawyer_side.models import (
    Claim,
    DraftingInput,
    DraftingOutput,
    ResearchInput,
    ResearchOutput,
    StrategyInput,
    StrategyOutput,
)

__all__ = [
    "ApprovalGate",
    "CitationProvider",
    "Claim",
    "ComplianceAgent",
    "DraftingCrew",
    "DraftingInput",
    "DraftingOutput",
    "LawyerState",
    "ResearchCrew",
    "ResearchInput",
    "ResearchOutput",
    "SimilarCaseAgent",
    "SourceProvider",
    "StrategyCrew",
    "StrategyInput",
    "StrategyOutput",
    "VerificationAgent",
    "build_lawyer_graph",
    "lawyer_llm",
    "run_worker",
    "set_default_provider",
]


def __getattr__(name: str):
    """Lazy imports so CrewAI/LangGraph stay optional until actually used."""
    if name in ("ResearchCrew", "DraftingCrew", "StrategyCrew", "lawyer_llm"):
        import importlib

        return getattr(importlib.import_module(".lawyer_side", __name__), name)
    if name in ("SourceProvider", "set_default_provider"):
        from .shared.source_provider import SourceProvider, set_default_provider

        return SourceProvider if name == "SourceProvider" else set_default_provider
    if name in (
        "LawyerState", "build_lawyer_graph", "run_worker",
        "VerificationAgent", "CitationProvider", "ComplianceAgent",
        "ApprovalGate", "SimilarCaseAgent",
    ):
        from .lawyer_side import graph as graph_pkg

        mapping = {
            "LawyerState": graph_pkg.LawyerState,
            "build_lawyer_graph": graph_pkg.build_lawyer_graph,
            "run_worker": graph_pkg.run_worker,
        }
        if name in mapping:
            return mapping[name]
        from .lawyer_side.graph import nodes

        return getattr(nodes, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

