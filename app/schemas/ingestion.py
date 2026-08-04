"""Ingestion API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import SuccessResponse


class IngestSuccessResponse(SuccessResponse):
    """Successful document ingestion response."""

    document_id: str
    version_id: str
    chunks_stored: int
    modality_counts: dict[str, int] = Field(default_factory=dict)


class IngestResult(BaseModel):
    """Internal ingestion result from legacy pipeline."""

    document_id: str
    version_id: str
    chunks_stored: int
    modality_counts: dict[str, Any] = Field(default_factory=dict)
    message: str
