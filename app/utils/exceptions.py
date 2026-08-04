"""Application exception types and handlers."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class KRSServiceError(Exception):
    """Base service error."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class VectorDatabaseError(KRSServiceError):
    """Raised when vector database operations fail."""

    def __init__(self, message: str = "Vector database unavailable") -> None:
        super().__init__(message=message, status_code=503)


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers."""

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid request"},
        )

    @app.exception_handler(KRSServiceError)
    async def krs_service_error_handler(request: Request, exc: KRSServiceError) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "-")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "Internal Server Error",
                "traceId": trace_id,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "-")
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal Server Error",
                "traceId": trace_id,
            },
        )
