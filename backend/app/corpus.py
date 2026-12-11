"""Local primary-source PDF index. Import provenance is recorded, not independently verified."""

import hashlib
import re
import sqlite3
import json
import math
from io import BytesIO
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from . import ocr

STOP_WORDS = {'about', 'after', 'against', 'and', 'are', 'can', 'case', 'for', 'from', 'have', 'into', 'law', 'legal', 'should', 'that', 'the', 'their', 'this', 'under', 'what', 'when', 'with'}


def ensure_schema(connection: sqlite3.Connection) -> None:
    connection.execute('''CREATE TABLE IF NOT EXISTS corpus_documents (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
        court TEXT NOT NULL, citation TEXT NOT NULL, url TEXT NOT NULL,
        date TEXT NOT NULL, sha256 TEXT NOT NULL, page_count INTEGER NOT NULL,
        indexed_pages INTEGER NOT NULL, imported_at TEXT NOT NULL,
        UNIQUE(url, sha256)
    )''')
    columns = {row[1] for row in connection.execute('PRAGMA table_info(corpus_documents)')}
    for name, declaration in (
        ('jurisdiction', "TEXT NOT NULL DEFAULT 'IN'"), ('effective_date', "TEXT NOT NULL DEFAULT ''"),
        ('source_license', "TEXT NOT NULL DEFAULT ''"), ('review_status', "TEXT NOT NULL DEFAULT 'pending'"),
        ('reviewed_by', "TEXT NOT NULL DEFAULT ''"), ('reviewed_at', "TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            connection.execute(f'ALTER TABLE corpus_documents ADD COLUMN {name} {declaration}')
    connection.execute('''CREATE VIRTUAL TABLE IF NOT EXISTS corpus_fts USING fts5(
        document_id UNINDEXED, title, citation, body, page_no UNINDEXED
    )''')
    connection.execute('''CREATE TABLE IF NOT EXISTS corpus_embeddings (
        document_id TEXT NOT NULL, page_no INTEGER NOT NULL, model TEXT NOT NULL,
        source_hash TEXT NOT NULL, vector TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(document_id, page_no, model)
    )''')
    connection.execute('''CREATE TABLE IF NOT EXISTS corpus_review_events (
        id TEXT PRIMARY KEY, document_id TEXT NOT NULL, source_hash TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('approved','rejected')),
        reviewer_id TEXT NOT NULL, reviewed_at TEXT NOT NULL
    )''')


def extract_pages(content: bytes) -> tuple[int, list[tuple[int, str]]]:
    """Extract a bounded amount of selectable text while retaining PDF page numbers."""
    page_count, pages, _ = extract_pages_info(content)
    return page_count, pages


def extract_pages_info(content: bytes) -> tuple[int, list[tuple[int, str]], bool]:
    """Like extract_pages, plus whether optional OCR was needed because the PDF has no text layer."""
    if not content.startswith(b'%PDF-'):
        raise ValueError('The uploaded file is not a PDF.')
    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if reader.is_encrypted:
            raise ValueError('Encrypted PDFs cannot be indexed.')
        page_count = len(reader.pages)
        pages: list[tuple[int, str]] = []
        total_chars = 0
        for index in range(min(page_count, 120)):
            text = re.sub(r'\s+', ' ', reader.pages[index].extract_text() or '').strip()[:5000]
            if text:
                pages.append((index + 1, text))
                total_chars += len(text)
            if total_chars >= 250000:
                break
        used_ocr = False
        if not pages:
            pages = ocr.ocr_pdf_pages(content)
            used_ocr = bool(pages)
        if not pages:
            raise ValueError('No selectable text was found. OCR is needed before indexing.')
        return page_count, pages, used_ocr
    except (PdfReadError, OSError, KeyError, TypeError) as exc:
        raise ValueError('The PDF could not be read.') from exc


def fingerprint(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def search(connection: sqlite3.Connection, query: str, limit: int = 8) -> list[dict]:
    if limit <= 0:
        return []
    tokens = [word for word in re.findall(r'(?:[^\W_]|[\u0900-\u0D7F])+', query.lower()) if len(word) > 2 and word not in STOP_WORDS]  # unicode letters/digits, so Hindi and Kannada queries are searched too
    if not tokens:
        return []
    expression = ' OR '.join(f'"{word}"' for word in list(dict.fromkeys(tokens))[:8])
    statement = '''
        SELECT d.*, f.page_no,
               snippet(corpus_fts, 3, '', '', ' … ', 45) AS excerpt
        FROM corpus_fts AS f JOIN corpus_documents AS d ON d.id = f.document_id
        WHERE corpus_fts MATCH ? AND d.kind = ? AND d.review_status='approved'
        ORDER BY bm25(corpus_fts, 0, 3, 4, 1, 0)
        LIMIT ?
    '''
    statutes = connection.execute(statement, (expression, 'statute', limit)).fetchall()
    cases = connection.execute(statement, (expression, 'case', limit)).fetchall()
    normalized_query = re.sub(r'[^a-z0-9]+', ' ', query.lower()).strip()
    exact_citation = [row for row in [*statutes, *cases]
                      if (citation := re.sub(r'[^a-z0-9]+', ' ', row['citation'].lower()).strip())
                      and citation in normalized_query]
    if exact_citation:
        rows = exact_citation[:limit]
        remaining = [row for row in [*statutes, *cases] if row not in rows]
        rows.extend(remaining[:limit - len(rows)])
    else:
        statute_quota = max(1, limit // 3)
        rows = list(statutes[:statute_quota]) + list(cases[:limit - statute_quota])
        if len(rows) < limit:
            rows.extend(statutes[statute_quota:statute_quota + limit - len(rows)])
        if len(rows) < limit:
            rows.extend(cases[limit - statute_quota:limit - statute_quota + limit - len(rows)])
    return [{
        'id': f"{row['id']}:p{row['page_no']}",
        'kind': row['kind'], 'title': row['title'], 'court': row['court'],
        'citation': f"{row['citation']} · PDF page {row['page_no']}",
        'date': row['date'], 'url': f"{row['url']}#page={row['page_no']}",
        'summary': row['excerpt'], 'provenance': 'corpus',
        'matchType': 'corpus_excerpt', 'verification': 'unchecked',
        'sourceHash': row['sha256'], 'importedAt': row['imported_at'],
    } for row in rows]


def embedding_status(connection: sqlite3.Connection, model: str) -> dict:
    total = connection.execute("SELECT COUNT(*) FROM corpus_fts f JOIN corpus_documents d ON d.id=f.document_id WHERE d.review_status='approved'").fetchone()[0]
    indexed = connection.execute("SELECT COUNT(*) FROM corpus_embeddings e JOIN corpus_documents d ON d.id=e.document_id WHERE e.model=? AND d.review_status='approved'", (model,)).fetchone()[0]
    return {'totalPages': total, 'indexedPages': indexed, 'model': model}


def pages_pending_embeddings(connection: sqlite3.Connection, model: str, limit: int = 16) -> list[sqlite3.Row]:
    return connection.execute('''SELECT f.document_id, f.page_no, f.body, d.sha256
        FROM corpus_fts f JOIN corpus_documents d ON d.id=f.document_id
        LEFT JOIN corpus_embeddings e ON e.document_id=f.document_id AND e.page_no=f.page_no AND e.model=?
        WHERE e.document_id IS NULL AND d.review_status='approved' ORDER BY d.imported_at, f.document_id, CAST(f.page_no AS INTEGER) LIMIT ?''',
        (model, limit)).fetchall()


def save_embeddings(connection: sqlite3.Connection, model: str, rows: list[tuple[str, int, str, list[float]]]) -> None:
    now = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
    connection.executemany('''INSERT INTO corpus_embeddings(document_id,page_no,model,source_hash,vector,created_at)
        VALUES(?,?,?,?,?,?) ON CONFLICT(document_id,page_no,model) DO UPDATE SET source_hash=excluded.source_hash, vector=excluded.vector, created_at=excluded.created_at''',
        [(document_id, page_no, model, source_hash, json.dumps(vector, separators=(',', ':')), now)
         for document_id, page_no, source_hash, vector in rows])


def semantic_search(connection: sqlite3.Connection, vector: list[float], model: str, limit: int = 8) -> list[dict]:
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    scored = []
    for row in connection.execute('''SELECT e.*, f.body, f.title, f.citation, f.page_no, d.kind, d.court, d.date, d.url, d.sha256, d.imported_at
        FROM corpus_embeddings e JOIN corpus_fts f ON f.document_id=e.document_id AND f.page_no=e.page_no
        JOIN corpus_documents d ON d.id=e.document_id WHERE e.model=? AND d.review_status='approved' ''', (model,)):
        candidate = json.loads(row['vector'])
        candidate_norm = math.sqrt(sum(value * value for value in candidate)) or 1.0
        score = sum(a * b for a, b in zip(vector, candidate)) / (norm * candidate_norm)
        scored.append((score, row))
    results = []
    for score, row in sorted(scored, key=lambda item: item[0], reverse=True)[:limit]:
        results.append({'id': f"{row['document_id']}:p{row['page_no']}", 'kind': row['kind'], 'title': row['title'],
            'court': row['court'], 'citation': f"{row['citation']} · PDF page {row['page_no']}", 'date': row['date'],
            'url': f"{row['url']}#page={row['page_no']}", 'summary': row['body'][:520], 'provenance': 'corpus',
            'matchType': 'corpus_excerpt', 'retrieval': 'semantic', 'verification': 'unchecked', 'sourceHash': row['sha256'],
            'importedAt': row['imported_at'], 'semanticScore': round(score, 4)})
    return results


def hybrid_search(connection: sqlite3.Connection, query: str, vector: list[float] | None, model: str, limit: int = 8) -> tuple[list[dict], str]:
    lexical = search(connection, query, limit * 2)
    semantic = semantic_search(connection, vector, model, limit * 2) if vector else []
    if not semantic:
        return lexical[:limit], 'keyword'
    by_id = {item['id']: item for item in lexical}
    for item in semantic:
        by_id.setdefault(item['id'], item)
    lexical_rank = {item['id']: index for index, item in enumerate(lexical)}
    semantic_rank = {item['id']: index for index, item in enumerate(semantic)}
    ordered = sorted(by_id.values(), key=lambda item: 1 / (60 + lexical_rank.get(item['id'], 1000)) + 1 / (60 + semantic_rank.get(item['id'], 1000)), reverse=True)
    normalized_query = re.sub(r'[^a-z0-9]+', ' ', query.lower()).strip()
    exact = [item for item in lexical if (citation := re.sub(r'[^a-z0-9]+', ' ', str(item.get('citation', '')).split(' · PDF page ')[0].lower()).strip()) and citation in normalized_query]
    exact_ids = {item['id'] for item in exact}
    ordered = exact + [item for item in ordered if item['id'] not in exact_ids]
    statutes = [item for item in ordered if item['kind'] == 'statute']
    cases = [item for item in ordered if item['kind'] == 'case']
    mixed = statutes[:max(1, limit // 3)] + cases[:limit - max(1, limit // 3)]
    seen = {item['id'] for item in mixed}
    mixed.extend(item for item in ordered if item['id'] not in seen)
    return mixed[:limit], 'hybrid'

