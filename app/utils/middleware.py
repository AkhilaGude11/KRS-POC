"""HTTP middleware for request tracing and timing."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.utils.logging import company_id_var, get_logger, log_event, request_id_var, trace_id_var

logger = get_logger(__name__)


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Attach request identifiers and log processing time."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        trace_id = request.headers.get("X-Trace-ID") or request_id
        company_id = request.headers.get("X-Company-ID") or "-"

        request_id_var.set(request_id)
        trace_id_var.set(trace_id)
        company_id_var.set(company_id)

        request.state.request_id = request_id
        request.state.trace_id = trace_id
        request.state.company_id = company_id

        request_timestamp = _utc_timestamp()
        start = time.perf_counter()

        log_event(
            logger,
            "request_started",
            method=request.method,
            path=request.url.path,
            traceId=trace_id,
            request_id=request_id,
            company_id=company_id,
            request_timestamp=request_timestamp,
        )

        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        response_timestamp = _utc_timestamp()

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Trace-ID"] = trace_id

        log_event(
            logger,
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=str(response.status_code),
            traceId=trace_id,
            request_id=request_id,
            company_id=company_id,
            request_timestamp=request_timestamp,
            response_timestamp=response_timestamp,
            processing_time_ms=str(elapsed_ms),
        )
        return response
