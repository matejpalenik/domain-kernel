"""Discovery window."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Window(ClosedRecord):
    """Exact offsets relative to an issued parent input."""

    citation: int
    start: int
    end: int
