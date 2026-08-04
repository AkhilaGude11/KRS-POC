"""Document ingestion endpoint — pre-runtime only."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.api.dependencies import get_ingestion_service
from app.schemas.ingestion import IngestSuccessResponse
from app.services.ingestion_service import IngestionService
from app.utils.logging import company_id_var, get_logger, log_event, trace_id_var

router = APIRouter(tags=["Ingestion"])
logger = get_logger(__name__)


@router.post(
    "/ingest",
    response_model=IngestSuccessResponse,
    summary="Ingest enterprise documents (pre-runtime)",
    description=(
        "Upload and index documents before runtime execution. "
        "Performs extraction, chunking, embedding, and vector storage. "
        "Do NOT call during runtime retrieval."
    ),
)
async def ingest_document(
    request: Request,
    file: UploadFile = File(...),
    document_name: str = Form(...),
    tier: str = Form(...),
    source: str = Form(...),
    source_confidence: float = Form(...),
    company_id: str = Form(default=""),
    service: IngestionService = Depends(get_ingestion_service),
) -> IngestSuccessResponse:
    """Ingest a supported document into the knowledge retrieval system."""
    trace_id = getattr(request.state, "trace_id", trace_id_var.get())
    company = company_id or getattr(request.state, "company_id", company_id_var.get())
    company_id_var.set(company)
    trace_id_var.set(trace_id)

    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Invalid request"},
        )

    suffix = Path(file.filename).suffix.lower()
    if suffix not in service.supported_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Invalid request"},
        )

    temp_file_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file_path = temp_file.name
            content = await file.read()
            temp_file.write(content)

        result = service.ingest(
            file_path=temp_file_path,
            document_name=document_name,
            tier=tier,
            source=source,
            source_confidence=source_confidence,
            trace_id=trace_id,
            company_id=company,
        )

        return IngestSuccessResponse(
            status="success",
            message=result.message,
            document_id=result.document_id,
            version_id=result.version_id,
            chunks_stored=result.chunks_stored,
            modality_counts=result.modality_counts,
        )

    except ValueError as exc:
        log_event(logger, "ingestion_failed", traceId=trace_id, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Invalid request"},
        ) from exc

    except Exception as exc:
        log_event(logger, "ingestion_error", traceId=trace_id, error=str(exc))
        error_text = str(exc)
        if "invalid api key" in error_text.lower() or "[401]" in error_text:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error": (
                        "Pinecone authentication failed. Set a valid PINECONE_API_KEY "
                        "in Integration_poc/.env and recreate the krs container."
                    ),
                    "traceId": trace_id,
                },
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": error_text or "Internal Server Error", "traceId": trace_id},
        ) from exc

    finally:
        if temp_file_path and os.path.exists(temp_file_path):
            os.remove(temp_file_path)
