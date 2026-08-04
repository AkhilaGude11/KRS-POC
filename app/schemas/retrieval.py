"""Retrieval API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class RetrievalRequest(BaseModel):
    """Runtime retrieval request from Orchestrator / QMentisAI platform."""

    traceId: str = Field(..., min_length=1, max_length=128)
    company_id: str = Field(..., min_length=1, max_length=128)
    query: str = Field(..., min_length=1, max_length=10_000)
    top_k: int = Field(default=5, ge=1, le=50)


class OrchestratorStalenessCounts(BaseModel):
    """Staleness count breakdown for orchestrator contract."""

    Current: int = 0
    Outdated: int = 0
    Unknown: int = 0


class OrchestratorCompositeStaleness(BaseModel):
    """Composite staleness summary for CAS/TGS propagation."""

    overall: str
    counts: OrchestratorStalenessCounts


class OrchestratorRetrievalResultItem(BaseModel):
    """Single retrieved chunk for orchestrator consumers."""

    document_id: str
    chunk_id: str
    content: str
    score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    staleness: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class OrchestratorKRSContext(BaseModel):
    """Knowledge context returned to CAS/TGS via orchestrator contract."""

    query: str
    context_confidence: float = Field(ge=0.0, le=1.0)
    composite_staleness: OrchestratorCompositeStaleness
    composite_context: str
    results: list[OrchestratorRetrievalResultItem]


class OrchestratorRetrievalResponse(BaseModel):
    """Standardized runtime retrieval response for Orchestrator integration."""

    traceId: str
    krsContext: OrchestratorKRSContext

    @field_validator("krsContext")
    @classmethod
    def validate_context_confidence(cls, value: OrchestratorKRSContext) -> OrchestratorKRSContext:
        if not 0.0 <= value.context_confidence <= 1.0:
            raise ValueError("context_confidence must be between 0.0 and 1.0")
        return value


# Legacy platform schemas (retained for /retrieve backward compatibility)
class Provenance(BaseModel):
    """Knowledge provenance metadata."""

    document_id: str = ""
    source: str = ""
    document_name: str | None = None
    version_id: str | None = None
    modality: str | None = None


class RetrievalResultItem(BaseModel):
    """Single retrieved knowledge item for platform consumers."""

    tier: str
    confidence: float = Field(ge=0.0, le=1.0)
    staleness: str
    staleness_flag: bool = False
    detection_mode: str = "none"
    provenance: Provenance
    document: str | None = None
    distance: float | None = None
    media_url: str | None = None


class StalenessCounts(BaseModel):
    """Staleness count breakdown."""

    Current: int = 0
    Stale: int = 0
    Outdated: int = 0
    Unknown: int = 0


class CompositeStaleness(BaseModel):
    """Composite staleness summary for CAS/TGS propagation."""

    overall: str
    staleness_flag: bool = Field(
        description="True when any retrieved element is stale — CAS tightens autonomy envelope"
    )
    counts: StalenessCounts


class KRSContext(BaseModel):
    """Knowledge context returned to CAS/TGS."""

    query: str
    context_confidence: float = Field(ge=0.0, le=1.0)
    composite_staleness: CompositeStaleness
    composite_context: str
    results: list[RetrievalResultItem]


class RetrievalResponse(BaseModel):
    """Platform runtime retrieval response (legacy envelope)."""

    traceId: str
    status: str = Field(default="success")
    message: str = Field(default="Knowledge retrieved successfully")
    krsContext: KRSContext

    @field_validator("krsContext")
    @classmethod
    def validate_context_confidence(cls, value: KRSContext) -> KRSContext:
        if not 0.0 <= value.context_confidence <= 1.0:
            raise ValueError("context_confidence must be between 0.0 and 1.0")
        return value
