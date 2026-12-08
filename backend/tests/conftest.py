import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import corpus, main  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """API client backed by a throwaway data directory, so tests never touch backend/data."""
    monkeypatch.setattr(main, "ROOT", tmp_path)
    for key in ("GROQ_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    with main.db() as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS matters (id TEXT PRIMARY KEY, title TEXT, client TEXT, domain TEXT, status TEXT)")
        connection.execute("CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, name TEXT, size INTEGER)")
        connection.execute("CREATE TABLE IF NOT EXISTS research (id TEXT PRIMARY KEY, query TEXT, result TEXT)")
        connection.execute("CREATE TABLE IF NOT EXISTS saved_sources (id TEXT PRIMARY KEY, result TEXT NOT NULL)")
        corpus.ensure_schema(connection)
    return TestClient(main.app)


def make_pdf(text: str) -> bytes:
    """A tiny one-page PDF with a real text layer, for import tests."""
    safe = text.replace("\\", "").replace("(", "").replace(")", "")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
