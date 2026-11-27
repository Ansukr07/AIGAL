"""Tests for the Source Provider: ingestion, search, resolver, span fetcher."""

from __future__ import annotations

import pytest

from legal_ai_agents.shared.source_provider import (
    EMBEDDING_MODEL,
    SourceProvider,
    normalize_text,
    tools,
)


STATUTE_TEXT = """The Payment of Wages Act, 1936

Section 5. Time and mode of payment of wages.
Every employer shall be responsible for payment of all wages to persons
employed by him. Wages shall be paid before the fees expire.

Section 7. Deductions permissible.
Deductions from wages may be made only in accordance with this Act.
"""


CASE_TEXT = """State of Rajasthan v. Vidhyadhar, 2008 (4) SCC 412

The plaintiff failed to step into the witness box and did not prove execution
of the document. The court held that a party must enter the witness box to
prove its case; mere filing of documents does not discharge the burden of
proof. The decree was set aside.
"""

CASE_TEXT_2 = """Maneka Gandhi v. Union of India, AIR 1978 SC 597

Procedure established by law must be just, fair and reasonable. Articles 14,
19 and 21 are not mutually exclusive and form a golden triangle.
"""


@pytest.fixture()
def kb() -> SourceProvider:
    provider = SourceProvider()
    provider.ingest_source(
        kind="statute",
        title="The Payment of Wages Act, 1936",
        text=STATUTE_TEXT,
        jurisdiction="India",
        domain="labour",
        version="original",
        year=1936,
    )
    provider.ingest_source(
        kind="case",
        title="State of Rajasthan v. Vidhyadhar",
        text=CASE_TEXT,
        citation="2008 (4) SCC 412",
        court="SC",
        year=2008,
        jurisdiction="SC",
        domain="civil_procedure",
        url="https://example.org/vidhyadhar",
    )
    provider.ingest_source(
        kind="case",
        title="Maneka Gandhi v. Union of India",
        text=CASE_TEXT_2,
        citation="AIR 1978 SC 597",
        court="SC",
        year=1978,
        jurisdiction="SC",
        domain="constitutional",
    )
    return provider


def test_ingest_is_idempotent_with_stable_ids(kb: SourceProvider) -> None:
    first = kb.get_source("State of Rajasthan v. Vidhyadhar")
    assert first is not None
    before = first.source_id
    again = kb.ingest_source(
        kind="case", title="State of Rajasthan v. Vidhyadhar", text=CASE_TEXT
    )
    assert again == before
    assert kb.count() == 3


def test_remove_source_versions_drops_superseded_ingest(kb: SourceProvider) -> None:
    path = "knowledge_base/01_legislation/demo_act.pdf"
    old = kb.ingest_source(
        kind="statute",
        title="Demo Act",
        text="Section 1. Old text.",
        provenance={"path": path},
    )
    new = kb.ingest_source(
        kind="statute",
        title="Demo Act",
        text="Section 1. New text.",
        provenance={"path": path},
    )
    assert old != new, "a changed text hash must mint a new source ID"

    removed = kb.remove_source_versions(path, keep=new)

    assert removed == [old]
    assert kb.get_source(old) is None
    assert kb.get_source(new) is not None


def test_ingest_tree_replaces_changed_file(tmp_path) -> None:
    from legal_ai_agents.shared.ingest_kb import ingest_tree

    root = tmp_path / "kb"
    registry = root / "00_governance" / "source_registry"
    registry.mkdir(parents=True)
    (registry / "resource_manifest.csv").write_text(
        "path,id,name,status,authority,url\n"
        "01_legislation/demo_act.txt,demo-1,Demo Act,local,test-publisher,\n",
        encoding="utf-8",
    )
    doc = root / "01_legislation" / "demo_act.txt"
    doc.parent.mkdir(parents=True)
    doc.write_text("Section 1. The first version of the rule.", encoding="utf-8")

    db = tmp_path / "kb.sqlite3"
    first = ingest_tree(root, db, enable_vectors=False)
    assert first["source_count"] == 1
    old_id = next(r["source_id"] for r in first["results"] if r["status"] == "ingested")

    doc.write_text("Section 1. The second, amended version of the rule.", encoding="utf-8")
    second = ingest_tree(root, db, enable_vectors=False)

    assert second["source_count"] == 1, "superseded version must not linger in the registry"
    new_id = next(r["source_id"] for r in second["results"] if r["status"] == "ingested")
    assert new_id != old_id
    assert second["results"][0]["removed_versions"] == [old_id]

    kb = SourceProvider(db, enable_vectors=False)
    try:
        assert kb.get_source(old_id) is None
        assert kb.get_source(new_id) is not None
    finally:
        kb.close()


class _HashEmbeddingFunction:
    """Deterministic stand-in so tests do not download the ONNX model."""

    def __call__(self, input):
        return [[float(len(text) % 7), 1.0, 0.5] for text in input]


def test_ingest_embeds_every_chunk_into_chroma(tmp_path) -> None:
    provider = SourceProvider(
        vector_store_path=tmp_path / "chroma",
        embedding_function=_HashEmbeddingFunction(),
    )
    try:
        provider.ingest_source(
            kind="statute", title="Embedding Demo Act", text=STATUTE_TEXT
        )
        assert provider.embedding_model == EMBEDDING_MODEL
        assert provider._vector_collection is not None
        assert provider._vector_collection.count() == 3

        # Re-ingesting identical text must not duplicate vectors.
        provider.ingest_source(
            kind="statute", title="Embedding Demo Act", text=STATUTE_TEXT
        )
        assert provider._vector_collection.count() == 3
    finally:
        provider.close()


def test_hybrid_search_ranks_relevant_content_first(kb: SourceProvider) -> None:
    hits = kb.hybrid_search("burden of proof witness box")
    assert hits, "expected hits from ingested case"
    assert hits[0].source_id.startswith("SRC-CASE-")
    assert "witness box" in normalize_text(hits[0].text)


def test_hybrid_search_filters_by_kind(kb: SourceProvider) -> None:
    hits = kb.hybrid_search("wages deductions", kind="statute")
    assert hits
    assert all(hit.source_id.startswith("SRC-STA-") for hit in hits)


def test_search_empty_kb_or_no_hit_returns_empty_not_guessed(
    kb: SourceProvider,
) -> None:
    assert kb.hybrid_search("quantum entanglement trademark") == []


def test_resolve_citation_exact_and_containment(kb: SourceProvider) -> None:
    resolved = kb.resolve_citation("AIR 1978 SC 597")
    assert resolved is not None
    source = kb.get_source(resolved)
    assert source is not None and "Maneka" in source.title
    assert kb.resolve_citation("2008 (4) SCC 412") is not None
    assert kb.resolve_citation("fictional citation 2099 XYZ 1") is None


def test_get_span_exact_passage(kb: SourceProvider) -> None:
    source = kb.get_source("State of Rajasthan v. Vidhyadhar")
    assert source is not None
    span = "a party must enter the witness box to prove its case"
    match = kb.get_span(source.source_id, span)
    assert match is not None
    assert normalize_text(match.span) == normalize_text(span)


def test_get_source_tolerates_typographic_hyphens_in_source_id(
    kb: SourceProvider,
) -> None:
    """LLMs rewrite SRC-STA-… with non-breaking hyphens; it must still resolve."""
    source = kb.get_source("The Payment of Wages Act, 1936")
    assert source is not None
    typographic = source.source_id.replace("-", "\u2011")
    assert typographic != source.source_id
    assert kb.get_source(typographic) is not None
    assert kb.get_span(typographic, "s. 7") is not None


def test_get_span_section_pinpoint(kb: SourceProvider) -> None:
    source = kb.get_source("The Payment of Wages Act, 1936")
    assert source is not None
    match = kb.get_span(source.source_id, "s. 7")
    assert match is not None
    assert "Deductions" in match.span
    assert match.pinpoint == "7"
    # a section that does not exist must fail closed
    assert kb.get_span(source.source_id, "s. 999") is None


def test_rules_lookup_starts_empty(kb: SourceProvider) -> None:
    assert kb.rules_lookup() == []
    kb.ingest_source(kind="rules", title="BCI Rules, Part VI", text="Advocates duty ...")
    assert len(kb.rules_lookup()) == 1


def test_tools_surface_matches_tool_contracts(kb: SourceProvider) -> None:
    from legal_ai_agents.lawyer_side.tool_contracts import (
        DRAFTING_TOOLS,
        RESEARCH_TOOLS,
        STRATEGY_TOOLS,
    )

    crew_tools = tools(kb, llm=None)
    names = {tool.name for tool in crew_tools}
    assert RESEARCH_TOOLS <= names
    assert DRAFTING_TOOLS <= names
    assert STRATEGY_TOOLS <= names
