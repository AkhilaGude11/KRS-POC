"""
Staleness and currency evaluation — FDD §7.5 / §4.3.6 / Signal Category 4.

Tier 2 (Enterprise) and Tier 3 (Team) elements become stale when:
  • Active mode: Integration Plane notifies that the source changed and re-ingestion
    has not yet occurred.
  • Passive mode: TTL heuristic for sources without change notification.
  • Version superseded: retrieved chunk belongs to a non-current document version.

Staleness propagates to composite context via staleness_flag for CAS consumption.
Re-ingestion clears active staleness atomically on projection update.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

from database.document_repository import get_document_by_id
from database.staleness_repository import get_document_staleness_context
from database.version_repository import get_version_by_id

TIER2_TIERS = {"Enterprise", "Tier2", "tier2_enterprise"}
TIER3_TIERS = {"Team", "Tier3", "tier3_team"}
STALE_TIER_TIERS = TIER2_TIERS | TIER3_TIERS

STALENESS_STATUS_CURRENT = "Current"
STALENESS_STATUS_STALE = "Stale"
STALENESS_STATUS_OUTDATED = "Outdated"
STALENESS_STATUS_UNKNOWN = "Unknown"

DETECTION_NONE = "none"
DETECTION_ACTIVE = "active"
DETECTION_PASSIVE = "passive"
DETECTION_VERSION_SUPERSEDED = "version_superseded"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def get_passive_ttl_days(tier: str) -> int:
    """Return passive TTL in days for Tier 2 / Tier 3."""
    if tier in TIER3_TIERS:
        return _env_int("STALENESS_TTL_DAYS_TEAM", 30)
    return _env_int("STALENESS_TTL_DAYS_ENTERPRISE", 90)


def _normalize_tier(tier: str | None) -> str:
    if not tier:
        return "Unknown"
    return tier.strip()


def _is_staleness_applicable_tier(tier: str) -> bool:
    """FDD §7.5 — staleness applies to Tier 2 and Tier 3 elements."""
    return tier in STALE_TIER_TIERS


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def evaluate_element_staleness(
    tier: str,
    version_info: dict | None,
    document_context: dict | None,
) -> dict:
    """
    Evaluate staleness for a single retrieved element.

    Returns:
        dict with keys: staleness, staleness_flag, detection_mode
    """
    tier = _normalize_tier(tier)

    if not _is_staleness_applicable_tier(tier):
        return {
            "staleness": STALENESS_STATUS_CURRENT,
            "staleness_flag": False,
            "detection_mode": DETECTION_NONE,
        }

    if version_info is None:
        return {
            "staleness": STALENESS_STATUS_UNKNOWN,
            "staleness_flag": True,
            "detection_mode": DETECTION_NONE,
        }

    if not version_info.get("is_current"):
        return {
            "staleness": STALENESS_STATUS_OUTDATED,
            "staleness_flag": True,
            "detection_mode": DETECTION_VERSION_SUPERSEDED,
        }

    document_context = document_context or {}

    if document_context.get("source_stale_since"):
        return {
            "staleness": STALENESS_STATUS_STALE,
            "staleness_flag": True,
            "detection_mode": DETECTION_ACTIVE,
        }

    supports_notification = bool(
        document_context.get("source_supports_change_notification")
    )
    created_at = version_info.get("created_at")
    if not supports_notification and created_at is not None:
        now = datetime.now(timezone.utc)
        version_created = _as_utc(created_at)
        age_days = (now - version_created).days
        ttl_days = get_passive_ttl_days(tier)
        if age_days > ttl_days:
            return {
                "staleness": STALENESS_STATUS_STALE,
                "staleness_flag": True,
                "detection_mode": DETECTION_PASSIVE,
            }

    return {
        "staleness": STALENESS_STATUS_CURRENT,
        "staleness_flag": False,
        "detection_mode": DETECTION_NONE,
    }


def add_staleness_information(results):
    """
    Add staleness information to retrieved results.

    Implements FDD §7.5 active/passive detection and version supersession.
    Also enriches metadata with document_name and source from PostgreSQL.
    """
    updated_results = []

    for item in results:
        metadata = dict(item.get("metadata") or {})
        version_id = metadata.get("version_id")
        document_id = metadata.get("document_id")

        version_info = get_version_by_id(version_id) if version_id else None
        document_context = (
            get_document_staleness_context(document_id)
            if document_id
            else None
        )

        tier = _normalize_tier(
            (document_context or {}).get("tier") or metadata.get("tier")
        )

        staleness_eval = evaluate_element_staleness(
            tier=tier,
            version_info=version_info,
            document_context=document_context,
        )

        if document_id and document_context is None:
            document_info = get_document_by_id(document_id)
        elif document_context:
            document_info = document_context
        else:
            document_info = None

        if document_info:
            metadata["document_name"] = document_info.get("document_name")
            metadata["source"] = document_info.get("source")
            metadata["tier"] = document_info.get("tier", metadata.get("tier"))

        updated_item = item.copy()
        updated_item["metadata"] = metadata
        updated_item["staleness"] = staleness_eval["staleness"]
        updated_item["staleness_flag"] = staleness_eval["staleness_flag"]
        updated_item["detection_mode"] = staleness_eval["detection_mode"]
        updated_results.append(updated_item)

    return updated_results


def summarize_composite_staleness(results):
    """
    Summarize composite staleness for propagation to CAS.

    Any stale/outdated element marks the composite context as carrying staleness.
    """
    counts = {
        STALENESS_STATUS_CURRENT: 0,
        STALENESS_STATUS_STALE: 0,
        STALENESS_STATUS_OUTDATED: 0,
        STALENESS_STATUS_UNKNOWN: 0,
    }

    for item in results:
        status = item.get("staleness", STALENESS_STATUS_UNKNOWN)
        if status not in counts:
            status = STALENESS_STATUS_UNKNOWN
        counts[status] += 1

    stale_flags = [bool(item.get("staleness_flag")) for item in results]
    staleness_flag = any(stale_flags)

    stale_total = counts[STALENESS_STATUS_STALE] + counts[STALENESS_STATUS_OUTDATED]
    current_total = counts[STALENESS_STATUS_CURRENT]

    if stale_total > 0 and current_total > 0:
        overall = "Mixed"
    elif stale_total > 0:
        overall = STALENESS_STATUS_STALE
    elif current_total > 0:
        overall = STALENESS_STATUS_CURRENT
    else:
        overall = STALENESS_STATUS_UNKNOWN

    return {
        "overall": overall,
        "staleness_flag": staleness_flag,
        "counts": {
            "Current": counts[STALENESS_STATUS_CURRENT],
            "Stale": counts[STALENESS_STATUS_STALE],
            "Outdated": counts[STALENESS_STATUS_OUTDATED],
            "Unknown": counts[STALENESS_STATUS_UNKNOWN],
        },
    }
