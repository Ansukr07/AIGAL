"""The four-role Drafting Agent CrewAI team."""

from __future__ import annotations

from typing import Any

from crewai import Agent, Crew, Process, Task

from ..base import BaseLawyerCrew
from ..models import DraftingOutput
from ..tool_contracts import DRAFTING_TOOLS, named_tools


class DraftingCrew(BaseLawyerCrew[Any, DraftingOutput]):
    output_model = DraftingOutput

    def crew(self) -> Crew:
        tools = named_tools(self.tools, DRAFTING_TOOLS)

        # Stage 1: normalizes provided facts and explicitly retains information gaps.
        intake = Agent(
            role="Legal Fact Intake Specialist",
            goal="Convert facts and documents into a structured, gap-aware fact record.",
            backstory="Preserve uncertainty; never fabricate dates or documents.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"extract_facts", "ocr_parse_doc"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 2: maps only established facts to possible legal claims and elements.
        mapper = Agent(
            role="Cause of Action Mapper",
            goal="Map established facts to possible provisions and claims.",
            backstory="Ground each mapping in Source Provider statute text and expose missing elements.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"hybrid_search", "get_statute"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 3: creates a reviewable draft; it can never file or send a document.
        drafter = Agent(
            role="Legal Drafter",
            goal="Prepare a lawyer-reviewable document from accepted facts and law.",
            backstory="Use approved templates, preserve bracketed unknowns, and never file or send anything.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"template_store", "get_statute"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Stage 4: removes or flags claims that do not have registry-backed support.
        citer = Agent(
            role="Registry-backed Citation Inserter",
            goal="Attach only retrievable registry-backed citations to a draft.",
            backstory="Never create citations; unsupported assertions are flagged or removed.",
            llm=self.llm,
            tools=[t for t in tools if t.name in {"hybrid_search", "get_case"}],
            max_iter=2,
            max_execution_time=600,
            allow_delegation=False,
            verbose=self.verbose,
        )

        # Each task receives the prior team's output as controlled CrewAI context.
        facts = Task(
            description=(
                "Prepare a fact record for a {doc_type} in {jurisdiction} from the supplied facts: {facts}. "
                "Matter evidence retrieved for these facts (when present):\n{matter_context}\n\n"
                "Treat matter documents as evidence, preserve uncertainty, identify missing material facts, "
                "and do not treat them as legal authority."
            ),
            expected_output="Fact chronology, parties, documents, and unknowns.",
            agent=intake,
        )
        causes = Task(
            description="Map facts to causes of action, elements, statutes, and limitation assumptions. Preserve source IDs and spans.",
            expected_output="Claim map with source-backed legal elements and gaps.",
            agent=mapper,
            context=[facts],
        )
        draft = Task(
            description="Draft the requested {doc_type}. Use established facts, unknown placeholders, and the claim map. Do not represent it as filed, served, or approved.",
            expected_output="Lawyer-reviewable draft and limitation analysis.",
            agent=drafter,
            context=[facts, causes],
        )
        cited = Task(
            description="Return the draft with only registry-backed claims. Each claim requires source_id and exact span. Omit unsupported assertions and list limitation dates with assumptions.",
            expected_output="A structured DraftingOutput JSON object.",
            agent=citer,
            context=[facts, causes, draft],
            output_pydantic=DraftingOutput,
        )
        return Crew(
            agents=[intake, mapper, drafter, citer],
            tasks=[facts, causes, draft, cited],
            process=Process.sequential,
            memory=False,
            cache=False,
            verbose=self.verbose,
        )
