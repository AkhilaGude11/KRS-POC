"""Map legacy KRS service outputs to platform response contracts."""

from __future__ import annotations

from typing import Any

TIER_DISPLAY_MAP = {
    "Universal": "Tier1",
    "Enterprise": "Tier2",
    "Team": "Tier3",
}


def clamp_confidence(value: float) -> float:
    """Ensure confidence is always a float between 0.0 and 1.0 for CAS consumption."""
    return round(max(0.0, min(1.0, float(value))), 2)


def distance_to_score(distance: float | None) -> float:
    """Convert legacy distance (lower is better) back to similarity score."""
    if distance is None:
        return 0.0
    return clamp_confidence(1.0 - float(distance))


def build_chunk_id(metadata: dict[str, Any]) -> str:
    """Reconstruct chunk_id from stored vector metadata."""
    document_id = metadata.get("document_id", "")
    version_id = metadata.get("version_id", "")
    chunk_index = int(metadata.get("chunk_index") or 0)
    if document_id and version_id and chunk_index:
        return f"{document_id}-{version_id}-CHUNK-{chunk_index:04d}"
    return ""


def map_tier_label(tier: str | None) -> str:
    """Map internal tier names to platform tier labels."""
    if not tier:
        return "Unknown"
    return TIER_DISPLAY_MAP.get(tier, tier)


def map_orchestrator_result_item(item: dict[str, Any]) -> dict[str, Any]:
    """Transform a legacy retrieval item into orchestrator result shape."""
    metadata = dict(item.get("metadata") or {})
    distance = item.get("distance")
    source_confidence = metadata.get("source_confidence", 0.0)

    return {
        "document_id": metadata.get("document_id", ""),
        "chunk_id": build_chunk_id(metadata),
        "content": item.get("document") or metadata.get("chunk_text", ""),
        "score": distance_to_score(distance),
        "confidence": clamp_confidence(source_confidence),
        "staleness": item.get("staleness", "Unknown"),
        "metadata": metadata,
    }


def map_orchestrator_staleness_counts(counts_raw: dict[str, Any]) -> dict[str, int]:
    """Map internal staleness counts to orchestrator contract."""
    return {
        "Current": int(counts_raw.get("Current", 0)),
        "Outdated": int(counts_raw.get("Outdated", 0)),
        "Unknown": int(counts_raw.get("Unknown", 0)),
    }


def build_orchestrator_retrieval_response(
    trace_id: str,
    legacy_payload: dict[str, Any],
) -> dict[str, Any]:
    """Build the standardized orchestrator retrieval response."""
    staleness_raw = legacy_payload.get("composite_staleness") or {}
    counts_raw = staleness_raw.get("counts") or {}

    return {
        "traceId": trace_id,
        "krsContext": {
            "query": legacy_payload["query"],
            "context_confidence": clamp_confidence(legacy_payload["context_confidence"]),
            "composite_staleness": {
                "overall": staleness_raw.get("overall", "Unknown"),
                "counts": map_orchestrator_staleness_counts(counts_raw),
            },
            "composite_context": legacy_payload["composite_context"],
            "results": [
                map_orchestrator_result_item(item) for item in legacy_payload["results"]
            ],
        },
    }


def map_retrieval_result_item(item: dict[str, Any]) -> dict[str, Any]:
    """Transform a legacy retrieval item into platform result shape."""
    metadata = dict(item.get("metadata") or {})
    return {
        "tier": map_tier_label(metadata.get("tier")),
        "confidence": clamp_confidence(metadata.get("source_confidence", 0.0)),
        "staleness": item.get("staleness", "Unknown"),
        "staleness_flag": bool(item.get("staleness_flag", False)),
        "detection_mode": item.get("detection_mode", "none"),
        "provenance": {
            "document_id": metadata.get("document_id", ""),
            "source": metadata.get("source", ""),
            "document_name": metadata.get("document_name"),
            "version_id": metadata.get("version_id"),
            "modality": metadata.get("modality", item.get("modality")),
        },
        "document": item.get("document"),
        "distance": item.get("distance"),
        "media_url": item.get("media_url"),
    }


def build_krs_context(
    trace_id: str,
    query: str,
    composite_context: str,
    context_confidence: float,
    composite_staleness: dict[str, Any],
    legacy_results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the platform krsContext payload."""
    return {
        "traceId": trace_id,
        "krsContext": {
            "query": query,
            "context_confidence": clamp_confidence(context_confidence),
            "composite_staleness": composite_staleness,
            "composite_context": composite_context,
            "results": [map_retrieval_result_item(item) for item in legacy_results],
        },
    }
