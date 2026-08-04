"""Persist runtime retrieval results for downstream CAS consumption."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.config import get_settings

DEFAULT_OUTPUT_DIR = Path("/app/data/krs_outputs")


def get_output_dir() -> Path:
    """Return configured directory for stored KRS retrieval payloads."""
    settings = get_settings()
    configured = getattr(settings, "krs_output_dir", None) or os.getenv(
        "KRS_OUTPUT_DIR", str(DEFAULT_OUTPUT_DIR)
    )
    output_dir = Path(configured)
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def store_krs_output(trace_id: str, payload: dict[str, Any]) -> str:
    """Write full retrieval response JSON keyed by trace ID."""
    path = get_output_dir() / f"{trace_id}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    return str(path)


def load_krs_output(trace_id: str) -> dict[str, Any] | None:
    """Load a previously stored retrieval payload, if present."""
    path = get_output_dir() / f"{trace_id}.json"
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)
