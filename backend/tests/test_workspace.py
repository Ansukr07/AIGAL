import uuid


def test_profile_defaults_and_update(client):
    body = client.get("/api/profile").json()
    assert body == {"name": "", "firm": "", "practice_area": "", "jurisdiction": "India", "verified": False}
    new = {"name": "Meera Rao", "firm": "Rao Legal", "practice_area": "Consumer protection", "jurisdiction": "Karnataka"}
    saved = client.put("/api/profile", json=new).json()
    assert saved["name"] == "Meera Rao" and saved["verified"] is False
    assert client.get("/api/profile").json()["jurisdiction"] == "Karnataka"
    client.put("/api/profile", json={**new, "firm": "Rao & Co"})
    assert client.get("/api/profile").json()["firm"] == "Rao & Co"


def test_profile_validation(client):
    base = {"name": "A", "firm": "B", "practice_area": "C", "jurisdiction": "D"}
    assert client.put("/api/profile", json={**base, "name": ""}).status_code == 422
    assert client.put("/api/profile", json={**base, "firm": "   "}).status_code == 422
    assert client.put("/api/profile", json={"name": "A"}).status_code == 422


def test_leads_start_empty(client):
    assert client.get("/api/leads").json() == []


def test_lead_requires_consent(client):
    response = client.post("/api/leads", json={"summary": "My landlord kept the deposit", "consent": False})
    assert response.status_code == 403
    assert client.get("/api/leads").json() == []


def test_lead_create_list_update(client):
    created = client.post("/api/leads", json={"topic": "property", "summary": "My landlord kept the deposit", "lawyer": "Rhea Kapoor", "consent": True})
    assert created.status_code == 201
    lead = created.json()
    assert lead["status"] == "New"
    assert [l["id"] for l in client.get("/api/leads").json()] == [lead["id"]]
    updated = client.patch(f"/api/leads/{lead['id']}", json={"status": "Contacted"}).json()
    assert updated["status"] == "Contacted"
    assert client.patch(f"/api/leads/{lead['id']}", json={"status": "Bogus"}).status_code == 422
    assert client.patch(f"/api/leads/{uuid.uuid4()}", json={"status": "Closed"}).status_code == 404


def test_lead_validation(client):
    assert client.post("/api/leads", json={"summary": "short", "consent": True}).status_code == 422
    assert client.post("/api/leads", json={"summary": "x" * 2001, "consent": True}).status_code == 422
