"""Structured (JSON) logging setup -- Phase 2.10 hardening (docs/backend/09-implementation-roadmap.md
"structured logging"). Stdlib-only: no new dependency for something `logging.Formatter` already does.
Every log line becomes one JSON object (timestamp, level, logger, message, plus any `extra=` fields
such as request_id), so logs are grep/parse-able once this runs behind a real log aggregator.
"""

import json
import logging
import sys
from datetime import datetime, timezone

_RESERVED = frozenset(logging.LogRecord(None, 0, "", 0, "", (), None).__dict__.keys())


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    # uvicorn's own loggers propagate to root by default already; just keep them from
    # double-formatting with their own (non-JSON) default handlers.
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # Third-party HTTP client libraries (httpcore/httpx, used transitively by huggingface_hub)
    # emit very chatty DEBUG-level connection tracing that has nothing to do with this app's own
    # request handling -- keep them quiet rather than drowning real logs in noise.
    for name in ("httpcore", "httpx", "httpx2", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)
