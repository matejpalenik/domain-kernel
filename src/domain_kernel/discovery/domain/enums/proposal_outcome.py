"""Distinguish a closed response from work with explicit unresolved gaps."""

from enum import StrEnum


class ProposalOutcome(StrEnum):
    """Distinguish a closed response from work with explicit unresolved gaps."""

    COMPLETE = "complete"
    PARTIAL = "partial"
