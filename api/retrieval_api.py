from fastapi import APIRouter
from pydantic import BaseModel

from services.composite_retrieval_service import composite_retrieval
from services.context_confidence_service import calculate_context_confidence
from services.staleness_service import add_staleness_information, summarize_composite_staleness

router = APIRouter()


class RetrievalRequest(BaseModel):
    query: str
    top_k: int


def _enrich_result_items(items):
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


@router.post("/retrieve")
def retrieve(request: RetrievalRequest):
    """
    Retrieve documents using composite search across all tiers with confidence,
    staleness information, and a merged Composite Context.
    """
    retrieval_result = composite_retrieval(request.query, request.top_k)
    items = retrieval_result["items"]
    composite_context = retrieval_result["composite_context"]

    confidence_result = calculate_context_confidence(items)
    results_with_staleness = add_staleness_information(confidence_result["results"])
    enriched_results = _enrich_result_items(results_with_staleness)
    composite_staleness = summarize_composite_staleness(enriched_results)

    return {
        "query": request.query,
        "composite_context": composite_context,
        "composite_staleness": composite_staleness,
        "context_confidence": confidence_result["context_confidence"],
        "results": enriched_results,
    }
