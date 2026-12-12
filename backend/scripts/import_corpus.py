"""Batch-import official PDFs into the local source index, with SHA-256 checks.

Run from the backend directory:
  python -m scripts.import_corpus                      # download + import scripts/corpus_manifest.json
  python -m scripts.import_corpus my_manifest.json     # your own manifest
  python -m scripts.import_corpus --dry-run            # check hashes and text layer, write nothing

Each manifest entry needs title, kind (statute|case), court, citation, url (an official https link
that passes the same allowlist as the Import PDF button) and sha256. Optional: date (YYYY-MM-DD) and
file (a local PDF path, relative to the manifest, used instead of downloading). A file whose hash does
not match is skipped, never indexed. Already-indexed documents are skipped. Imported text is not
verified law: check each excerpt against the original and current version.
"""
import argparse
import asyncio
import json
import sys
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from fastapi import HTTPException, UploadFile

from app import corpus, main

REQUIRED = ('title', 'kind', 'court', 'citation', 'url', 'sha256')
MAX_BYTES = 20 * 1024 * 1024


def load_manifest(path: Path) -> list[dict]:
    entries = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(entries, list) or not entries:
        raise ValueError('The manifest must be a non-empty JSON list.')
    return entries


def fetch_bytes(entry: dict, base: Path, cache: Path) -> bytes:
    if entry.get('file'):
        return (base / entry['file']).read_bytes()
    cached = cache / (entry['sha256'] + '.pdf')
    if cached.is_file():
        return cached.read_bytes()
    request = Request(entry['url'], headers={'User-Agent': 'Mozilla/5.0 AIGAL-corpus-import'})
    with urlopen(request, timeout=60) as response:
        data = response.read(MAX_BYTES + 1)
    return data


def check_entry(entry: dict) -> str | None:
    missing = [key for key in REQUIRED if not str(entry.get(key, '')).strip()]
    if missing:
        return 'missing field(s): ' + ', '.join(missing)
    if entry['kind'] not in ('statute', 'case'):
        return 'kind must be statute or case'
    if not main.is_official_source_url(entry['url']):
        return 'url is not on the official-source allowlist'
    return None


async def import_entry(entry: dict, data: bytes, dry_run: bool) -> str:
    if len(data) > MAX_BYTES:
        return 'FAILED: file is larger than 20 MB'
    actual = corpus.fingerprint(data)
    if actual != entry['sha256']:
        return f"HASH MISMATCH (expected {entry['sha256'][:12]}..., got {actual[:12]}...): skipped, review the upstream file first"
    if dry_run:
        try:
            pages, indexed, used_ocr = corpus.extract_pages_info(data)
        except ValueError as exc:
            return f'FAILED: {exc}'
        return f"OK (dry run): {pages} pages, {len(indexed)} with text" + (', read by OCR' if used_ocr else '')
    upload = UploadFile(file=BytesIO(data), filename=entry['title'] + '.pdf')
    try:
        result = await main.import_corpus_pdf(
            file=upload, title=entry['title'], kind=entry['kind'], court=entry['court'],
            citation=entry['citation'], url=entry['url'], date_value=entry.get('date', ''),
            jurisdiction=entry.get('jurisdiction', 'IN'), effective_date=entry.get('effective_date', ''),
            source_license=entry.get('source_license', ''))
    except HTTPException as exc:
        return 'already indexed' if exc.status_code == 409 else f'FAILED: {exc.detail}'
    return f"indexed {result['indexed_pages']}/{result['page_count']} pages" + (' (OCR, may contain errors)' if result.get('ocr') else '')


def run(manifest: Path, dry_run: bool = False, cache: Path | None = None) -> list[tuple[str, str]]:
    cache = cache or (main.ROOT / 'corpus_cache')
    cache.mkdir(parents=True, exist_ok=True)
    results = []
    for entry in load_manifest(manifest):
        title = str(entry.get('title', '?'))
        problem = check_entry(entry)
        if problem:
            results.append((title, 'FAILED: ' + problem))
            continue
        try:
            data = fetch_bytes(entry, manifest.parent, cache)
        except Exception as exc:  # noqa: BLE001 - report and continue with the next document
            results.append((title, f'FAILED: could not fetch ({type(exc).__name__})'))
            continue
        status = asyncio.run(import_entry(entry, data, dry_run))
        if not status.startswith(('HASH', 'FAILED')) and not entry.get('file'):
            (cache / (entry['sha256'] + '.pdf')).write_bytes(data)
        results.append((title, status))
    return results


def cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('manifest', nargs='?', default=str(Path(__file__).with_name('corpus_manifest.json')))
    parser.add_argument('--dry-run', action='store_true', help='verify hashes and text, write nothing')
    args = parser.parse_args(argv)
    results = run(Path(args.manifest), args.dry_run)
    for title, status in results:
        print(f'- {title}: {status}')
    failed = [status for _, status in results if status.startswith(('FAILED', 'HASH'))]
    print(f'{len(results) - len(failed)} ok, {len(failed)} problem(s).')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(cli())
