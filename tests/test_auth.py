from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings


def test_register_returns_user_without_password(anon_client):
    response = anon_client.post(
        "/auth/register", json={"email": "New@Example.com", "password": "password123"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new@example.com"  # stored lower-case
    assert "password" not in body and "hashed_password" not in body


def test_register_duplicate_email_is_409(anon_client):
    payload = {"email": "dup@example.com", "password": "password123"}
    anon_client.post("/auth/register", json=payload)
    assert anon_client.post("/auth/register", json=payload).status_code == 409


def test_register_rejects_short_password(anon_client):
    response = anon_client.post("/auth/register", json={"email": "a@example.com", "password": "short"})
    assert response.status_code == 422


def test_register_rejects_bad_email(anon_client):
    response = anon_client.post("/auth/register", json={"email": "not-an-email", "password": "password123"})
    assert response.status_code == 422


def test_login_wrong_password_is_401(anon_client):
    anon_client.post("/auth/register", json={"email": "c@example.com", "password": "password123"})
    response = anon_client.post("/auth/login", data={"username": "c@example.com", "password": "wrong-pass"})
    assert response.status_code == 401


def test_login_unknown_email_is_401(anon_client):
    response = anon_client.post(
        "/auth/login", data={"username": "nobody@example.com", "password": "password123"}
    )
    assert response.status_code == 401


def test_me_returns_current_user(client):
    assert client.get("/auth/me").json()["email"] == "alice@example.com"


def test_applications_require_token(anon_client):
    response = anon_client.get("/applications")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_garbage_token_is_401(anon_client):
    anon_client.headers["Authorization"] = "Bearer not-a-jwt"
    assert anon_client.get("/applications").status_code == 401


def test_expired_token_is_401(anon_client):
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    anon_client.headers["Authorization"] = f"Bearer {expired}"
    assert anon_client.get("/applications").status_code == 401


def test_token_signed_with_other_secret_is_401(anon_client):
    forged = jwt.encode({"sub": "1"}, "attacker-secret-" + "y" * 40, algorithm="HS256")
    anon_client.headers["Authorization"] = f"Bearer {forged}"
    assert anon_client.get("/applications").status_code == 401


def test_users_only_see_their_own_applications(client, other_client):
    client.post("/applications", json={"company": "AliceCo", "role": "SDE"})
    other_client.post("/applications", json={"company": "BobCo", "role": "SDE"})
    assert [a["company"] for a in client.get("/applications").json()["items"]] == ["AliceCo"]
    assert [a["company"] for a in other_client.get("/applications").json()["items"]] == ["BobCo"]


def test_cannot_read_change_or_delete_another_users_application(client, other_client):
    alice_app = client.post("/applications", json={"company": "AliceCo", "role": "SDE"}).json()
    url = f"/applications/{alice_app['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"status": "Rejected"}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert client.get(url).json()["status"] == "Applied"  # untouched


def test_short_jwt_secret_is_rejected():
    import pytest
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(jwt_secret="too-short")
