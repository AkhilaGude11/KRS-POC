"""Shared API response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SuccessResponse(BaseModel):
    """Standard success envelope."""

    status: str = Field(default="success")
    message: str


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    status: str = Field(default="error")
    error: str
    traceId: str = Field(default="-")
