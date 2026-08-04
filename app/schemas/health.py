"""Health check schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Service health response."""

    status: str = Field(default="healthy")
