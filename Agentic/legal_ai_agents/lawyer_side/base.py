"""Shared CrewAI construction and safe parsing helpers."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


class BaseLawyerCrew(Generic[InputT, OutputT]):
    """A stateless CrewAI wrapper designed to be called from one LangGraph node."""

    output_model: type[OutputT]

    def __init__(self, *, llm: Any, tools: list[Any], verbose: bool = False) -> None:
        self.llm, self.tools, self.verbose = llm, tools, verbose

    def run(self, inputs: InputT) -> OutputT:
        """Generate a structured response from user input and augmented context."""
        output = self.crew().kickoff(inputs=inputs.model_dump(mode="json"))
        structured = getattr(output, "pydantic", None)
        if structured is None:
            raise RuntimeError(
                "Crew did not produce structured output. Do not pass freeform text to verification."
            )
        return (
            structured
            if isinstance(structured, self.output_model)
            else self.output_model.model_validate(structured)
        )

    def crew(self) -> Any:
        raise NotImplementedError
