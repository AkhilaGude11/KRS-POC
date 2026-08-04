"""Active staleness notification service."""

from __future__ import annotations

from database.document_repository import get_document_by_name
from database.staleness_repository import get_document_staleness_context, mark_source_changed

TIER2_TIERS = {"Enterprise", "Tier2", "tier2_enterprise"}
TIER3_TIERS = {"Team", "Tier3", "tier3_team"}
STALE_TIER_TIERS = TIER2_TIERS | TIER3_TIERS


class StalenessNotificationService:
    """Handles Integration Plane active staleness notifications."""

    def register_source_change(
        self,
        document_id: str | None,
        document_name: str | None,
        source_reference: str | None,
        trace_id: str,
    ) -> dict:
        resolved_id = document_id
        if not resolved_id and document_name:
            resolved_id = get_document_by_name(document_name)

        if not resolved_id:
            raise ValueError("document_id or document_name must identify a known document")

        context = get_document_staleness_context(resolved_id)
        if context is None:
            raise ValueError(f"Document '{resolved_id}' was not found")

        tier = (context.get("tier") or "").strip()
        if tier not in STALE_TIER_TIERS:
            raise ValueError(
                f"Active staleness applies to Tier 2/3 documents only; '{tier}' is exempt"
            )

        mark_source_changed(resolved_id, source_reference)
        return {"document_id": resolved_id, "trace_id": trace_id}
