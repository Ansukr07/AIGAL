"""Shared CrewAI construction and safe parsing helpers."""

from __future__ import annotations

import json
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

try:
    from json_repair import repair_json
except ImportError:  # pragma: no cover - json-repair is a project dependency
    repair_json = None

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
            # Tasks configured with CrewAI's output_json expose their parsed
            # object as json_dict rather than pydantic.
            structured = getattr(output, "json_dict", None)
        if structured is None:
            # Some OpenAI-compatible providers reject CrewAI's forced native
            # response-model tool call. Parse the final task's JSON text after
            # its normal tool loop, then validate it against the output model.
            raw = getattr(output, "raw", None)
            if isinstance(raw, str):
                try:
                    structured = json.loads(raw)
                except json.JSONDecodeError:
                    if repair_json is not None:
                        try:
                            structured = json.loads(repair_json(raw))
                        except Exception:  # noqa: BLE001 - validation below remains strict
                            structured = None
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
