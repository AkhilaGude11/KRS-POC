"""Active staleness notification endpoint — Integration Plane → KRS."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.schemas.common import ErrorResponse
from app.schemas.staleness import SourceChangeRequest, SourceChangeResponse
from app.services.staleness_notification_service import StalenessNotificationService
from app.utils.logging import get_logger, log_event, trace_id_var

router = APIRouter(prefix="/staleness", tags=["Staleness"])
logger = get_logger(__name__)
_service = StalenessNotificationService()


@router.post(
    "/source-change",
    response_model=SourceChangeResponse,
    summary="Notify KRS of upstream source change (active staleness)",
    description=(
        "Integration Plane endpoint for FDD §7.5 active staleness detection. "
        "Marks Tier 2/3 knowledge as stale until the source is re-ingested."
    ),
)
async def notify_source_change(
    request: Request,
    payload: SourceChangeRequest,
) -> SourceChangeResponse:
    """Register an active source-change event."""
    trace_id = payload.traceId
    trace_id_var.set(trace_id)
    request.state.trace_id = trace_id

    try:
        result = _service.register_source_change(
            document_id=payload.document_id,
            document_name=payload.document_name,
            source_reference=payload.source_reference,
            trace_id=trace_id,
        )
        log_event(
            logger,
            "source_change_registered",
            traceId=trace_id,
            document_id=result["document_id"],
        )
        return SourceChangeResponse(
            status="success",
            message="Source change registered; knowledge marked stale until re-ingestion",
            traceId=trace_id,
            document_id=result["document_id"],
            staleness_flag=True,
            detection_mode="active",
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=ErrorResponse(status="error", error=str(exc), traceId=trace_id).model_dump(),
        ) from exc

    except Exception as exc:
        log_event(logger, "source_change_error", traceId=trace_id, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                status="error",
                error="Failed to register source change",
                traceId=trace_id,
            ).model_dump(),
        ) from exc
