"""Discovery run status."""

from __future__ import annotations

from enum import StrEnum, unique


@unique
class RunStatus(StrEnum):
    """Business stages of a discovery run."""

    INGESTING = "ingesting"
    EXTRACTING = "extracting"
    RECONCILING = "reconciling"
    NEEDS_REVIEW = "needs_review"
    READY_TO_PREPARE = "ready_to_prepare"
    PARTIALLY_FAILED = "partially_failed"
    FAILED = "failed"
    CANCELLED = "cancelled"
