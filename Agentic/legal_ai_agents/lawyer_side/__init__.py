"""Lawyer-side agents (spec sections 3-4): CrewAI crews + LangGraph pipeline.

CrewAI for role-teams (Research, Drafting, Strategy); LangGraph for control
flow, gates, loops, and the human approval pause. The shared Source Provider
lives in ``legal_ai_agents.shared``.
"""

from .base import BaseLawyerCrew
from .models import (
    Claim,
    DraftingInput,
    DraftingOutput,
    ResearchInput,
    ResearchOutput,
    StrategyInput,
    StrategyOutput,
)

__all__ = [
    "BaseLawyerCrew",
    "Claim",
    "DraftingCrew",
    "DraftingInput",
    "DraftingOutput",
    "ResearchCrew",
    "ResearchInput",
    "ResearchOutput",
    "StrategyCrew",
    "StrategyInput",
    "StrategyOutput",
    "lawyer_llm",
]


def __getattr__(name: str):
    """Keep crews importable in environments that have not installed CrewAI yet."""
    if name == "ResearchCrew":
        from .crew.research import ResearchCrew

        return ResearchCrew
    if name == "DraftingCrew":
        from .crew.drafting import DraftingCrew

        return DraftingCrew
    if name == "StrategyCrew":
        from .crew.strategy import StrategyCrew

        return StrategyCrew
    if name == "lawyer_llm":
        from .settings import lawyer_llm

        return lawyer_llm
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
