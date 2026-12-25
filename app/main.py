"""ESOF401 Notes Service - a small REST API used to practise packaging,
CI/CD and observability (metrics + logs).

Endpoints
---------
GET    /health          -> application status (used by Docker healthcheck)
GET    /notes           -> list all notes
POST   /notes           -> create a note   {"title": "...", "body": "..."}
GET    /notes/<id>      -> get one note
DELETE /notes/<id>      -> delete one note
GET    /slow            -> deliberately slow endpoint (for latency demo)
GET    /metrics         -> Prometheus metrics
"""
import logging
import os
import random
import sys
import threading
import time
import uuid
from datetime import datetime, timezone

from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from werkzeug.exceptions import HTTPException

from app.json_logging import JsonFormatter

APP_NAME = "notes-service"
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
STUDENT_NAME = os.getenv("STUDENT_NAME", "EMAD ADEL YAHYA ALYAN")
STUDENT_ID = os.getenv("STUDENT_ID", "20222022661")
START_TIME = time.time()


# --------------------------------------------------------------------------
# Structured JSON logging
# --------------------------------------------------------------------------
def build_logger():
    logger = logging.getLogger(APP_NAME)
    logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    logger.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)  # containers log to stdout
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False
    return logger


log = build_logger()
logging.getLogger("werkzeug").setLevel(logging.ERROR)  # avoid duplicate access logs

# --------------------------------------------------------------------------
# Prometheus metrics
# --------------------------------------------------------------------------
REQUEST_COUNT = Counter(
    "http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
NOTES_TOTAL = Gauge("notes_stored", "Number of notes currently stored")

# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------
app = Flask(__name__)
_notes = {}
_lock = threading.Lock()


@app.before_request
def start_timer():
    g.start = time.perf_counter()
    g.request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))


@app.after_request
def record_request(response):
    if request.path == "/metrics":  # do not measure the scraper itself
        return response
    duration = time.perf_counter() - g.start
    endpoint = request.url_rule.rule if request.url_rule else "unknown"
    REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
    REQUEST_LATENCY.labels(request.method, endpoint).observe(duration)

    fields = {
        "request_id": g.request_id,
        "method": request.method,
        "path": request.path,
        "status": response.status_code,
        "duration_ms": round(duration * 1000, 2),
    }
    if response.status_code >= 500:
        log.error("request failed", extra={"fields": fields})
    elif response.status_code >= 400:
        log.warning("client error", extra={"fields": fields})
    else:
        log.info("request completed", extra={"fields": fields})
    response.headers["X-Request-ID"] = g.request_id
    return response


@app.get("/health")
def health():
    return jsonify(
        status="ok",
        service=APP_NAME,
        version=APP_VERSION,
        uptime_seconds=round(time.time() - START_TIME, 1),
        notes=len(_notes),
        owner=f"{STUDENT_NAME} ({STUDENT_ID})",
    )


@app.get("/notes")
def list_notes():
    with _lock:
        return jsonify(list(_notes.values()))


@app.post("/notes")
def create_note():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title:
        return jsonify(error="field 'title' is required"), 400
    note = {
        "id": str(uuid.uuid4())[:8],
        "title": title,
        "body": str(data.get("body", "")),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _lock:
        _notes[note["id"]] = note
        NOTES_TOTAL.set(len(_notes))
    log.info("note created", extra={"fields": {"note_id": note["id"]}})
    return jsonify(note), 201


@app.get("/notes/<note_id>")
def get_note(note_id):
    note = _notes.get(note_id)
    if note is None:
        return jsonify(error="note not found"), 404
    return jsonify(note)


@app.delete("/notes/<note_id>")
def delete_note(note_id):
    with _lock:
        note = _notes.pop(note_id, None)
        NOTES_TOTAL.set(len(_notes))
    if note is None:
        return jsonify(error="note not found"), 404
    log.info("note deleted", extra={"fields": {"note_id": note_id}})
    return "", 204


@app.get("/slow")
def slow():
    """Simulates a slow downstream call; fails ~20% of the time."""
    delay = random.uniform(0.5, 2.0)
    time.sleep(delay)
    if random.random() < 0.2:
        log.error("simulated downstream timeout", extra={"fields": {"delay_s": round(delay, 2)}})
        return jsonify(error="downstream service timeout"), 503
    return jsonify(message="slow operation finished", delay_seconds=round(delay, 2))


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


@app.errorhandler(Exception)
def handle_unexpected(err):
    if isinstance(err, HTTPException):  # 404/405 etc. keep their own status
        return jsonify(error=err.description), err.code
    log.exception("unhandled exception")
    return jsonify(error="internal server error"), 500


log.info("application starting", extra={"fields": {"version": APP_VERSION, "owner": STUDENT_NAME}})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
