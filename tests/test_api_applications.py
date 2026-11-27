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
    offers = client.get("/applications", params={"status": "Offer"}).json()["items"]
    assert [o["company"] for o in offers] == ["A"]


def test_get_missing_returns_404(client):
    assert client.get("/applications/999999").status_code == 404


def test_root(client):
    assert client.get("/").status_code == 200


def test_list_is_empty_at_start(client):
    # Proves rollback isolation: rows created by other tests are not visible here.
    assert client.get("/applications").json()["items"] == []


def test_get_by_id(client):
    created = client.post("/applications", json={"company": "A", "role": "B"}).json()
    response = client.get(f"/applications/{created['id']}")
    assert response.status_code == 200
    assert response.json()["company"] == "A"


def test_create_rejects_empty_company(client):
    assert client.post("/applications", json={"company": "", "role": "B"}).status_code == 422


def test_create_rejects_missing_role(client):
    assert client.post("/applications", json={"company": "A"}).status_code == 422


def test_create_rejects_too_long_company(client):
    assert client.post("/applications", json={"company": "x" * 201, "role": "B"}).status_code == 422


def test_create_ignores_client_status(client):
    # New applications always start as Applied, whatever the client sends.
    body = client.post("/applications", json={"company": "A", "role": "B", "status": "Offer"}).json()
    assert body["status"] == "Applied"


def test_patch_missing_returns_404(client):
    assert client.patch("/applications/999999", json={"status": "Offer"}).status_code == 404


def test_patch_updates_updated_at(client):
    created = client.post("/applications", json={"company": "A", "role": "B"}).json()
    updated = client.patch(f"/applications/{created['id']}", json={"notes": "called HR"}).json()
    assert updated["updated_at"] >= created["updated_at"]


def test_delete_then_get_returns_404(client):
    created = client.post("/applications", json={"company": "A", "role": "B"}).json()
    assert client.delete(f"/applications/{created['id']}").status_code == 200
    assert client.get(f"/applications/{created['id']}").status_code == 404


def test_delete_missing_returns_404(client):
    assert client.delete("/applications/999999").status_code == 404


def test_filter_rejects_unknown_status(client):
    assert client.get("/applications", params={"status": "Ghosted"}).status_code == 422
