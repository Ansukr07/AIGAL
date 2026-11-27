"""Manifest-aware ingestion for the local knowledge_base directory.

Run with ``python -m legal_ai_agents.shared.ingest_kb``. Originals are read in
place; extracted text, chunks and provenance live in SQLite. Every chunk is
embedded with all-MiniLM-L6-v2 and written to the adjacent Chroma vector store.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from .source_provider import EMBEDDING_MODEL, SourceProvider, path_key


def load_manifest(root: Path) -> dict[str, dict[str, Any]]:
    manifest_path = root / "00_governance" / "source_registry" / "resource_manifest.csv"
    with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["path"].replace("\\", "/"): row for row in csv.DictReader(stream) if row.get("path")}


def ingest_tree(root: Path, db_path: Path, *, include_cases: bool = False,
                vector_store_path: Path | None = None,
                enable_vectors: bool = True) -> dict[str, Any]:
    manifest = load_manifest(root)
    provider = SourceProvider(
        db_path,
        vector_store_path=vector_store_path,
        enable_vectors=enable_vectors,
    )
    # Policy/readme documents explain the acquisition package and are not legal authority.
    for source in provider.list_sources():
        provenance_path = source.get("provenance", {}).get("path", "")
        if Path(provenance_path).name.lower() == "readme.md":
            provider.remove_source(source["source_id"])
    results = []
    source_by_path: dict[str, list[dict[str, Any]]] = {}
    for item in provider.list_sources():
        provenance_path = item.get("provenance", {}).get("path")
        if provenance_path:
            source_by_path.setdefault(path_key(provenance_path), []).append(item)
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".pdf", ".txt", ".md"}:
            continue
        relative = path.relative_to(root).as_posix()
        if relative.startswith(("00_governance/", "99_quarantine/")):
            continue
        if "03_precedent_citation/" in relative and not include_cases:
            results.append({"path": relative, "status": "skipped", "reason": "case corpus excluded by KB scope"})
            continue
        if path.suffix.lower() in {".txt", ".md"} and relative not in manifest and "extracted_text/" not in relative:
            results.append({"path": relative, "status": "skipped", "reason": "unregistered explanatory text"})
            continue
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        existing_versions = source_by_path.get(path_key(path), [])
        current = next(
            (item for item in existing_versions
             if item.get("provenance", {}).get("sha256") == file_hash),
            None,
        )
        if current:
            removed = provider.remove_source_versions(path, keep=current["source_id"])
            entry = {"path": relative, "source_id": current["source_id"], "status": "unchanged"}
            if removed:
                entry["removed_versions"] = removed
            results.append(entry)
            continue
        try:
            source_id = provider.ingest_file(path, manifest=manifest.get(relative))
            # The file changed: its new text hash produced a new source ID, so
            # drop the superseded version instead of leaving duplicate chunks.
            removed = provider.remove_source_versions(path, keep=source_id)
            entry = {"path": relative, "source_id": source_id, "status": "ingested"}
            if removed:
                entry["removed_versions"] = removed
            results.append(entry)
        except Exception as error:  # report one bad document and continue the batch
            results.append({"path": relative, "status": "quarantined", "error": str(error)})
    report = {
        "db_path": str(db_path), "source_count": provider.count(),
        "chunk_count": provider._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0],
        "embedding_model": provider.embedding_model,
        "vector_store_path": (
            str(provider.vector_store_path)
            if provider.vector_store_path is not None else None
        ),
        "sqlite_embedding_count": provider._conn.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0],
        "chroma_vector_count": provider._vector_collection.count() if provider._vector_collection is not None else 0,
        "vector_count": (provider._vector_collection.count() if provider._vector_collection is not None
                         else provider._conn.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0]),
        "results": results,
    }
    provider.close()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("knowledge_base"))
    parser.add_argument("--db", type=Path, default=Path("aigal_demo_kb.sqlite3"))
    parser.add_argument("--include-cases", action="store_true", help="Override the manifest's explicit case-law exclusion")
    parser.add_argument(
        "--vectors",
        action="store_true",
        help="Deprecated: every chunk is now embedded with all-MiniLM-L6-v2 "
        "and stored in Chroma; kept for existing scripts.",
    )
    parser.add_argument("--report", type=Path, default=Path("knowledge_base/00_governance/source_registry/ingestion_report.json"))
    args = parser.parse_args()
    report = ingest_tree(args.root, args.db, include_cases=args.include_cases)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
