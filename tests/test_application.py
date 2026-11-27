def test_create_application(client):
    response = client.post("/applications", json={"company": "Google", "role": "SDE"})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "Applied"
    assert body["created_at"] and body["updated_at"]
    assert body["applied_on"] is not None  # filled by the database default


def test_create_with_details(client):
    payload = {
        "company": "Zepto",
        "role": "Backend Engineer",
        "applied_on": "2026-11-20",
        "job_url": "https://example.com/jobs/123",
        "notes": "Referral from a BIT alum",
    }
    body = client.post("/applications", json=payload).json()
    assert body["applied_on"] == "2026-11-20"
    assert body["job_url"] == "https://example.com/jobs/123"
    assert body["notes"] == "Referral from a BIT alum"


def test_create_rejects_bad_url(client):
    response = client.post("/applications", json={"company": "A", "role": "B", "job_url": "not-a-url"})
    assert response.status_code == 422


def test_patch_only_changes_sent_fields(client):
    created = client.post("/applications", json={"company": "A", "role": "B", "notes": "keep me"}).json()
    response = client.patch(f"/applications/{created['id']}", json={"status": "Interview"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "Interview"
    assert body["notes"] == "keep me"


def test_patch_with_empty_body_is_rejected(client):
    created = client.post("/applications", json={"company": "A", "role": "B"}).json()
    assert client.patch(f"/applications/{created['id']}", json={}).status_code == 422


def test_patch_rejects_unknown_status(client):
    created = client.post("/applications", json={"company": "A", "role": "B"}).json()
    assert client.patch(f"/applications/{created['id']}", json={"status": "Ghosted"}).status_code == 422


def test_filter_by_status(client):
    a = client.post("/applications", json={"company": "A", "role": "B"}).json()
    client.post("/applications", json={"company": "C", "role": "D"})
    client.patch(f"/applications/{a['id']}", json={"status": "Offer"})
    offers = client.get("/applications", params={"status": "Offer"}).json()
    assert [o["company"] for o in offers] == ["A"]


def test_get_missing_returns_404(client):
    assert client.get("/applications/999999").status_code == 404
