from legal_ai_agents.lawyer_side.models import Claim, DraftingInput, ResearchInput, StrategyInput
from legal_ai_agents.lawyer_side.tool_contracts import named_tools


def test_inputs_serialize_for_crewai() -> None:
    assert ResearchInput(query="q", jurisdiction="SC", domain="civil").model_dump()["query"] == "q"
    assert DraftingInput(facts="f", doc_type="notice", jurisdiction="Delhi").doc_type == "notice"
    assert StrategyInput(facts="f", jurisdiction="SC").memo is None


def test_claim_requires_source_provenance() -> None:
    claim = Claim(id="c1", text="A proposition", source_id="case:2020:1", span="paragraph 12")
    assert claim.source_id == "case:2020:1"


def test_tool_selection_rejects_missing_source_provider_tools() -> None:
    class Tool:
        name = "get_case"

    try:
        named_tools([Tool()], frozenset({"get_case", "hybrid_search"}))
    except ValueError as error:
        assert "hybrid_search" in str(error)
    else:
        raise AssertionError("Missing Source Provider tools must fail fast")
