"""Runtime knowledge retrieval endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.dependencies import get_retrieval_service
from app.schemas.retrieval import (
    CompositeStaleness,
    KRSContext,
    OrchestratorRetrievalResponse,
    RetrievalRequest,
    RetrievalResponse,
    RetrievalResultItem,
    StalenessCounts,
)
from app.services.retrieval_service import RetrievalService
from app.utils.exceptions import VectorDatabaseError
from app.utils.logging import company_id_var, get_logger, log_event, trace_id_var
from app.utils.krs_output_store import load_krs_output, store_krs_output
from app.utils.mappers import (
    build_orchestrator_retrieval_response,
    map_retrieval_result_item,
)

router = APIRouter(tags=["Retrieval"])
logger = get_logger(__name__)


def _build_legacy_retrieval_response(
    trace_id: str,
    legacy_payload: dict,
) -> RetrievalResponse:
    """Transform legacy service output into extended platform response contract."""
    staleness_raw = legacy_payload["composite_staleness"]
    counts_raw = staleness_raw.get("counts") or {}

    krs_context = KRSContext(
        query=legacy_payload["query"],
        context_confidence=legacy_payload["context_confidence"],
        composite_staleness=CompositeStaleness(
            overall=staleness_raw.get("overall", "Unknown"),
            staleness_flag=bool(staleness_raw.get("staleness_flag", False)),
            counts=StalenessCounts(
                Current=int(counts_raw.get("Current", 0)),
                Stale=int(counts_raw.get("Stale", 0)),
                Outdated=int(counts_raw.get("Outdated", 0)),
                Unknown=int(counts_raw.get("Unknown", 0)),
            ),
        ),
        composite_context=legacy_payload["composite_context"],
        results=[
            RetrievalResultItem(**map_retrieval_result_item(item))
            for item in legacy_payload["results"]
        ],
    )

    return RetrievalResponse(
        traceId=trace_id,
        status="success",
        message="Knowledge retrieved successfully",
        krsContext=krs_context,
    )


async def _execute_retrieval(
    request: Request,
    payload: RetrievalRequest,
    service: RetrievalService,
) -> dict:
    """Shared retrieval handler — search only, never ingestion."""
    trace_id = payload.traceId
    company_id = payload.company_id

    trace_id_var.set(trace_id)
    company_id_var.set(company_id)
    request.state.trace_id = trace_id
    request.state.company_id = company_id

    request_ts = time.time()
    retrieval_start = time.perf_counter()

    try:
        legacy_payload = service.retrieve(
            query=payload.query,
            top_k=payload.top_k,
            trace_id=trace_id,
            company_id=company_id,
        )

        retrieval_latency_ms = round((time.perf_counter() - retrieval_start) * 1000, 2)
        response_ts = time.time()

        log_event(
            logger,
            "retrieval_api_completed",
            traceId=trace_id,
            company_id=company_id,
            request_timestamp=str(request_ts),
            response_timestamp=str(response_ts),
            retrieval_latency_ms=str(retrieval_latency_ms),
            context_confidence=str(legacy_payload.get("context_confidence")),
            result_count=str(len(legacy_payload.get("results", []))),
        )

        return legacy_payload

    except ValueError as exc:
        log_event(
            logger,
            "retrieval_validation_failed",
            traceId=trace_id,
            company_id=company_id,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Invalid request"},
        ) from exc

    except Exception as exc:
        error_message = str(exc).lower()
        if "pinecone" in error_message or "vector" in error_message:
            log_event(
                logger,
                "retrieval_vector_db_error",
                traceId=trace_id,
                company_id=company_id,
                error=str(exc),
            )
            raise VectorDatabaseError() from exc

        log_event(
            logger,
            "retrieval_error",
            traceId=trace_id,
            company_id=company_id,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "Internal Server Error",
                "traceId": trace_id,
            },
        ) from exc


@router.post(
    "/evaluate",
    response_model=OrchestratorRetrievalResponse,
    summary="Evaluate knowledge retrieval (Orchestrator runtime)",
    description=(
        "Runtime-only knowledge retrieval for Orchestrator integration. "
        "Searches the vector database and returns standardized krsContext. "
        "Does NOT perform document ingestion."
    ),
)
async def evaluate_knowledge(
    request: Request,
    payload: RetrievalRequest,
    service: RetrievalService = Depends(get_retrieval_service),
) -> OrchestratorRetrievalResponse:
    """Primary runtime endpoint consumed by the central Orchestrator."""
    legacy_payload = await _execute_retrieval(request, payload, service)
    response_data = build_orchestrator_retrieval_response(payload.traceId, legacy_payload)
    store_krs_output(payload.traceId, response_data)
    return OrchestratorRetrievalResponse(**response_data)


@router.get(
    "/context/{trace_id}",
    summary="Fetch stored KRS retrieval output (for CAS handoff)",
    description=(
        "Returns the JSON payload persisted during POST /evaluate for the given trace ID. "
        "Used by the Orchestrator to pass stored KRS context to CAS without re-running retrieval."
    ),
)
async def get_stored_context(trace_id: str) -> dict:
    """Retrieve a previously stored runtime retrieval payload."""
    stored = load_krs_output(trace_id)
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Context not found", "traceId": trace_id},
        )
    return stored


@router.post(
    "/retrieve",
    response_model=RetrievalResponse,
    summary="Retrieve enterprise knowledge (runtime)",
    description=(
        "Search the vector database, build composite context, compute confidence "
        "and staleness, and attach provenance for CAS/TGS consumption."
    ),
)
async def retrieve_knowledge(
    request: Request,
    payload: RetrievalRequest,
    service: RetrievalService = Depends(get_retrieval_service),
) -> RetrievalResponse:
    """Retrieve knowledge during workflow execution (extended response envelope)."""
    legacy_payload = await _execute_retrieval(request, payload, service)
    return _build_legacy_retrieval_response(payload.traceId, legacy_payload)
