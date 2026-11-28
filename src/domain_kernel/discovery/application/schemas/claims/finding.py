"""Discovery finding."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Finding(ClosedRecord):
    """A reviewable omission, ambiguity, or support failure."""

    stage: str
    batch: int | None = None
    name: str | None = None
    detail: str
    claim_id: str | None = None
