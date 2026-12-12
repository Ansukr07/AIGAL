import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import corpus, main  # noqa: E402
from scripts import import_corpus  # noqa: E402
from conftest import make_pdf  # noqa: E402


def entry(tmp_path, name="a.pdf", text="Consumer complaint limitation", **over):
    data = make_pdf(text)
    (tmp_path / name).write_bytes(data)
    item = {"title": "Test Act", "kind": "statute", "court": "Government", "citation": "Act 1",
            "url": "https://consumeraffairs.gov.in/" + name, "sha256": corpus.fingerprint(data), "file": name}
    item.update(over)
    return item


def manifest(tmp_path, *items):
    path = tmp_path / "m.json"
    path.write_text(json.dumps(list(items)))
    return path


def test_imports_verified_files_and_skips_repeats(client, tmp_path, monkeypatch):
    m = manifest(tmp_path, entry(tmp_path))
    first = import_corpus.run(m, cache=tmp_path / "c")
    assert first[0][1].startswith("indexed 1/1")
    assert import_corpus.run(m, cache=tmp_path / "c")[0][1] == "already indexed"
    with main.db() as connection:
        document_id = connection.execute("SELECT id FROM corpus_documents").fetchone()["id"]
        assert corpus.search(connection, "limitation") == []  # imported sources stay out of search until reviewed
    monkeypatch.setenv("AIGAL_ADMIN_TOKEN", "test-admin-token")
    reviewed = client.post(f"/api/corpus/{document_id}/review", json={"status": "approved"},
                           headers={"Authorization": "Bearer test-admin-token"})
    assert reviewed.status_code == 200
    with main.db() as connection:
        assert corpus.search(connection, "limitation")


def test_hash_mismatch_is_not_indexed(client, tmp_path):
    m = manifest(tmp_path, entry(tmp_path, sha256="0" * 64))
    status = import_corpus.run(m, cache=tmp_path / "c")[0][1]
    assert status.startswith("HASH MISMATCH")
    with main.db() as connection:
        assert connection.execute("SELECT count(*) FROM corpus_documents").fetchone()[0] == 0


def test_unofficial_url_and_missing_fields_are_rejected(client, tmp_path):
    m = manifest(tmp_path, entry(tmp_path, url="https://example.com/a.pdf"), entry(tmp_path, name="b.pdf", citation=""))
    results = import_corpus.run(m, cache=tmp_path / "c")
    assert "allowlist" in results[0][1] and "missing field" in results[1][1]


def test_dry_run_writes_nothing(client, tmp_path):
    m = manifest(tmp_path, entry(tmp_path))
    assert import_corpus.run(m, dry_run=True, cache=tmp_path / "c")[0][1].startswith("OK (dry run)")
    with main.db() as connection:
        assert connection.execute("SELECT count(*) FROM corpus_documents").fetchone()[0] == 0


def test_cli_exit_code_reflects_problems(client, tmp_path, capsys):
    good = manifest(tmp_path, entry(tmp_path))
    assert import_corpus.cli([str(good)]) == 0
    bad = manifest(tmp_path, entry(tmp_path, sha256="1" * 64))
    assert import_corpus.cli([str(bad)]) == 1
    assert "problem" in capsys.readouterr().out


def test_shipped_manifest_is_complete_and_official():
    items = import_corpus.load_manifest(Path(import_corpus.__file__).with_name("corpus_manifest.json"))
    assert len(items) >= 9
    for item in items:
        assert import_corpus.check_entry(item) is None, item["title"]
        assert len(item["sha256"]) == 64
