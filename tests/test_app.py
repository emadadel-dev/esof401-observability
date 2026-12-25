import pytest

from app.main import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_health_returns_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_create_get_and_delete_note(client):
    res = client.post("/notes", json={"title": "Exam", "body": "Study Docker"})
    assert res.status_code == 201
    note_id = res.get_json()["id"]

    assert client.get(f"/notes/{note_id}").get_json()["title"] == "Exam"
    assert any(n["id"] == note_id for n in client.get("/notes").get_json())

    assert client.delete(f"/notes/{note_id}").status_code == 204
    assert client.get(f"/notes/{note_id}").status_code == 404


def test_create_note_without_title_is_rejected(client):
    res = client.post("/notes", json={"body": "no title"})
    assert res.status_code == 400


def test_unknown_route_returns_404(client):
    assert client.get("/does-not-exist").status_code == 404


def test_metrics_endpoint_exposes_request_counter(client):
    client.get("/health")
    body = client.get("/metrics").get_data(as_text=True)
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body


def test_request_id_is_echoed(client):
    res = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert res.headers["X-Request-ID"] == "abc-123"


def test_slow_endpoint_can_fail_with_503(client, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main.time, "sleep", lambda s: None)      # no real waiting in tests
    monkeypatch.setattr(main.random, "random", lambda: 0.0)      # force the failure branch
    assert client.get("/slow").status_code == 503
    monkeypatch.setattr(main.random, "random", lambda: 0.99)     # force the success branch
    assert client.get("/slow").status_code == 200


def test_logs_are_json_with_level(capsys):
    import json
    import logging
    from app.json_logging import JsonFormatter
    record = logging.LogRecord("t", logging.WARNING, __file__, 1, "hello", None, None)
    record.fields = {"status": 404}
    line = json.loads(JsonFormatter().format(record))
    assert line["level"] == "warning"
    assert line["message"] == "hello"
    assert line["status"] == 404
    assert "student_id" in line
