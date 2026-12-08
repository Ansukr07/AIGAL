import uuid

SOURCE = {
    "kind": "statute",
    "title": "Consumer Protection Act, 2019",
    "court": "Parliament of India",
    "citation": "Act 35 of 2019",
    "url": "https://www.indiacode.nic.in/example",
    "date": "2019-08-09",
}


def test_health_without_keys(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["ai_connected"] is False


def test_health_reports_ai_when_key_set(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    assert client.get("/api/health").json()["ai_connected"] is True


# matters
def test_create_and_list_matter(client):
    response = client.post("/api/matters", json={"title": "Refund dispute", "client": "A. Rao"})
    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "Active"
    assert created["domain"] == "Consumer protection"
    uuid.UUID(created["id"])
    assert [m["id"] for m in client.get("/api/matters").json()] == [created["id"]]


def test_matters_newest_first(client):
    first = client.post("/api/matters", json={"title": "One", "client": "c"}).json()
    second = client.post("/api/matters", json={"title": "Two", "client": "c"}).json()
    assert [m["id"] for m in client.get("/api/matters").json()] == [second["id"], first["id"]]


def test_matter_validation(client):
    assert client.post("/api/matters", json={"title": "", "client": "c"}).status_code == 422
    assert client.post("/api/matters", json={"title": "t"}).status_code == 422
    assert client.post("/api/matters", json={"title": "x" * 201, "client": "c"}).status_code == 422


# documents
def test_upload_txt_and_list(client):
    response = client.post("/api/documents", files={"file": ("notice.txt", b"Pay 5000 by 12/01/2026", "text/plain")})
    assert response.status_code == 201
    doc = response.json()
    assert doc["name"] == "notice.txt" and doc["size"] == 22
    assert client.get("/api/documents").json()[0]["id"] == doc["id"]
    assert client.get(f"/api/documents/{doc['id']}/file").content == b"Pay 5000 by 12/01/2026"
    assert client.get(f"/api/documents/{doc['id']}/preview").status_code == 200


def test_upload_rejects_bad_type(client):
    response = client.post("/api/documents", files={"file": ("virus.exe", b"x", "application/octet-stream")})
    assert response.status_code == 400


def test_upload_rejects_over_10mb(client):
    big = b"a" * (10 * 1024 * 1024 + 1)
    assert client.post("/api/documents", files={"file": ("big.txt", big, "text/plain")}).status_code == 413


def test_upload_strips_path_from_name(client):
    doc = client.post("/api/documents", files={"file": ("../../evil.txt", b"hi", "text/plain")}).json()
    assert doc["name"] == "evil.txt"


def test_unknown_document_404(client):
    assert client.get(f"/api/documents/{uuid.uuid4()}/preview").status_code == 404
    assert client.get(f"/api/documents/{uuid.uuid4()}/file").status_code == 404
    assert client.get("/api/documents/not-a-uuid/file").status_code == 422


# research
def test_research_public_plan(client):
    body = client.post("/api/research", json={"query": "My phone refund was refused", "role": "user"}).json()
    assert body["demo"] is True
    assert len(body["steps"]) == 4
    assert body["sources"] == []
    assert body["status"] == "Awaiting verified knowledge base"
    assert "cannot yet" in body["summary"]


def test_research_lawyer_plan_differs(client):
    pub = client.post("/api/research", json={"query": "consumer refund rules", "role": "user"}).json()
    law = client.post("/api/research", json={"query": "consumer refund rules"}).json()
    assert pub["steps"] != law["steps"]


def test_research_validation(client):
    assert client.post("/api/research", json={"query": "hi"}).status_code == 422
    assert client.post("/api/research", json={"query": "x" * 5001}).status_code == 422


def test_research_save_and_list(client):
    saved = client.post("/api/research/save", json={"query": "defective product remedy"})
    assert saved.status_code == 201
    listed = client.get("/api/research").json()
    assert [r["id"] for r in listed] == [saved.json()["id"]]


def test_research_does_not_persist_unless_saved(client):
    client.post("/api/research", json={"query": "defective product remedy"})
    assert client.get("/api/research").json() == []


# saved sources
def test_save_and_list_source(client):
    response = client.post("/api/saved-sources", json=SOURCE)
    assert response.status_code == 201
    item = response.json()
    assert item["provenance"] == "lawyer"
    assert client.get("/api/saved-sources").json()[0]["id"] == item["id"]


def test_source_requires_https(client):
    assert client.post("/api/saved-sources", json={**SOURCE, "url": "http://example.com"}).status_code == 422
    assert client.post("/api/saved-sources", json={**SOURCE, "url": "not a url"}).status_code == 422


def test_source_validation(client):
    assert client.post("/api/saved-sources", json={**SOURCE, "kind": "blog"}).status_code == 422
    assert client.post("/api/saved-sources", json={**SOURCE, "date": "09-08-2019"}).status_code == 422
    assert client.post("/api/saved-sources", json={**SOURCE, "title": ""}).status_code == 422


# user-side agents
def test_guide_consumer_question(client):
    body = client.post("/api/guide", json={"message": "My phone seller refused a refund for a defective phone"}).json()
    assert body["intent"] == "guidance" and body["topic"] == "consumer"
    assert body["guidance"]["steps"] and body["guidance"]["sources"] == []
    assert body["questions"]  # missing date/place/amount are asked about
    assert body["sample"] is True
    assert {m["profile"]["name"] for m in body["matches"]} >= {"Rhea Kapoor"}
    assert all("not verified" in " ".join(m["reasons"]) for m in body["matches"])


def test_guide_find_lawyer_intent(client):
    body = client.post("/api/guide", json={"message": "Please find me a lawyer for a consumer refund case", "city": "Delhi"}).json()
    assert body["intent"] == "find_lawyer"
    assert body["matches"][0]["score"] >= body["matches"][-1]["score"]


def test_guide_vague_message_asks_questions(client):
    body = client.post("/api/guide", json={"message": "something happened to me"}).json()
    assert body["intent"] == "clarify" and body["questions"]


def test_guide_validation(client):
    assert client.post("/api/guide", json={"message": "hi"}).status_code == 422
    assert client.post("/api/guide", json={}).status_code == 422


def test_guide_unavailable_without_agents(client, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "USER_SIDE_DIR", main.Path("/nonexistent"))
    monkeypatch.delitem(main.sys.modules, "aigal_user_side", raising=False)
    assert client.post("/api/guide", json={"message": "refund for defective phone"}).status_code == 503
