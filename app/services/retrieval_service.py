"""Retrieval orchestration — wraps legacy retrieval pipeline without modification."""

from __future__ import annotations

from typing import Any

from services.composite_retrieval_service import composite_retrieval
from services.context_confidence_service import calculate_context_confidence
from services.staleness_service import add_staleness_information, summarize_composite_staleness

from app.utils.logging import get_logger, log_event
from app.utils.mappers import clamp_confidence

logger = get_logger(__name__)


def _enrich_result_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach modality and media_url — same enrichment as legacy retrieval_api."""
    enriched_items = []

    for item in items:
        enriched = dict(item)
        metadata = dict(enriched.get("metadata") or {})
        modality = metadata.get("modality", "text")

        enriched["modality"] = modality
        media_path = metadata.get("media_path")
        if modality == "image" and media_path:
            enriched["media_url"] = f"/media/{media_path}"

        enriched_items.append(enriched)

    return enriched_items


class RetrievalService:
    """Runtime knowledge retrieval facade."""

    def retrieve(
        self,
        query: str,
        top_k: int,
        trace_id: str = "-",
        company_id: str = "-",
    ) -> dict[str, Any]:
        """
        Execute composite retrieval using existing KRS business logic.

        Returns legacy-shaped payload for mapper transformation at API layer.
        """
        log_event(
            logger,
            "retrieval_started",
            traceId=trace_id,
            company_id=company_id,
            query_length=str(len(query)),
            top_k=str(top_k),
        )

        retrieval_result = composite_retrieval(query, top_k)
        items = retrieval_result["items"]
        composite_context = retrieval_result["composite_context"]

        confidence_result = calculate_context_confidence(items)
        results_with_staleness = add_staleness_information(confidence_result["results"])
        enriched_results = _enrich_result_items(results_with_staleness)
        composite_staleness = summarize_composite_staleness(enriched_results)

        context_confidence = clamp_confidence(confidence_result["context_confidence"])

        log_event(
            logger,
            "retrieval_completed",
            traceId=trace_id,
            company_id=company_id,
            context_confidence=str(context_confidence),
            result_count=str(len(enriched_results)),
        )

        return {
            "query": query,
            "composite_context": composite_context,
            "composite_staleness": composite_staleness,
            "context_confidence": context_confidence,
            "results": enriched_results,
        }
