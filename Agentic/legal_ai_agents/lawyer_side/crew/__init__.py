"""The three CrewAI role-teams (spec sections 4.1, 4.3, 4.4).

Each crew is stateless and wrapped as one LangGraph worker node by
``legal_ai_agents.lawyer_side.graph.builder.run_worker``.
"""

__all__ = ["DraftingCrew", "ResearchCrew", "StrategyCrew"]


def __getattr__(name: str):
    """Keep crews importable in environments that have not installed CrewAI yet."""
    if name == "ResearchCrew":
        from .research import ResearchCrew

        return ResearchCrew
    if name == "DraftingCrew":
        from .drafting import DraftingCrew

        return DraftingCrew
    if name == "StrategyCrew":
        from .strategy import StrategyCrew

        return StrategyCrew
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
