"""Structured logging utilities."""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from typing import Any

from app.config import get_settings

trace_id_var: ContextVar[str] = ContextVar("trace_id", default="-")
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
company_id_var: ContextVar[str] = ContextVar("company_id", default="-")


class RequestContextFilter(logging.Filter):
    """Inject request context fields into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = trace_id_var.get()
        record.request_id = request_id_var.get()
        record.company_id = company_id_var.get()
        return True


def configure_logging() -> None:
    """Configure structured logging once for the application."""
    settings = get_settings()
    root = logging.getLogger("krs")
    if root.handlers:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt=(
                '{"timestamp":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s",'
                '"traceId":"%(trace_id)s","request_id":"%(request_id)s",'
                '"company_id":"%(company_id)s","message":"%(message)s"}'
            ),
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    handler.addFilter(RequestContextFilter())
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a structured logger."""
    configure_logging()
    return logging.getLogger(f"krs.{name}")


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    """Emit a structured event log line."""
    payload = ", ".join(f'"{key}":"{value}"' for key, value in fields.items())
    logger.info("%s {%s}", event, payload)
