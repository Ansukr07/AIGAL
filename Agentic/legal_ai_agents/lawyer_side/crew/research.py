"""The four-role Research Agent CrewAI team."""

from __future__ import annotations

from typing import Any

from crewai import Agent, Crew, Process, Task

from ..base import BaseLawyerCrew
from ..models import ResearchOutput
from ..tool_contracts import RESEARCH_TOOLS, named_tools


class ResearchCrew(BaseLawyerCrew[Any, ResearchOutput]):
    output_model = ResearchOutput

    def crew(self) -> Crew:
        tools = named_tools(self.tools, RESEARCH_TOOLS)

        # Stage 1: converts a broad lawyer query into explicit research issues.
        decomposer = Agent(
            role="Legal Query Decomposer",
            goal="Turn the lawyer's question into precise, jurisdiction-aware research issues.",
            backstory="Identify issues, provisions, court scope, and assumptions without answering from memory.",
            llm=self.llm,
            tools=[t for t in tools if t.name == "decompose_query"],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 2: anchors the research in current statute text before precedent.
        statutes = Agent(
            role="Indian Statute Retriever",
            goal="Ground every issue in current, authoritative statute text before case law.",
            backstory="Use only Source Provider tools and retain source IDs and exact passages.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"get_statute", "hybrid_search"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 3: finds and explains the most relevant judicial authorities.
        cases = Agent(
            role="Indian Case Law Retriever",
            goal="Find jurisdiction-weighted, relevant precedent and its holding.",
            backstory="Use only the KB; never invent or cite a case from model memory.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"hybrid_search", "get_case", "summarize_case"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 4: consolidates only source-backed material into the final handoff.
        synth = Agent(
            role="Legal Memo Synthesizer",
            goal="Produce a useful, tightly sourced research memo for a lawyer.",
            backstory="Every proposition retains a Source Provider source_id and exact span. State uncertainty rather than fill gaps.",
            llm=self.llm,
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Tasks run in the same order as the roles above; each passes its work onward.
        plan = Task(
            description=(
                "Research question: '{query}' for {jurisdiction} in {domain}. "
                "Matter evidence retrieved for this question (when present):\n{matter_context}\n\n"
                "Use matter documents only as evidence about this client, never as legal authority. "
                "Identify sub-issues, statute sections, jurisdiction, and uncertainty."
            ),
            expected_output="Structured research plan with sub-issues and search terms.",
            agent=decomposer,
        )
        law = Task(
            description="Using the plan, retrieve governing statute text first. Preserve source_id and exact spans.",
            expected_output="Relevant provisions with source IDs, spans, applicability, and version caveats.",
            agent=statutes,
            context=[plan],
        )
        precedent = Task(
            description="Retrieve and summarize binding or persuasive cases. Preserve source IDs and holding spans.",
            expected_output="Ranked precedent with court, outcome, holding, source ID, and exact supporting span.",
            agent=cases,
            context=[plan, law],
        )
        memo = Task(
            description="Write a memo: issue, law, precedent, analysis, caveats. Return only claims backed by supplied source_id and exact span; omit unsupported claims.",
            expected_output="A structured ResearchOutput JSON object.",
            agent=synth,
            context=[plan, law, precedent],
            output_pydantic=ResearchOutput,
        )
        return Crew(
            agents=[decomposer, statutes, cases, synth],
            tasks=[plan, law, precedent, memo],
            process=Process.sequential,
            memory=False,
            cache=False,
            verbose=self.verbose,
        )
