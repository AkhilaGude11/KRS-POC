"""Staleness API schemas — FDD §7.5."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.common import SuccessResponse


class SourceChangeRequest(BaseModel):
    """Active staleness notification from Integration Plane."""

    traceId: str = Field(..., min_length=1, max_length=128)
    document_id: str | None = Field(default=None, max_length=20)
    document_name: str | None = Field(default=None, max_length=255)
    source_reference: str | None = Field(default=None, max_length=255)


class SourceChangeResponse(SuccessResponse):
    """Acknowledgement of active source change registration."""

    traceId: str
    document_id: str
    staleness_flag: bool = True
    detection_mode: str = "active"
