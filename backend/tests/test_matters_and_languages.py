from uuid import uuid4

from app import corpus, main


def _matter(client, title="Refund dispute"):
    return client.post("/api/matters", json={"title": title, "client": "Asha", "domain": "Consumer"}).json()


def _doc(client, name="notice.txt"):
    return client.post("/api/documents", files={"file": (name, b"hello notice", "text/plain")}).json()


def test_matter_update_changes_fields(client):
    m = _matter(client)
    r = client.patch(f"/api/matters/{m['id']}", json={"title": " New title ", "status": "Closed"})
    assert r.status_code == 200
    assert r.json()["title"] == "New title" and r.json()["status"] == "Closed" and r.json()["client"] == "Asha"
    assert client.get("/api/matters").json()[0]["status"] == "Closed"


def test_matter_update_validation(client):
    m = _matter(client)
    assert client.patch(f"/api/matters/{m['id']}", json={}).status_code == 422
    assert client.patch(f"/api/matters/{m['id']}", json={"title": "  "}).status_code == 422
    assert client.patch(f"/api/matters/{m['id']}", json={"status": "Won"}).status_code == 422
    assert client.patch(f"/api/matters/{uuid4()}", json={"title": "x"}).status_code == 404
    assert client.patch("/api/matters/demo-1", json={"title": "x"}).status_code == 422


def test_document_link_and_unlink(client):
    m, d = _matter(client), _doc(client)
    r = client.put(f"/api/documents/{d['id']}/matter", json={"matterId": m["id"]})
    assert r.status_code == 200 and r.json()["matter_id"] == m["id"]
    assert client.get("/api/documents").json()[0]["matter_id"] == m["id"]
    r = client.put(f"/api/documents/{d['id']}/matter", json={"matterId": None})
    assert r.json()["matter_id"] is None


def test_document_link_errors(client):
    m, d = _matter(client), _doc(client)
    assert client.put(f"/api/documents/{d['id']}/matter", json={"matterId": str(uuid4())}).status_code == 404
    assert client.put(f"/api/documents/{uuid4()}/matter", json={"matterId": m["id"]}).status_code == 404
    assert client.put(f"/api/documents/{d['id']}/matter", json={"matterId": "demo-1"}).status_code == 422


def test_existing_database_gets_matter_column(client):
    with main.db() as connection:
        main.ensure_document_columns(connection)
        main.ensure_document_columns(connection)  # safe to run twice
        columns = [row[1] for row in connection.execute("PRAGMA table_info(documents)")]
    assert columns.count("matter_id") == 1


def test_tokenizer_keeps_hindi_and_kannada_words(client):
    with main.db() as connection:
        connection.execute("INSERT INTO corpus_documents (id,kind,title,court,citation,url,date,sha256,page_count,indexed_pages,imported_at,review_status) VALUES ('d','statute','Hindi note','Gov','C','https://x.gov.in/a','','h',1,1,'now','approved')")
        connection.execute("INSERT INTO corpus_documents (id,kind,title,court,citation,url,date,sha256,page_count,indexed_pages,imported_at,review_status) VALUES ('k','statute','Kannada note','Gov','C','https://x.gov.in/b','','k',1,1,'now','approved')")
        connection.execute("INSERT INTO corpus_fts (document_id,title,citation,body,page_no) VALUES ('d','Hindi note','C','उपभोक्ता रिफंड अधिकार',1)")
        connection.execute("INSERT INTO corpus_fts (document_id,title,citation,body,page_no) VALUES ('k','Kannada note','C','ಗ್ರಾಹಕ ಮರುಪಾವತಿ ಹಕ್ಕು',1)")
        hindi = corpus.search(connection, "रिफंड अधिकार")
        assert [row['id'] for row in hindi] == ['d:p1']
        kannada = corpus.search(connection, "ಗ್ರಾಹಕ ಮರುಪಾವತಿ")
        assert [row['id'] for row in kannada] == ['k:p1']
        assert corpus.search(connection, "ಅಪರಿಚಿತ") == []


def test_research_says_english_only_when_no_match(client):
    for query in ("मुझे रिफंड चाहिए", "ಮರುಪಾವತಿ ಬೇಕು"):
        r = client.post("/api/research", json={"query": query, "role": "user"})
        assert r.status_code == 200, r.text
        assert r.json()["summary"].startswith("Legal sources are searchable in English only for now.")
    r = client.post("/api/research", json={"query": "refund for a defective phone", "role": "user"})
    assert "English only" not in r.json()["summary"]
