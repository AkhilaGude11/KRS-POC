"""Ingestion orchestration — wraps legacy ingestion pipeline without modification."""

from __future__ import annotations

from services.document_extractor import SUPPORTED_EXTENSIONS
from services.ingestion_service import ingest_document

from app.schemas.ingestion import IngestResult
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)


class IngestionService:
    """Pre-runtime document ingestion facade."""

    supported_extensions = SUPPORTED_EXTENSIONS

    def ingest(
        self,
        file_path: str,
        document_name: str,
        tier: str,
        source: str,
        source_confidence: float,
        trace_id: str = "-",
        company_id: str = "-",
    ) -> IngestResult:
        """
        Ingest a document through the existing KRS pipeline.

        Delegates to legacy services.ingestion_service.ingest_document().
        """
        log_event(
            logger,
            "ingestion_started",
            traceId=trace_id,
            company_id=company_id,
            document_name=document_name,
            tier=tier,
        )

        result = ingest_document(
            file_path=file_path,
            document_name=document_name,
            tier=tier,
            source=source,
            source_confidence=source_confidence,
        )

        modality_counts = result.get("modality_counts", {})

        log_event(
            logger,
            "ingestion_completed",
            traceId=trace_id,
            company_id=company_id,
            document_id=result["document_id"],
            version_id=result["version_id"],
            chunks_stored=str(result["chunks_stored"]),
        )

        return IngestResult(
            document_id=result["document_id"],
            version_id=result["version_id"],
            chunks_stored=result["chunks_stored"],
            modality_counts=modality_counts,
            message="Document ingested successfully.",
        )
