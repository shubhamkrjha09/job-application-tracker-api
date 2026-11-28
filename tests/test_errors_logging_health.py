import logging
import re

from sqlalchemy.exc import OperationalError

from app.api.deps import get_current_user
from app.db.session import get_db
from app.main import app


def test_404_uses_error_shape_and_request_id(client):
    response = client.get("/applications/999999")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Application not found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_401_keeps_www_authenticate_header(anon_client):
    response = anon_client.get("/applications")
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"


def test_422_lists_the_fields_that_failed(client):
    response = client.post("/applications", json={"company": "", "role": "SDE", "job_url": "nope"})
    error = response.json()["error"]
    assert error["code"] == "unprocessable_content"
    assert {d["field"] for d in error["details"]} == {"company", "job_url"}


def test_request_id_is_generated(client):
    assert re.fullmatch(r"[0-9a-f]{32}", client.get("/").headers["X-Request-ID"])


def test_safe_incoming_request_id_is_kept(client):
    response = client.get("/", headers={"X-Request-ID": "lb-abc.123"})
    assert response.headers["X-Request-ID"] == "lb-abc.123"


def test_unsafe_incoming_request_id_is_replaced(client):
    response = client.get("/", headers={"X-Request-ID": "bad id\nwith newline"})
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_unhandled_error_returns_500_without_leaking_details(client, caplog):
    def boom():
        raise RuntimeError("secret internal detail")

    app.dependency_overrides[get_current_user] = boom
    try:
        response = client.get("/applications")
    finally:
        del app.dependency_overrides[get_current_user]

    assert response.status_code == 500
    assert response.json()["error"]["message"] == "Internal server error"
    assert "secret internal detail" not in response.text
    # ...but it is in the logs, tied to the request id, for whoever is on call.
    logged = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert logged and "secret internal detail" in caplog.text


def test_every_request_writes_one_access_log_line(client, caplog):
    caplog.set_level(logging.INFO, logger="app.access")
    response = client.get("/applications")
    lines = [r for r in caplog.records if r.name == "app.access"]
    assert len(lines) == 1
    line = lines[0]
    assert line.path == "/applications" and line.status == 200 and line.duration_ms >= 0
    assert response.headers["X-Request-ID"]


def test_health_ok(anon_client):
    response = anon_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_503_when_database_is_down(anon_client):
    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    response = anon_client.get("/health")
    assert response.status_code == 503
    assert response.json()["database"] == "unreachable"


def test_json_formatter_includes_request_id_and_extras():
    import json

    from app.core.logging import JsonFormatter

    record = logging.makeLogRecord({"name": "t", "levelname": "INFO", "msg": "hi", "path": "/x"})
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "hi" and entry["path"] == "/x" and "request_id" in entry


def test_pool_exhausted_returns_503_with_retry_after(client):
    from sqlalchemy.exc import TimeoutError as PoolTimeoutError

    def no_free_connection():
        raise PoolTimeoutError("QueuePool limit reached")

    app.dependency_overrides[get_current_user] = no_free_connection
    try:
        response = client.get("/applications")
    finally:
        del app.dependency_overrides[get_current_user]

    assert response.status_code == 503
    assert response.headers["retry-after"] == "2"
    assert response.json()["error"]["code"] == "service_unavailable"
