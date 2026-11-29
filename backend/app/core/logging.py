from __future__ import annotations

import contextvars
import json
import logging
from datetime import datetime, timezone

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
user_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("user_id", default=None)
folio_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("operation_folio", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            "user_id": user_id_var.get(),
            "operation_folio": folio_var.get(),
        }
        latency = getattr(record, "latency_ms", None)
        if latency is not None:
            payload["latency_ms"] = latency
        status = getattr(record, "status_code", None)
        if status is not None:
            payload["status_code"] = status
        path = getattr(record, "path", None)
        if path is not None:
            payload["path"] = path
        method = getattr(record, "method", None)
        if method is not None:
            payload["method"] = method
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if getattr(configure_logging, "_ready", False):
        root.setLevel(level)
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    configure_logging._ready = True  # type: ignore[attr-defined]
