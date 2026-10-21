def test_create_application(client):
    response = client.post("/applications", json={"company": "Google", "role": "SDE"})
    assert response.status_code == 201
    assert response.json()["status"] == "Applied"