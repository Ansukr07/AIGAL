"""JSON-only contracts passed from a CrewAI worker team to LangGraph."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class Claim(BaseModel):
    """A legal proposition grounded in one exact registry-backed source span."""

    id: str = Field(description="Stable ID unique within this crew output.")
    text: str = Field(description="Narrow legal or factual proposition.")
    source_id: str = Field(description="Source Provider registry ID; never a freeform citation.")
    span: str = Field(
        description="Exact supporting passage or pinpoint returned by Source Provider."
    )


class ResearchInput(BaseModel):
    query: str
    jurisdiction: str
    domain: str
    matter_context: str | None = Field(
        default=None,
        description="Retrieved evidence excerpts from the selected matter; not legal authority.",
    )


class ResearchOutput(BaseModel):
    memo: str = Field(description="Issue, law, precedent, analysis, and caveats.")
    claims: list[Claim] = Field(default_factory=list)


class DraftingInput(BaseModel):
    facts: str
    doc_type: str
    jurisdiction: str
    reference_date: date | None = Field(
        default=None, description="Date used for limitation analysis; never assume today."
    )
    matter_context: str | None = Field(
        default=None,
        description="Retrieved evidence excerpts from the selected matter; not legal authority.",
    )


class DraftingOutput(BaseModel):
    draft: str
    claims: list[Claim] = Field(default_factory=list)
    limitation_dates: list[str] = Field(
        default_factory=list,
        description="Calculated dates with assumptions and source IDs in text.",
    )


class StrategyInput(BaseModel):
    facts: str
    jurisdiction: str
    memo: str | None = None
    matter_context: str | None = Field(
        default=None,
        description="Retrieved evidence excerpts from the selected matter; not legal authority.",
    )


class StrategyOutput(BaseModel):
    strategy_report: str = Field(
        description="Case theory, risk, primary strategy, a fallback, and next steps."
    )
    claims: list[Claim] = Field(default_factory=list)
