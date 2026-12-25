"""JSON log formatter shared by the application and the gunicorn server."""
import json
import logging
import os
from datetime import datetime, timezone

APP_NAME = "notes-service"
STUDENT_ID = os.getenv("STUDENT_ID", "20222022661")


class JsonFormatter(logging.Formatter):
    """Formats every log record as one JSON line (easy to parse in Loki)."""

    def format(self, record):
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "service": APP_NAME,
            "student_id": STUDENT_ID,
        }
        # extra={"fields": {...}} adds context such as path, status, duration
        if hasattr(record, "fields"):
            entry.update(record.fields)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)
