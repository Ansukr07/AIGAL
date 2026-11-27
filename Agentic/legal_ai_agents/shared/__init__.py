"""Shared infrastructure (spec section 6): Source Provider and LLM plumbing.

These components serve both the lawyer side and the future user side; per the
spec the Source Provider is the only way any agent touches legal sources.
"""

from .llm_support import llm_call, llm_json
from .source_provider import (
    RetrievedChunk,
    Source,
    SourceProvider,
    SpanMatch,
    set_default_provider,
    tools,
)
from .matter_store import MatterDocument, MatterHit, MatterRAGContext, MatterStore

__all__ = [
    "RetrievedChunk",
    "Source",
    "SourceProvider",
    "MatterDocument",
    "MatterHit",
    "MatterRAGContext",
    "MatterStore",
    "SpanMatch",
    "llm_call",
    "llm_json",
    "set_default_provider",
    "tools",
]
