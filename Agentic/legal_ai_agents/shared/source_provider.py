"""Source Provider: the only way agents and crews touch legal sources.

Stands in for spec component 6.7. Owns:

- a SQLite source registry (stable IDs, metadata, text hash, statute version),
- section-aware ingestion and chunking of user-supplied legal material,
- a hybrid (BM25 lexical + optional dense vectors) retrieval index,
- the citation resolver and span fetcher used by the Verification Agent,
- the CrewAI tool surface expected by ``tool_contracts.py`` and
  ``demo/integrations.py``.

The checked-in knowledge_base corpus is ingested locally with file hashes and
acquisition metadata. Source review and currentness remain operator tasks.
Every retrieval method degrades to an honest "not found" instead of inventing
content.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

__all__ = [
    "EMBEDDING_MODEL",
    "RetrievedChunk",
    "Source",
    "SourceProvider",
    "SpanMatch",
    "set_default_provider",
    "tools",
]

_KIND_PREFIX = {"statute": "STA", "case": "CASE", "rules": "RULE", "template": "TPL"}

_STOPWORDS = frozenset(
    """a an and any are as at be by for from has have in into is it its of on or
    that the their there these this to under was were which with shall""".split()
)

_STATUTE_HEADING = re.compile(
    r"(?m)^\s*(?:Section\s+\d+[A-Z]*|CHAPTER\s+[IVXLC]+|ARTICLE\s+\d+[A-Z]*)\b",
    re.IGNORECASE,
)
_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")

_CHUNKER_VERSION = "legal-1200c-200w-v3-hard-page"
_MAX_CHUNK_CHARS = 1200
_MAX_CHUNK_TOKENS = 200

# Every chunk is embedded with all-MiniLM-L6-v2 before it is written to Chroma.
# Chroma's DefaultEmbeddingFunction delegates to ONNXMiniLM_L6_V2, whose model
# name is asserted against this constant when the vector store is opened.
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
_EMBEDDING_DIMENSION = 384
_VECTOR_BATCH_SIZE = 256

# Tool-boundary limits: keep what reaches an LLM small enough for tight
# input-token budgets. Full text stays in the registry for the UI and audit.
_TOOL_CHUNK_CHARS = 600
_TOOL_SECTION_LIMIT = 50
_TOOL_SEARCH_TOP_K = 6
_TOOL_SOURCE_TOP_K = 3
_TOOL_MAX_TOP_K = 20


def _kind_from_path(path: Path) -> str:
    normalized = [part.lower() for part in path.parts]
    if "03_precedent_citation" in normalized:
        return "case"
    if "01_legislation" in normalized or "06_constitutional_law" in normalized:
        return "statute"
    if "05_court_rules" in normalized or "04_legal_procedures" in normalized:
        return "rules"
    return "rules"


def _domain_from_path(path: Path) -> str | None:
    parts = [part.lower().replace(" ", "_") for part in path.parts]
    for marker in ("central_acts", "karnataka_acts", "supreme_court", "filing", "constitution"):
        if marker in parts:
            index = parts.index(marker)
            if index + 1 < len(parts) - 1:
                return parts[index + 1]
    return None


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    return dot / (norm_left * norm_right) if norm_left and norm_right else 0.0


def _split_page_blocks(text: str) -> list[tuple[int | None, str]]:
    markers = list(re.finditer(r"(?m)^\[PAGE\s+(\d+)\]\s*$", text))
    if not markers:
        return [(None, text)]
    blocks: list[tuple[int | None, str]] = []
    prelude = text[:markers[0].start()].strip()
    if prelude:
        blocks.append((None, prelude))
    for i, marker in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        body = text[marker.end():end].strip()
        if body:
            blocks.append((int(marker.group(1)), body))
    return blocks


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def path_key(path: str | Path) -> str:
    """Normalise a filesystem path for provenance comparisons.

    Windows and POSIX separators, redundant ``.`` segments and (on Windows)
    letter case all collapse to one key, so re-ingesting the same file from a
    differently-spelled path is still recognised as the same source.
    """
    return os.path.normcase(os.path.normpath(str(path)))


def normalize_text(text: str) -> str:
    """Case/punctuation-light normalisation used for matching spans and cites."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def _source_id_key(value: str) -> str:
    """Canonical key for registry IDs written with typographic separators.

    Models sometimes emit ``SRC‑STA‑…`` with a non-breaking hyphen (U+2011)
    instead of the ASCII hyphen used by the registry. Compare on alphanumerics
    only so the ID still resolves, while never matching a different ID.
    """
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", normalize_text(text))
    return [t for t in tokens if t not in _STOPWORDS and (len(t) > 1 or t.isdigit())]


@dataclass(frozen=True)
class Source:
    """One registry entry: a statute, a case, a rules document, or a template."""

    source_id: str
    kind: str
    title: str
    text: str
    citation: str | None = None
    court: str | None = None
    year: int | None = None
    url: str | None = None
    jurisdiction: str | None = None
    domain: str | None = None
    version: str | None = None
    effective_date: str | None = None
    text_hash: str = ""
    created_at: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass(frozen=True)
class RetrievedChunk:
    """A search hit: one section-aware chunk plus its retrieval score."""

    source_id: str
    chunk_id: str
    section: str
    text: str
    score: float
    page: int | None = None


@dataclass(frozen=True)
class SpanMatch:
    """The exact source text backing a claim, with its location."""

    source_id: str
    span: str
    char_start: int
    char_end: int
    pinpoint: str | None = None


@dataclass
class _IndexEntry:
    chunk_id: str
    source_id: str
    section: str
    text: str
    page: int | None = None
    tokens: list[str] = field(default_factory=list)
    term_freqs: dict[str, int] = field(default_factory=dict)


class SourceProvider:
    """SQLite-backed registry + hybrid index + resolver/span fetcher."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        embedder: Any = None,
        vector_store_path: str | Path | None = None,
        enable_vectors: bool = True,
        embedding_function: Any = None,
    ) -> None:
        self._lock = threading.Lock()
        self._embedder = embedder
        self._vector_collection = None
        self._chroma_embedding_function = None
        self.vector_store_path: Path | None = None
        self.embedding_model: str | None = None

        if enable_vectors:
            # Persistent registries always get an adjacent Chroma directory.
            # In-memory registries stay Chroma-free unless a path is explicit,
            # so unit tests do not load the embedding model.
            if vector_store_path is None and str(db_path) != ":memory:":
                vector_store_path = Path(str(db_path) + ".chroma")
            if vector_store_path is not None:
                try:
                    import chromadb
                except ImportError as error:
                    raise RuntimeError(
                        "chromadb is required to embed chunks into the vector "
                        "store. Install it with `pip install chromadb`."
                    ) from error

                from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import (
                    ONNXMiniLM_L6_V2,
                )

                if embedding_function is None:
                    # DefaultEmbeddingFunction delegates to ONNXMiniLM_L6_V2;
                    # pin the model explicitly instead of relying on that default.
                    if ONNXMiniLM_L6_V2.MODEL_NAME != EMBEDDING_MODEL:
                        raise RuntimeError(
                            f"Chroma's ONNX embedding model is "
                            f"{ONNXMiniLM_L6_V2.MODEL_NAME!r}, expected "
                            f"{EMBEDDING_MODEL!r}."
                        )
                    embedding_function = ONNXMiniLM_L6_V2()

                self._chroma_embedding_function = embedding_function
                self.vector_store_path = Path(vector_store_path)
                client = chromadb.PersistentClient(path=str(vector_store_path))
                # Embeddings are passed explicitly on every upsert/query, so
                # the collection's persisted default function is never relied on.
                self._vector_collection = client.get_or_create_collection(
                    name="aigal_legal_chunks", metadata={"hnsw:space": "cosine"}
                )
                self.embedding_model = EMBEDDING_MODEL

        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS sources (
                source_id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
                citation TEXT, court TEXT, year INTEGER, url TEXT, jurisdiction TEXT,
                domain TEXT, version TEXT, effective_date TEXT, text_hash TEXT,
                text TEXT NOT NULL, created_at TEXT NOT NULL)"""
        )
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY, source_id TEXT NOT NULL,
                section TEXT, text TEXT NOT NULL)"""
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks(source_id)"
        )
        self._ensure_column("chunks", "page", "INTEGER")
        self._ensure_column("chunks", "metadata_json", "TEXT NOT NULL DEFAULT '{}'" )
        self._ensure_column("sources", "provenance_json", "TEXT NOT NULL DEFAULT '{}'" )
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS chunk_vectors (
                chunk_id TEXT PRIMARY KEY, model TEXT NOT NULL, vector_json TEXT NOT NULL)"""
        )
        self._conn.commit()
        self._index: list[_IndexEntry] = []
        self._idf: dict[str, float] = {}
        self._avgdl: float = 0.0
        self._dirty = True
        self._upgrade_chunks()
        self._backfill_vector_store()

    def _upgrade_chunks(self) -> None:
        """Rebuild derived chunks when their algorithm version changes."""
        sources = self._conn.execute("SELECT source_id, kind, text FROM sources").fetchall()
        vector_chunks: list[RetrievedChunk] = []
        for source in sources:
            rows = self._conn.execute(
                "SELECT chunk_id, metadata_json FROM chunks WHERE source_id = ?",
                (source["source_id"],),
            ).fetchall()
            if rows and all(
                json.loads(row["metadata_json"] or "{}").get("chunker_version") == _CHUNKER_VERSION
                for row in rows
            ):
                continue
            old_ids = [row["chunk_id"] for row in rows]
            self._conn.execute("DELETE FROM chunks WHERE source_id = ?", (source["source_id"],))
            if old_ids:
                placeholders = ",".join("?" for _ in old_ids)
                self._conn.execute(f"DELETE FROM chunk_vectors WHERE chunk_id IN ({placeholders})", old_ids)
                if self._vector_collection is not None:
                    self._vector_collection.delete(ids=old_ids)
            for chunk in self._chunk(source["kind"], source["source_id"], source["text"]):
                self._conn.execute(
                    "INSERT INTO chunks (chunk_id,source_id,section,text,page,metadata_json) VALUES (?,?,?,?,?,?)",
                    (chunk.chunk_id, chunk.source_id, chunk.section, chunk.text, chunk.page,
                     json.dumps({"chunker_version": _CHUNKER_VERSION})),
                )
                if self._embedder is not None:
                    vector = self._embedder(chunk.text)
                    self._conn.execute(
                        "INSERT OR REPLACE INTO chunk_vectors VALUES (?,?,?)",
                        (chunk.chunk_id, getattr(self._embedder, "model_name", "custom"), json.dumps(vector)),
                    )
                vector_chunks.append(chunk)
        self._conn.commit()
        self._upsert_vectors(vector_chunks)

    def _upsert_vectors(self, chunks: list[RetrievedChunk]) -> None:
        """Embed every chunk with all-MiniLM-L6-v2 and upsert it into Chroma."""
        if (
            self._vector_collection is None
            or self._chroma_embedding_function is None
            or not chunks
        ):
            return
        for start in range(0, len(chunks), _VECTOR_BATCH_SIZE):
            batch = chunks[start:start + _VECTOR_BATCH_SIZE]
            documents = [chunk.text for chunk in batch]
            embeddings = self._chroma_embedding_function(documents)
            self._vector_collection.upsert(
                ids=[chunk.chunk_id for chunk in batch],
                embeddings=embeddings,
                documents=documents,
                metadatas=[
                    {"source_id": chunk.source_id, "section": chunk.section}
                    for chunk in batch
                ],
            )

    def _backfill_vector_store(self) -> None:
        """Embed registry chunks that are missing from Chroma.

        Covers a brand-new vector store and a wiped/partial ``.chroma``
        directory without re-embedding chunks that are already present.
        """
        if self._vector_collection is None:
            return
        with self._lock:
            rows = self._conn.execute(
                "SELECT chunk_id, source_id, section, text, page FROM chunks"
            ).fetchall()
        if not rows:
            return
        existing = set(self._vector_collection.get(include=[]).get("ids", []))
        missing = [
            RetrievedChunk(
                source_id=row["source_id"],
                chunk_id=row["chunk_id"],
                section=row["section"] or "",
                text=row["text"],
                score=0.0,
                page=row["page"],
            )
            for row in rows
            if row["chunk_id"] not in existing
        ]
        self._upsert_vectors(missing)

    def _ensure_column(self, table: str, column: str, declaration: str) -> None:
        columns = {row["name"] for row in self._conn.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")

    # ------------------------------------------------------------ ingestion

    def ingest_source(
        self,
        *,
        kind: str,
        title: str,
        text: str,
        citation: str | None = None,
        court: str | None = None,
        year: int | None = None,
        url: str | None = None,
        jurisdiction: str | None = None,
        domain: str | None = None,
        version: str | None = None,
        effective_date: str | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> str:
        """Ingest one source, chunk it section-aware, and register a stable ID.

        The ID is derived from the text hash, so re-ingesting the same material
        is idempotent. Statute versions (e.g. IPC vs BNS) are distinguished by
        ``version`` and effective_date, owned here per spec 6.7.
        """
        if kind not in _KIND_PREFIX:
            raise ValueError(f"kind must be one of {sorted(_KIND_PREFIX)}, got {kind!r}")
        if not text or not text.strip():
            raise ValueError("Cannot ingest an empty source: no source, no claim.")
        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        id_digest = hashlib.sha1(f"{title}|{text_hash}".encode("utf-8")).hexdigest()
        source_id = f"SRC-{_KIND_PREFIX[kind]}-{id_digest[:10].upper()}"
        with self._lock:
            if self._conn.execute(
                "SELECT 1 FROM sources WHERE source_id = ?", (source_id,)
            ).fetchone():
                return source_id
            self._conn.execute(
                "INSERT INTO sources (source_id,kind,title,citation,court,year,url,jurisdiction,domain,version,effective_date,text_hash,text,created_at,provenance_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    source_id, kind, title, citation, court, year, url, jurisdiction,
                    domain, version, effective_date, text_hash, text, _now_iso(),
                    json.dumps(provenance or {}, ensure_ascii=False),
                ),
            )
            new_chunks = self._chunk(kind, source_id, text)
            for chunk in new_chunks:
                self._conn.execute(
                    "INSERT OR REPLACE INTO chunks (chunk_id,source_id,section,text,page,metadata_json) VALUES (?,?,?,?,?,?)",
                    (chunk.chunk_id, chunk.source_id, chunk.section, chunk.text,
                     getattr(chunk, "page", None), json.dumps({"chunker_version": _CHUNKER_VERSION})),
                )
                self._add_to_index(chunk)
                if self._embedder is not None:
                    vector = self._embedder(chunk.text)
                    self._conn.execute(
                        "INSERT OR REPLACE INTO chunk_vectors VALUES (?,?,?)",
                        (chunk.chunk_id, getattr(self._embedder, "model_name", "custom"), json.dumps(vector)),
                    )
            try:
                self._upsert_vectors(new_chunks)
            except Exception:
                self._conn.rollback()
                self._dirty = True
                raise
            self._conn.commit()
            self._dirty = True
        return source_id

    def _chunk(self, kind: str, source_id: str, text: str) -> list[RetrievedChunk]:
        """Section-aware chunking: statutes split at Section/Chapter/Article
        headings, cases at paragraphs, everything else at blank lines."""
        if kind == "statute":
            parts = self._split_statute(text)
        else:
            parts = self._split_paragraphs(text)
        chunks: list[RetrievedChunk] = []
        for i, (section, chunk_text) in enumerate(parts):
            for page, page_text in _split_page_blocks(chunk_text):
                for sub_index, subpart in enumerate(self._split_oversized(page_text)):
                    ordinal = len(chunks)
                    chunk_id = hashlib.sha1(
                        f"{source_id}|{section}|{i}|{page}|{sub_index}".encode("utf-8")
                    ).hexdigest()[:12]
                    chunks.append(RetrievedChunk(
                        source_id=source_id, chunk_id=f"CHK-{chunk_id.upper()}",
                        section=section or f"¶{ordinal + 1}", text=subpart.strip(), score=0.0, page=page,
                    ))
        return chunks

    @staticmethod
    def _split_oversized(text: str) -> list[str]:
        """Split long legal sections on sentence boundaries with small overlap."""
        if len(text) <= _MAX_CHUNK_CHARS and len(text.split()) <= _MAX_CHUNK_TOKENS:
            return [text]
        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks: list[str] = []
        current = ""
        def hard_split(sentence: str) -> list[str]:
            pieces: list[str] = []
            remaining = sentence.strip()
            while remaining:
                if len(remaining) <= _MAX_CHUNK_CHARS and len(remaining.split()) <= _MAX_CHUNK_TOKENS:
                    pieces.append(remaining)
                    break
                boundary = remaining.rfind(" ", 0, _MAX_CHUNK_CHARS + 1)
                if boundary < 1:
                    boundary = min(_MAX_CHUNK_CHARS, len(remaining))
                piece = remaining[:boundary].strip()
                if piece:
                    pieces.append(piece)
                remaining = remaining[boundary:].strip()
            return pieces

        for sentence in sentences:
            if len(sentence) > _MAX_CHUNK_CHARS or len(sentence.split()) > _MAX_CHUNK_TOKENS:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.extend(hard_split(sentence))
                continue
            candidate = f"{current} {sentence}".strip()
            if current and (len(candidate) > _MAX_CHUNK_CHARS or len(candidate.split()) > _MAX_CHUNK_TOKENS):
                chunks.append(current)
                overlap = " ".join(current.split()[-30:])
                joined = f"{overlap} {sentence}".strip()
                current = joined if len(joined) <= _MAX_CHUNK_CHARS and len(joined.split()) <= _MAX_CHUNK_TOKENS else sentence
            else:
                current = candidate
        if current:
            chunks.append(current)
        return chunks

    def ingest_file(self, path: str | Path, *, manifest: dict[str, Any] | None = None,
                    kind: str | None = None, jurisdiction: str | None = None,
                    domain: str | None = None) -> str:
        """Extract a supported local document and ingest with file provenance."""
        file_path = Path(path)
        if file_path.suffix.lower() in {".txt", ".md"}:
            text = file_path.read_text(encoding="utf-8")
            pages = []
        elif file_path.suffix.lower() == ".pdf":
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(str(file_path))
            try:
                pages = []
                for page in pdf:
                    text_page = page.get_textpage()
                    pages.append(text_page.get_text_range() or "")
                    text_page.close()
                    page.close()
            finally:
                pdf.close()
            text = "\n\n".join(f"[PAGE {i + 1}]\n{page}" for i, page in enumerate(pages)).strip()
            if not text.replace("[PAGE", "").strip():
                raise ValueError(f"No extractable text in {file_path}; likely scanned PDF, sent to quarantine.")
        else:
            raise ValueError(f"Unsupported source file type: {file_path.suffix}")
        item = manifest or {}
        resource_id = item.get("id")
        resource_kind = kind or _kind_from_path(file_path)
        sha256 = hashlib.sha256(file_path.read_bytes()).hexdigest()
        metadata = {
            "resource_id": resource_id, "path": str(file_path), "sha256": sha256,
            "authority": item.get("authority"), "canonical_url": item.get("url"),
            "manifest_status": item.get("status", "local_unregistered"),
            "acquired_at": _now_iso(), "extraction": "pypdfium2" if file_path.suffix.lower() == ".pdf" else "utf-8",
            "page_count": len(pages) or None, "legal_review": "pending",
            "currentness": "unverified", "language": None, "licence": "unverified",
        }
        return self.ingest_source(
            kind=resource_kind, title=item.get("name") or file_path.stem.replace("_", " "),
            text=text, url=item.get("url"), jurisdiction=jurisdiction or "India",
            domain=domain or _domain_from_path(file_path), provenance=metadata,
        )

    @staticmethod
    def _split_statute(text: str) -> list[tuple[str, str]]:
        headings = list(_STATUTE_HEADING.finditer(text))
        if not headings:
            return SourceProvider._split_paragraphs(text)
        parts: list[tuple[str, str]] = []
        prelude = text[: headings[0].start()].strip()
        if prelude:
            parts.append(("", prelude))
        for i, match in enumerate(headings):
            end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
            body = text[match.start():end].strip()
            if body:
                parts.append((match.group(0).strip(), body))
        return parts

    @staticmethod
    def _split_paragraphs(text: str) -> list[tuple[str, str]]:
        paragraphs = [p.strip() for p in _PARAGRAPH_SPLIT.split(text) if p.strip()]
        merged: list[tuple[str, str]] = []
        buffer = ""
        for para in paragraphs:
            if len(para) > _MAX_CHUNK_CHARS:  # oversized paragraph: own chunk
                if buffer:
                    merged.append(("", buffer))
                    buffer = ""
                merged.append(("", para))
                continue
            if buffer and len(buffer) + len(para) < _MAX_CHUNK_CHARS:
                buffer = f"{buffer}\n\n{para}"
                continue
            if buffer:
                merged.append(("", buffer))
            buffer = para
        if buffer:
            merged.append(("", buffer))
        return merged

    # ------------------------------------------------------------- registry

    def get_source(self, ref: str) -> Source | None:
        """Resolve a source_id, citation string, or exact title to a Source."""
        if not ref:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM sources WHERE source_id = ?", (ref,)
            ).fetchone()
        if row:
            return self._source_from(row)
        wanted = _source_id_key(ref)
        if wanted.startswith("SRC"):
            with self._lock:
                rows = self._conn.execute(
                    "SELECT source_id, kind, title, text, citation, court, year, url, "
                    "jurisdiction, domain, version, effective_date, text_hash, "
                    "created_at, provenance_json FROM sources"
                ).fetchall()
            for candidate in rows:
                if _source_id_key(candidate["source_id"]) == wanted:
                    return self._source_from(candidate)
        resolved = self.resolve_citation(ref)
        if resolved:
            return self.get_source(resolved)
        return None

    def _source_from(self, row: sqlite3.Row) -> Source:
        return Source(
            source_id=row["source_id"], kind=row["kind"], title=row["title"],
            text=row["text"], citation=row["citation"], court=row["court"],
            year=row["year"], url=row["url"], jurisdiction=row["jurisdiction"],
            domain=row["domain"], version=row["version"],
            effective_date=row["effective_date"], text_hash=row["text_hash"],
            created_at=row["created_at"], provenance=json.loads(row["provenance_json"] or "{}"),
        )

    def resolve_citation(self, citation: str) -> str | None:
        """Citation string -> source_id, or None. Never invents a match."""
        if not citation:
            return None
        needle = normalize_text(citation)
        with self._lock:
            rows = self._conn.execute(
                "SELECT source_id, citation, title FROM sources"
            ).fetchall()
        for row in rows:
            for candidate in (row["citation"], row["title"]):
                if candidate and normalize_text(candidate) == needle:
                    return row["source_id"]
        for row in rows:  # second pass: containment (e.g. "AIR 1978 SC 597" inside)
            for candidate in (row["citation"], row["title"]):
                if candidate and needle in normalize_text(candidate):
                    return row["source_id"]
        return None

    def get_span(self, source_id: str, span: str) -> SpanMatch | None:
        """source_id + claimed span -> exact source text, or None.

        Accepts either an exact passage (normalised substring match) or a
        pinpoint such as ``s. 302`` / ``Section 302`` (resolves to that
        section's text). Verification fails closed when this returns None.
        """
        source = self.get_source(source_id)
        if not source or not span:
            return None
        pin = self._pinpoint(span)
        if pin:
            section_text = self._section_text(source.source_id, pin)
            if section_text:
                return SpanMatch(
                    source_id=source.source_id, span=section_text, char_start=0,
                    char_end=len(section_text), pinpoint=pin,
                )
            return None
        haystack = normalize_text(source.text)
        needle = normalize_text(span)
        if needle in haystack:
            start = haystack.index(needle)
            return SpanMatch(
                source_id=source.source_id, span=span, char_start=start,
                char_end=start + len(needle),
            )
        return None

    @staticmethod
    def _pinpoint(span: str) -> str | None:
        match = re.fullmatch(
            r"(?:section|s\.|sec\.)\s*(\d+[a-z]*)", normalize_text(span)
        )
        return match.group(1) if match else None

    def _section_text(self, source_id: str, section_number: str) -> str | None:
        with self._lock:
            rows = self._conn.execute(
                "SELECT section, text FROM chunks WHERE source_id = ?", (source_id,)
            ).fetchall()
        for row in rows:
            label = normalize_text(row["section"] or "")
            if re.fullmatch(rf"(?:section|s\.)\s*{re.escape(section_number.lower())}", label):
                return row["text"]
            if re.fullmatch(rf"section\s+{re.escape(section_number.lower())}\b.*", label):
                return row["text"]
        return None

    def rules_lookup(self) -> list[Source]:
        """Bar-council/professional-conduct sources only; court procedure rules are excluded."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT * FROM sources WHERE kind = 'rules' AND (
                       lower(title) LIKE '%bar council%'
                       OR lower(title) LIKE '%bci%'
                       OR lower(title) LIKE '%professional conduct%'
                       OR lower(domain) LIKE '%ethic%'
                       OR lower(domain) LIKE '%bar_council%'
                   ) ORDER BY title"""
            ).fetchall()
        return [self._source_from(row) for row in rows]

    def list_sources(self) -> list[dict]:
        """Registry overview (metadata only, no full text) for UIs and audits."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT source_id, kind, title, citation, court, year, url,
                          jurisdiction, domain, version, created_at, provenance_json
                   FROM sources ORDER BY kind, title"""
            ).fetchall()
        result = [dict(row) for row in rows]
        for item in result:
            item["provenance"] = json.loads(item.pop("provenance_json") or "{}")
        return result

    def count(self, kind: str | None = None) -> int:
        with self._lock:
            if kind:
                return self._conn.execute(
                    "SELECT COUNT(*) FROM sources WHERE kind = ?", (kind,)
                ).fetchone()[0]
            return self._conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]

    def remove_source(self, source_id: str) -> bool:
        """Remove a source and all derived indexes, for operator corrections."""
        with self._lock:
            chunks = [row[0] for row in self._conn.execute(
                "SELECT chunk_id FROM chunks WHERE source_id = ?", (source_id,)
            ).fetchall()]
            self._conn.execute("DELETE FROM chunks WHERE source_id = ?", (source_id,))
            self._conn.execute("DELETE FROM chunk_vectors WHERE chunk_id IN (%s)" % ",".join("?" for _ in chunks), chunks) if chunks else None
            cursor = self._conn.execute("DELETE FROM sources WHERE source_id = ?", (source_id,))
            self._conn.commit()
            self._dirty = True
        if chunks and self._vector_collection is not None:
            self._vector_collection.delete(ids=chunks)
        return cursor.rowcount > 0

    def remove_source_versions(self, path: str | Path, *, keep: str | None = None) -> list[str]:
        """Remove superseded registry entries ingested from the same file path.

        A source ID is derived from the text hash, so re-ingesting a document
        whose extracted text changed mints a new ID. The previous version stays
        behind unless explicitly removed, duplicating every chunk in search.
        ``keep`` names the version to retain (normally the fresh one); pass
        ``None`` to remove every version for that path.
        """
        if not str(path):
            return []
        wanted = path_key(path)
        with self._lock:
            rows = self._conn.execute(
                "SELECT source_id, provenance_json FROM sources"
            ).fetchall()
        stale = []
        for row in rows:
            if row["source_id"] == keep:
                continue
            provenance_path = json.loads(row["provenance_json"] or "{}").get("path") or ""
            if provenance_path and path_key(provenance_path) == wanted:
                stale.append(row["source_id"])
        for source_id in stale:
            self.remove_source(source_id)
        return stale

    # -------------------------------------------------------------- search

    def hybrid_search(
        self,
        query: str,
        *,
        kind: str | None = None,
        jurisdiction: str | None = None,
        domain: str | None = None,
        court: str | None = None,
        year: int | None = None,
        top_k: int = 8,
    ) -> list[RetrievedChunk]:
        """BM25 plus optional persisted dense-vector retrieval and metadata
        boosts, with a stable result contract for every agent.
        Returns an empty list when the KB has nothing relevant: callers must
        surface that as 'insufficient sources', never guess."""
        if not query.strip():
            return []
        self._refresh_index()
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        with self._lock:
            sources = {
                row["source_id"]: row
                for row in self._conn.execute("SELECT * FROM sources").fetchall()
            }
        scored: list[RetrievedChunk] = []
        dense_scores: dict[str, float] = {}
        if self._embedder is not None:
            query_vector = self._embedder(query)
            with self._lock:
                vectors = self._conn.execute("SELECT chunk_id, vector_json FROM chunk_vectors").fetchall()
            dense_scores = {row["chunk_id"]: _cosine(query_vector, json.loads(row["vector_json"])) for row in vectors}
        if (
            self._vector_collection is not None
            and self._chroma_embedding_function is not None
            and self._vector_collection.count()
        ):
            vector_count = self._vector_collection.count()
            query_embedding = self._chroma_embedding_function([query])
            vector_hits = self._vector_collection.query(
                query_embeddings=query_embedding,
                n_results=min(top_k * 4, vector_count),
            )
            ids = (vector_hits.get("ids") or [[]])[0]
            distances = (vector_hits.get("distances") or [[]])[0]
            dense_scores.update({chunk_id: max(0.0, 1.0 - float(distance)) for chunk_id, distance in zip(ids, distances)})
        for entry in self._index:
            meta = sources.get(entry.source_id)
            if meta is None:
                continue
            if kind and meta["kind"] != kind:
                continue
            if jurisdiction and meta["jurisdiction"] and normalize_text(
                meta["jurisdiction"]
            ) != normalize_text(jurisdiction):
                continue
            if domain and meta["domain"] and normalize_text(meta["domain"]) != normalize_text(domain):
                continue
            if court and meta["court"] and normalize_text(meta["court"]) != normalize_text(court):
                continue
            if year and meta["year"] and meta["year"] != year:
                continue
            score = self._bm25(query_tokens, entry) + max(0.0, dense_scores.get(entry.chunk_id, 0.0)) * 2.0
            if normalize_text(query) and normalize_text(query) in normalize_text(entry.text):
                score += 0.75  # exact phrase boost
            if jurisdiction and meta["jurisdiction"] and normalize_text(
                meta["jurisdiction"]
            ) == normalize_text(jurisdiction):
                score += 0.30
            if score <= 0:
                continue
            scored.append(
                RetrievedChunk(
                    source_id=entry.source_id, chunk_id=entry.chunk_id,
                    section=entry.section, text=entry.text, score=round(score, 4), page=entry.page,
                )
            )
        scored.sort(key=lambda hit: hit.score, reverse=True)
        return scored[:top_k]

    def search_source(
        self, source_id: str, query: str, *, top_k: int = _TOOL_SOURCE_TOP_K,
    ) -> list[RetrievedChunk]:
        """Rank only one source's chunks against a query (BM25 + dense).

        Used by the ``get_statute``/``get_case`` tools so a model can ask
        "which parts of this Act matter for my issue?" without receiving the
        entire document. Returns an empty list rather than guessing.
        """
        if not query.strip():
            return []
        self._refresh_index()
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        entries = [entry for entry in self._index if entry.source_id == source_id]
        if not entries:
            return []
        dense_scores: dict[str, float] = {}
        if self._embedder is not None:
            query_vector = self._embedder(query)
            chunk_ids = [entry.chunk_id for entry in entries]
            placeholders = ",".join("?" for _ in chunk_ids)
            with self._lock:
                rows = self._conn.execute(
                    f"SELECT chunk_id, vector_json FROM chunk_vectors WHERE chunk_id IN ({placeholders})",
                    chunk_ids,
                ).fetchall()
            dense_scores = {
                row["chunk_id"]: _cosine(query_vector, json.loads(row["vector_json"]))
                for row in rows
            }
        elif (
            self._vector_collection is not None
            and self._chroma_embedding_function is not None
            and self._vector_collection.count()
        ):
            vector_count = self._vector_collection.count()
            query_embedding = self._chroma_embedding_function([query])
            vector_hits = self._vector_collection.query(
                query_embeddings=query_embedding,
                n_results=min(max(top_k * 4, 1), vector_count),
                where={"source_id": source_id},
            )
            ids = (vector_hits.get("ids") or [[]])[0]
            distances = (vector_hits.get("distances") or [[]])[0]
            dense_scores = {
                chunk_id: max(0.0, 1.0 - float(distance))
                for chunk_id, distance in zip(ids, distances)
            }
        needle = normalize_text(query)
        scored: list[RetrievedChunk] = []
        for entry in entries:
            score = self._bm25(query_tokens, entry) + max(
                0.0, dense_scores.get(entry.chunk_id, 0.0)
            ) * 2.0
            if needle and needle in normalize_text(entry.text):
                score += 0.75
            if score <= 0:
                continue
            scored.append(
                RetrievedChunk(
                    source_id=entry.source_id, chunk_id=entry.chunk_id,
                    section=entry.section, text=entry.text, score=round(score, 4),
                    page=entry.page,
                )
            )
        scored.sort(key=lambda hit: hit.score, reverse=True)
        return scored[:top_k]

    def find_similar_cases(
        self, query: str, *, jurisdiction: str | None = None, domain: str | None = None,
        court: str | None = None, year: int | None = None, top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Case-law-only search used by the Similar Case Agent and Strategy."""
        return self.hybrid_search(
            query, kind="case", jurisdiction=jurisdiction, domain=domain,
            court=court, year=year, top_k=top_k,
        )

    def _add_to_index(self, chunk: RetrievedChunk) -> None:
        tokens = tokenize(chunk.text)
        term_freqs: dict[str, int] = {}
        for token in tokens:
            term_freqs[token] = term_freqs.get(token, 0) + 1
        self._index.append(
            _IndexEntry(
                chunk_id=chunk.chunk_id, source_id=chunk.source_id,
                section=chunk.section, text=chunk.text, page=chunk.page, tokens=tokens,
                term_freqs=term_freqs,
            )
        )

    def _refresh_index(self) -> None:
        if not self._dirty:
            return
        with self._lock:
            self._index.clear()
            for row in self._conn.execute("SELECT * FROM chunks").fetchall():
                self._add_to_index(
                    RetrievedChunk(
                        source_id=row["source_id"], chunk_id=row["chunk_id"],
                        section=row["section"], text=row["text"], score=0.0, page=row["page"],
                    )
                )
        total = sum(len(e.tokens) for e in self._index)
        self._avgdl = (total / len(self._index)) if self._index else 0.0
        df: dict[str, int] = {}
        for entry in self._index:
            for term in set(entry.tokens):
                df[term] = df.get(term, 0) + 1
        n = len(self._index)
        self._idf = {
            term: math.log((n - freq + 0.5) / (freq + 0.5) + 1.0)
            for term, freq in df.items()
        }
        self._dirty = False

    def _bm25(self, query_tokens: list[str], entry: _IndexEntry) -> float:
        k1, b = 1.5, 0.75
        length = len(entry.tokens) or 1
        score = 0.0
        for token in query_tokens:
            freq = entry.term_freqs.get(token, 0)
            if not freq:
                continue
            idf = self._idf.get(token, 0.0)
            score += idf * (freq * (k1 + 1)) / (
                freq + k1 * (1 - b + b * length / (self._avgdl or 1.0))
            )
        return score

    def close(self) -> None:
        with self._lock:
            self._conn.close()


_default_provider: SourceProvider | None = None


def set_default_provider(provider: SourceProvider) -> None:
    """Bind the module-level provider that ``tools()`` builds CrewAI tools on."""
    global _default_provider
    _default_provider = provider


def get_default_provider() -> SourceProvider:
    if _default_provider is None:
        raise RuntimeError(
            "No Source Provider is configured. Create one and bind it first: "
            "source_provider.set_default_provider(SourceProvider('path/to/kb.sqlite3'))"
        )
    return _default_provider


# --------------------------------------------------------------------------
# CrewAI tool surface (spec 6.7 + the extras tool_contracts.py requires).
# --------------------------------------------------------------------------


def tools(provider: SourceProvider | None = None, llm: Any = None) -> list[Any]:
    """Return the registry-backed CrewAI tools.

    ``llm`` (a CrewAI LLM) upgrades ``decompose_query``, ``summarize_case`` and
    ``extract_facts`` from deterministic scaffolds to model-backed reasoning;
    without it they stay deterministic so the crews still run offline.
    """
    from crewai.tools import tool

    kb = provider or get_default_provider()

    @tool("hybrid_search")
    def hybrid_search(query: str, top_k: int = _TOOL_SEARCH_TOP_K) -> str:
        """BM25 + dense search across the ingested knowledge base. Returns the
        top_k ranked chunks (text truncated) with source_id, chunk_id, section,
        page and score; empty list when the KB has nothing relevant."""
        limit = _clamp_top_k(top_k, _TOOL_SEARCH_TOP_K)
        return json.dumps(
            [_chunk_payload(hit) for hit in kb.hybrid_search(query, top_k=limit)],
            ensure_ascii=False,
        )

    @tool("get_statute")
    def get_statute(ref: str, query: str = "", top_k: int = _TOOL_SOURCE_TOP_K) -> str:
        """Fetch a statute by source_id, citation, or exact title. Pass the
        issue as ``query`` to get only the most relevant chunks. Without a
        query you get metadata, a section index and a short preview (never the
        whole Act). Use get_chunk(chunk_id) to read a specific passage."""
        return json.dumps(
            _source_payload(kb, "statute", ref, query, top_k), ensure_ascii=False
        )

    @tool("get_case")
    def get_case(ref: str, query: str = "", top_k: int = _TOOL_SOURCE_TOP_K) -> str:
        """Fetch a case by source_id, citation, or exact title. Pass the issue
        as ``query`` to get only the most relevant chunks. Without a query you
        get metadata, a section index and a short preview. Use
        get_chunk(chunk_id) to read a specific passage."""
        return json.dumps(
            _source_payload(kb, "case", ref, query, top_k), ensure_ascii=False
        )

    @tool("get_chunk")
    def get_chunk(chunk_id: str) -> str:
        """Fetch one chunk by chunk_id (as returned by hybrid_search or
        get_statute/get_case). Returns that chunk's exact registry text."""
        return json.dumps(_chunk_by_id(kb, chunk_id), ensure_ascii=False)

    @tool("resolve_citation")
    def resolve_citation(citation: str) -> str:
        """Resolve a citation string to a registry source_id, or 'null'. Never
        invents a match: unresolvable citations stay null."""
        return json.dumps(kb.resolve_citation(citation))

    @tool("get_span")
    def get_span(payload: str) -> str:
        """Fetch exact source text for a source_id + span or pinpoint (JSON
        with keys source_id and span). Verification fails closed on null."""
        data = _parse_json(payload)
        match = kb.get_span(str(data.get("source_id", "")), str(data.get("span", "")))
        return json.dumps(
            match.__dict__ if match else None, ensure_ascii=False
        )

    @tool("find_similar_cases")
    def find_similar_cases(query: str) -> str:
        """Find cases similar to a fact pattern or legal issue in the KB."""
        return json.dumps(
            [hit.__dict__ for hit in kb.find_similar_cases(query)], ensure_ascii=False
        )

    @tool("decompose_query")
    def decompose_query(query: str) -> str:
        """Break a legal question into sub-issues. LLM-backed when available,
        otherwise a deterministic numbered/semicolon split."""
        return json.dumps(
            _decompose(kb, llm, query), ensure_ascii=False
        )

    @tool("summarize_case")
    def summarize_case(payload: str) -> str:
        """Summarize a case (facts, issue, holding, ratio) by source_id or
        citation. Requires an LLM; otherwise returns an excerpt with a flag."""
        data = _parse_json(payload) if payload.strip().startswith("{") else {"ref": payload}
        return json.dumps(
            _summarize_case(kb, llm, str(data.get("ref", ""))), ensure_ascii=False
        )

    @tool("extract_facts")
    def extract_facts(facts: str) -> str:
        """Structure a fact narrative: parties, dates, amounts, doc-type hints."""
        return json.dumps(
            _extract_facts(kb, llm, facts), ensure_ascii=False
        )

    @tool("ocr_parse_doc")
    def ocr_parse_doc(path: str) -> str:
        """Extract text from an uploaded .txt/.md/.pdf (text layer). Scanned
        images without a text layer are rejected with a re-upload request."""
        return json.dumps(_parse_doc(path), ensure_ascii=False)

    @tool("template_store")
    def template_store(name: str) -> str:
        """Fetch a registered drafting template by exact name, or list what is
        registered. Templates are operator-supplied; none are bundled."""
        return json.dumps(
            _get_template(kb, name), ensure_ascii=False
        )

    return [
        hybrid_search, get_statute, get_case, get_chunk, resolve_citation, get_span,
        find_similar_cases, decompose_query, summarize_case, extract_facts,
        ocr_parse_doc, template_store,
    ]


# ------------------------------------------------------------------ helpers


def _parse_json(payload: str) -> dict[str, Any]:
    try:
        data = json.loads(payload)
        return data if isinstance(data, dict) else {"ref": payload}
    except json.JSONDecodeError:
        return {"ref": payload}


def _clamp_top_k(value: Any, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(1, min(number, _TOOL_MAX_TOP_K))


def _chunk_payload(hit: RetrievedChunk, *, max_chars: int = _TOOL_CHUNK_CHARS) -> dict[str, Any]:
    """Bounded chunk record for an LLM tool result (full text stays in SQLite)."""
    text = hit.text or ""
    return {
        "chunk_id": hit.chunk_id,
        "source_id": hit.source_id,
        "section": hit.section,
        "page": hit.page,
        "score": hit.score,
        "text": text[:max_chars],
        "truncated": len(text) > max_chars,
    }


def _chunk_by_id(kb: SourceProvider, chunk_id: str) -> dict[str, Any]:
    with kb._lock:  # noqa: SLF001 - tool-boundary single-chunk fetch
        row = kb._conn.execute(
            "SELECT chunk_id, source_id, section, page, text FROM chunks WHERE chunk_id = ?",
            (chunk_id,),
        ).fetchone()
    if row is None:
        return {"error": f"No chunk with id {chunk_id!r}."}
    text = row["text"] or ""
    return {
        "chunk_id": row["chunk_id"],
        "source_id": row["source_id"],
        "section": row["section"],
        "page": row["page"],
        "text": text[:_MAX_CHUNK_CHARS],
        "truncated": len(text) > _MAX_CHUNK_CHARS,
    }


def _source_payload(
    kb: SourceProvider, kind: str, ref: str,
    query: str = "", top_k: int = _TOOL_SOURCE_TOP_K,
) -> dict[str, Any]:
    """Metadata-first source view: ranked chunks when a query is given,
    otherwise a section index and preview. Never the full document."""
    source = kb.get_source(ref)
    if source is None or source.kind != kind:
        return {"error": f"No {kind} matching {ref!r} in the registry."}
    meta: dict[str, Any] = {
        "source_id": source.source_id,
        "kind": source.kind,
        "title": source.title,
        "citation": source.citation,
        "court": source.court,
        "year": source.year,
        "url": source.url,
        "jurisdiction": source.jurisdiction,
        "domain": source.domain,
        "version": source.version,
        "effective_date": source.effective_date,
    }
    with kb._lock:  # noqa: SLF001 - tool-boundary chunk listing
        rows = kb._conn.execute(
            "SELECT chunk_id, section, page, text FROM chunks WHERE source_id = ? ORDER BY rowid",
            (source.source_id,),
        ).fetchall()
    meta["chunk_count"] = len(rows)
    if query and query.strip():
        hits = kb.search_source(
            source.source_id, query,
            top_k=_clamp_top_k(top_k, _TOOL_SOURCE_TOP_K),
        )
        meta["query"] = query
        meta["chunks"] = [_chunk_payload(hit) for hit in hits]
        if not hits:
            meta["note"] = (
                "No chunk matched this query; use hybrid_search for a corpus-wide search."
            )
        return meta
    meta["sections"] = [
        row["section"] for row in rows if row["section"]
    ][:_TOOL_SECTION_LIMIT]
    meta["preview"] = (rows[0]["text"] or "")[:_TOOL_CHUNK_CHARS] if rows else ""
    meta["note"] = (
        "Pass a query (and optional top_k) to receive the most relevant chunks; "
        "use get_chunk(chunk_id) for a specific passage."
    )
    return meta


def _decompose(kb: SourceProvider, llm: Any, query: str) -> dict[str, Any]:
    if llm is not None:
        try:
            from .llm_support import llm_json

            return llm_json(
                llm,
                "You are a legal query decomposer. Split the question into "
                "precise, jurisdiction-aware sub-issues. JSON only.",
                json.dumps({"query": query, "kb_size": kb.count()}),
            )
        except Exception:
            pass  # deterministic fallback below
    rough = re.split(r"\s*(?:\d+\)|\d+\.|;|\band\b)\s*", query, flags=re.IGNORECASE)
    sub_issues = [part.strip() for part in rough if len(part.strip()) > 3]
    return {"query": query, "sub_issues": sub_issues or [query], "backed_by": "heuristic"}


def _summarize_case(kb: SourceProvider, llm: Any, ref: str) -> dict[str, Any]:
    source = kb.get_source(ref)
    if source is None or source.kind != "case":
        return {"error": f"No case matching {ref!r} in the registry."}
    if llm is not None:
        try:
            from .llm_support import llm_json

            return llm_json(
                llm,
                "Summarize this Indian case as JSON with keys facts, issue, "
                "holding, ratio. Use only the provided text.",
                json.dumps({"title": source.title, "text": source.text[:6000]}),
            )
        except Exception:
            pass
    excerpt = source.text[:1500]
    return {
        "source_id": source.source_id,
        "title": source.title,
        "excerpt": excerpt,
        "backed_by": "excerpt_only",
        "note": "No LLM connected: excerpt returned instead of a full summary.",
    }


_DATE_PATTERNS = [
    r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b",
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b",
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b",
]


def _extract_facts(kb: SourceProvider, llm: Any, facts: str) -> dict[str, Any]:
    if llm is not None:
        try:
            from .llm_support import llm_json

            return llm_json(
                llm,
                "Extract structured facts (parties, dates, amounts, relief "
                "sought, doc_type) from the narrative. JSON only.",
                facts,
            )
        except Exception:
            pass
    text = facts or ""
    dates = sorted({m for p in _DATE_PATTERNS for m in re.findall(p, text, re.IGNORECASE)})
    parties = sorted(
        {
            f"{a} v. {b}"
            for a, b in re.findall(
                r"([A-Z][\w\s&.]{2,60}?)\s+(?:v\.|vs\.?|versus)\s+([A-Z][\w\s&.]{2,60})",
                text,
            )
        }
    )
    amounts = sorted(set(re.findall(r"(?:₹|Rs\.?|INR)\s*[\d,]+(?:\.\d+)?", text)))
    doc_hints = [
        hint for hint in ("notice", "agreement", "contract", "petition", "complaint", "will", "lease")
        if hint in normalize_text(text)
    ]
    return {
        "facts": text,
        "dates": dates,
        "parties": parties,
        "amounts": amounts,
        "doc_type_hint": doc_hints[0] if doc_hints else None,
        "backed_by": "heuristic",
    }


def _parse_doc(path: str) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        return {"error": f"File not found: {path}"}
    suffix = file_path.suffix.lower()
    try:
        if suffix in {".txt", ".md"}:
            return {"path": str(file_path), "text": file_path.read_text(encoding="utf-8")}
        if suffix == ".pdf":
            import pdfplumber

            with pdfplumber.open(file_path) as pdf:
                text = "\n\n".join(
                    page.extract_text() or "" for page in pdf.pages
                ).strip()
            if not text:
                return {
                    "error": "PDF has no text layer (likely a scan). "
                    "Please re-upload with a text layer or paste the text."
                }
            return {"path": str(file_path), "text": text, "pages": len(pdf.pages)}
        return {"error": f"Unsupported file type {suffix!r}: upload .txt, .md, or .pdf"}
    except Exception as error:  # noqa: BLE001 - tool boundary
        return {"error": f"Could not parse document: {error}"}


def _get_template(kb: SourceProvider, name: str) -> dict[str, Any]:
    source = kb.get_source(name)
    if source is not None and source.kind == "template":
        return {"name": source.title, "text": source.text}
    with kb._lock:  # noqa: SLF001 - tool-boundary listing helper
        rows = kb._conn.execute(
            "SELECT title FROM sources WHERE kind = 'template'"
        ).fetchall()
    return {
        "error": f"No template named {name!r}.",
        "registered": [row["title"] for row in rows],
    }
