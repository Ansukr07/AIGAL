"""The four-role Strategy Agent CrewAI team."""

from __future__ import annotations

from typing import Any

from crewai import Agent, Crew, Process, Task

from ..base import BaseLawyerCrew
from ..models import StrategyOutput
from ..tool_contracts import STRATEGY_TOOLS, named_tools


class StrategyCrew(BaseLawyerCrew[Any, StrategyOutput]):
    output_model = StrategyOutput

    def crew(self) -> Crew:
        tools = named_tools(self.tools, STRATEGY_TOOLS)

        # Stage 1: creates a source-grounded theory from the facts and optional memo.
        theorist = Agent(
            role="Case Theorist",
            goal="Build a defensible case theory from facts, law, and the supplied memo.",
            backstory="Distinguish evidence from inference and ground legal propositions in sources.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"hybrid_search", "get_statute"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 2: identifies proof, merits, and procedure risks before recommending action.
        risk = Agent(
            role="Procedural Risk Analyst",
            goal="Identify merits, weaknesses, proof gaps, procedural risks, and analogous outcomes.",
            backstory="Use the legal KB, not model memory, and make uncertainty explicit.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"get_case", "find_similar_cases"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 3: stress-tests the case using the strongest plausible opposing position.
        opponent = Agent(
            role="Opposing Counsel Simulator",
            goal="Develop the strongest likely counterarguments and defenses.",
            backstory="Stress-test the theory using retrieved authorities; do not claim certainty.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"hybrid_search", "get_case"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 4: presents a primary and fallback strategy for lawyer approval.
        recommend = Agent(
            role="Litigation Strategy Recommender",
            goal="Offer a primary strategy and at least one reasoned fallback for lawyer review.",
            backstory="Retain source IDs/spans and never make the final professional decision.",
            llm=self.llm,
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Sequential tasks make the flow easy to audit and preserve its evidence trail.
        theory = Task(
            description=(
                "Build a case theory from these facts in {jurisdiction}: {facts}. "
                "Use this optional research memo if present: {memo}. "
                "Matter evidence retrieved for these facts (when present):\n{matter_context}\n\n"
                "Treat retrieved matter documents as client evidence, not legal authority. "
                "Distinguish allegations, documentary evidence, and inferences. "
                "Preserve legal source IDs and exact spans."
            ),
            expected_output="Theory, legal elements, evidence needs, and assumptions.",
            agent=theorist,
        )
        risks = Task(
            description="Assess substantive and procedural risks, fact weaknesses, and similar outcomes relevant to the theory.",
            expected_output="Risk register with sourced propositions and open questions.",
            agent=risk,
            context=[theory],
        )
        counter = Task(
            description="Simulate strongest opposing arguments and how the theory can be rebutted or narrowed.",
            expected_output="Counterarguments, authorities, and response options.",
            agent=opponent,
            context=[theory, risks],
        )
        report = Task(
            description=(
                "Prepare a strategy report with case theory, strengths/weaknesses, leverage points, "
                "procedural options, primary strategy, fallback, and next steps. Every retained "
                "claim needs a real Source Provider source_id and an exact span returned by a tool. "
                "Never use placeholders such as 'user_context', invent citations, or turn user "
                "allegations into verified legal claims. If no authority supports a proposition, "
                "omit it from claims and state the gap in the report."
            ),
            expected_output=(
                "Exactly one valid JSON object matching StrategyOutput, with string "
                "strategy_report and a claims array. Do not wrap it in markdown."
            ),
            agent=recommend,
            context=[theory, risks, counter],
        )
        return Crew(
            agents=[theorist, risk, opponent, recommend],
            tasks=[theory, risks, counter, report],
            process=Process.sequential,
            memory=False,
            cache=False,
            verbose=self.verbose,
        )
