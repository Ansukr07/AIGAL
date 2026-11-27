"""Compliance/Ethics Agent (spec 4.5): LangGraph node.

Checks drafts, memos, and strategy against bar-council conduct rules **before**
the lawyer sees them. Lives outside the crews (checker != checked). Rules come
from the KB (kind='rules'); with no rules ingested the node reports honestly
that the check was skipped rather than pretending compliance.
"""

from __future__ import annotations

import json
from typing import Any

from ....shared.source_provider import SourceProvider
from ....shared.llm_support import llm_call
from ..state import LawyerState

__all__ = ["ComplianceAgent"]

_MAX_RULE_TEXT = 4000


class ComplianceAgent:
    """Callable LangGraph node: cited_outcome -> {"pass": bool, "flags": []}."""

    def __init__(self, provider: SourceProvider, llm: Any = None) -> None:
        self.provider = provider
        self.llm = llm

    def __call__(self, state: LawyerState) -> dict[str, Any]:
        rules = self.provider.rules_lookup()
        if not rules:
            return {
                "compliance": {
                    "pass": True,
                    "flags": [
                        {
                            "rule": "no_rules_registered",
                            "issue": "No bar-council conduct rules are ingested in "
                            "the KB; compliance check skipped, not passed on merit.",
                        }
                    ],
                },
                "flags": ["compliance_skipped"],
            }
        if self.llm is None:
            return {
                "compliance": {
                    "pass": True,
                    "flags": [
                        {
                            "rule": "no_llm_connected",
                            "issue": "Compliance needs an LLM to check conduct "
                            "rule-by-rule; no LLM is connected, check skipped.",
                        }
                    ],
                },
                "flags": ["compliance_skipped"],
            }

        subject = self._subject(state)
        flags: list[dict] = []
        for rule_source in rules:
            flags.extend(self._check_rule(rule_source, subject))

        return {
            "compliance": {"pass": not flags, "flags": flags},
            "flags": [f"conduct:{f['rule']}" for f in flags],
        }

    @staticmethod
    def _subject(state: LawyerState) -> str:
        cited = state.get("cited_outcome", {})
        text = cited.get("text") or ""
        if not text:
            output = state.get("worker_output", {})
            text = str(
                output.get("memo") or output.get("draft") or output.get("strategy_report") or ""
            )
        return text

    def _check_rule(self, rule_source: Any, subject: str) -> list[dict]:
        try:
            answer = llm_call(
                self.llm,
                "You audit Indian legal work products against bar-council "
                "conduct rules. If the work violates the rule, reply exactly "
                "'VIOLATION: <issue>'. Otherwise reply exactly 'COMPLIANT'.",
                f"Rule ({rule_source.title}):\n\"\"\"{rule_source.text[:_MAX_RULE_TEXT]}\"\"\"\n\n"
                f"Work product:\n\"\"\"{subject[:6000]}\"\"\"",
            )
        except Exception as error:  # noqa: BLE001 - outage is not compliance
            return [{"rule": rule_source.source_id, "issue": f"compliance check failed: {error}"}]
        verdict = answer.strip()
        if verdict.upper().startswith("VIOLATION"):
            return [{"rule": rule_source.title, "issue": verdict.split(":", 1)[-1].strip()}]
        return []
