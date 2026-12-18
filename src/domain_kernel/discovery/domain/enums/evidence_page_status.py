"""Distinguish a continuation from complete and limited terminal inventories."""

from __future__ import annotations

from enum import StrEnum


class EvidencePageStatus(StrEnum):
    """Distinguish a continuation from complete and limited terminal inventories."""

    MORE = "more"
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
