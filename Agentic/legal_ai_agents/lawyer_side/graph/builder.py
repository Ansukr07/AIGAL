"""LangGraph assembly for the lawyer-side pipeline (spec section 3).

::

    START ─► worker (Research|Drafting|Strategy|SimilarCase crew or node)
              │
              ▼
            verify ──fail (≤ max_loops)──► back to the same worker
              │ pass (claims may be fewer; empty ⇒ "insufficient sources")
              ▼
            cite ─► comply ─► approve (interrupt) ─► END

Crews never see the loop: on re-invocation the worker adapter passes
``failed_claims`` into the crew input and the crew re-grounds or drops them.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Callable

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from ..crew import DraftingCrew, ResearchCrew, StrategyCrew
from ..models import (
    DraftingInput,
    ResearchInput,
    StrategyInput,
)
from ...shared.source_provider import SourceProvider
from .nodes.approval import ApprovalGate
from .nodes.citations import CitationProvider
from .nodes.compliance import ComplianceAgent
from .nodes.similar_cases import SimilarCaseAgent
from .nodes.verification import VerificationAgent
from .state import LawyerState

__all__ = ["build_lawyer_graph", "run_worker"]

Worker = Callable[[LawyerState], dict[str, Any]]


# ------------------------------------------------------------- worker node


def run_worker(crew: Any, kind: str) -> Worker:
    """Wrap a BaseLawyerCrew subclass as one LangGraph worker node.

    Input is built from the shared state; failed claims from a previous
    verification round are surfaced to the crew in its input text so it can
    re-ground or drop them (the crew itself stays loop-blind).
    """
    input_builders: dict[str, Callable[[LawyerState], Any]] = {
        "research": lambda s: ResearchInput(
            query=_amend(s, str(s.get("query", ""))),
            jurisdiction=str(s.get("jurisdiction", "SC")),
            domain=str(s.get("domain", "")),
            matter_context=str(s.get("matter_context", "")),
        ),
        "drafting": lambda s: DraftingInput(
            facts=_amend(s, str(s.get("facts", ""))),
            doc_type=str(s.get("doc_type", "")),
            jurisdiction=str(s.get("jurisdiction", "SC")),
            reference_date=_parse_date(s.get("reference_date")),
            matter_context=str(s.get("matter_context", "")),
        ),
        "strategy": lambda s: StrategyInput(
            facts=_amend(s, str(s.get("facts", ""))),
            jurisdiction=str(s.get("jurisdiction", "SC")),
            memo=str((s.get("worker_output") or {}).get("memo") or "") or None,
            matter_context=str(s.get("matter_context", "")),
        ),
    }

    def node(state: LawyerState) -> dict[str, Any]:
        crew_input = input_builders[kind](state)
        output = crew.run(crew_input)
        payload = output.model_dump(mode="json")
        body_key = {
            "research": "memo",
            "drafting": "draft",
            "strategy": "strategy_report",
        }[kind]
        return {
            "worker": kind,
            "worker_output": {body_key: payload.pop(body_key), **{
                k: v for k, v in payload.items() if k != "claims"
            }},
            "claims": payload.get("claims", []),
            "retrieved": [],
        }

    return node


def _amend(state: LawyerState, text: str) -> str:
    """Tell the crew, in its own input, which claims failed verification."""
    failed = state.get("failed_claims") or []
    if not failed:
        return text
    lines = [
        f"- {c.get('text')}" for c in failed
    ]
    return (
        f"{text}\n\nThese claims failed verification and must be re-grounded "
        f"in a registry source or dropped:\n" + "\n".join(lines)
    )


def _parse_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        return date.fromisoformat(value)
    return None


# ----------------------------------------------------------------- builder


def build_lawyer_graph(
    *,
    provider: SourceProvider,
    llm: Any = None,
    drafting_llm: Any = None,
    workers: dict[str, Worker] | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    max_loops: int = 2,
    approval_required: bool = True,
    simplified_citations: bool = False,
    check_links: bool = True,
) -> Any:
    """Compile the lawyer-side LangGraph.

    ``workers`` maps intent -> worker node callable. Use :func:`run_worker` to
    wrap the CrewAI crews, and ``SimilarCaseAgent(...)`` (already callable) for
    the similar-cases node. When ``workers`` is omitted, the three crews are
    wired from ``crewai`` LLM ``llm`` and the default Source Provider tools.
    ``drafting_llm`` overrides the LLM for the Drafting crew only; it defaults
    to ``llm``.
    """
    if workers is None:
        if llm is None:
            raise ValueError("Provide llm when workers is omitted.")
        from ..tool_contracts import (
            DRAFTING_TOOLS,
            RESEARCH_TOOLS,
            STRATEGY_TOOLS,
            named_tools,
        )
        from ...shared import source_provider as sp

        drafting_llm = drafting_llm or llm
        crew_tools = sp.tools(provider, llm)
        drafting_tools = (
            crew_tools
            if drafting_llm is llm
            else sp.tools(provider, drafting_llm)
        )
        workers = {
            "research": run_worker(
                ResearchCrew(llm=llm, tools=named_tools(crew_tools, RESEARCH_TOOLS)),
                "research",
            ),
            "drafting": run_worker(
                DraftingCrew(
                    llm=drafting_llm,
                    tools=named_tools(drafting_tools, DRAFTING_TOOLS),
                ),
                "drafting",
            ),
            "strategy": run_worker(
                StrategyCrew(llm=llm, tools=named_tools(crew_tools, STRATEGY_TOOLS)),
                "strategy",
            ),
            "similar_cases": SimilarCaseAgent(provider, llm),
        }

    verification = VerificationAgent(provider, llm)
    citations = CitationProvider(
        provider, check_links=check_links, simplified=simplified_citations
    )
    compliance = ComplianceAgent(provider, llm)
    approval = ApprovalGate()

    graph = StateGraph(LawyerState)
    for name, worker in workers.items():
        graph.add_node(name, worker)
    graph.add_node("verify", verification)
    graph.add_node("cite", citations)
    graph.add_node("comply", compliance)
    graph.add_node("approve", approval)

    def entry(state: LawyerState) -> str:
        intent = str(state.get("intent") or "")
        if intent in workers:
            return intent
        raise ValueError(
            f"intent {intent!r} has no worker. Valid: {sorted(workers)}."
        )

    graph.add_conditional_edges(START, entry, list(workers))
    for name in workers:
        graph.add_edge(name, "verify")

    def after_verify(state: LawyerState) -> str:
        failed = state.get("failed_claims") or []
        worker = state.get("worker") or next(iter(workers))
        if failed and state.get("loop_count", 0) <= max_loops and worker in workers:
            return worker  # one more grounding round, same worker
        return "cite"

    graph.add_conditional_edges("verify", after_verify, [*workers, "cite"])
    graph.add_edge("cite", "comply")
    if approval_required:
        graph.add_edge("comply", "approve")
        graph.add_edge("approve", END)
    else:
        graph.add_edge("comply", END)

    if approval_required and checkpointer is None:
        # interrupt() requires a checkpointer to persist the pause; default to
        # an in-memory one so `interrupt` works out of the box.
        from langgraph.checkpoint.memory import MemorySaver

        checkpointer = MemorySaver()
    return graph.compile(checkpointer=checkpointer)
