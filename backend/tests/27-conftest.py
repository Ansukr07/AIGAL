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
