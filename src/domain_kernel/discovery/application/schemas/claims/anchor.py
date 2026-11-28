"""Discovery anchor."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Anchor(ClosedRecord):
    """Quote from one numbered passage."""

    citation: int
    quote: str
