"""Staleness persistence for FDD §7.5 active and passive currency tracking."""

from __future__ import annotations

from datetime import datetime

from .postgresql import get_connection


def get_document_staleness_context(document_id: str) -> dict | None:
    """Load tier and staleness-related document fields."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT document_id, document_name, tier, source,
                   source_supports_change_notification,
                   source_stale_since, last_reingested_at
            FROM documents
            WHERE document_id = %s
            """,
            (document_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return {
            "document_id": row[0],
            "document_name": row[1],
            "tier": row[2],
            "source": row[3],
            "source_supports_change_notification": bool(row[4]),
            "source_stale_since": row[5],
            "last_reingested_at": row[6],
        }
    finally:
        cursor.close()
        conn.close()


def mark_source_changed(document_id: str, source_reference: str | None = None) -> None:
    """
    Active staleness detection (Integration Plane notification).

    Marks the document source as changed until the next successful re-ingestion.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE documents
            SET source_stale_since = CURRENT_TIMESTAMP
            WHERE document_id = %s
            """,
            (document_id,),
        )
        cursor.execute(
            """
            INSERT INTO source_change_events (document_id, source_reference, detection_mode)
            VALUES (%s, %s, 'active')
            """,
            (document_id, source_reference),
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()


def clear_source_staleness(document_id: str) -> None:
    """
    Clear active staleness atomically on successful re-ingestion (projection update).
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE documents
            SET source_stale_since = NULL,
                last_reingested_at = CURRENT_TIMESTAMP
            WHERE document_id = %s
            """,
            (document_id,),
        )
        cursor.execute(
            """
            UPDATE source_change_events
            SET cleared_at = CURRENT_TIMESTAMP
            WHERE document_id = %s
              AND cleared_at IS NULL
              AND detection_mode = 'active'
            """,
            (document_id,),
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()


def record_passive_staleness_event(document_id: str) -> None:
    """Record a passive TTL staleness observation for audit."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO source_change_events (document_id, detection_mode)
            VALUES (%s, 'passive')
            """,
            (document_id,),
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()
