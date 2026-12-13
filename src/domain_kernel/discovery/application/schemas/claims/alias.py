"""Discovery alias."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Alias(ClosedRecord):
    """Evidence-backed equivalence between two supplied concept names."""

    alternate: str
    preferred: str
    alternate_quote: str
    preferred_quote: str
    reason: str
