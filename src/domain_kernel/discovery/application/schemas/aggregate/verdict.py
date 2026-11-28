"""Discovery verdict."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Verdict(ClosedRecord):
    """Independent support decision for one candidate."""

    index: int
    status: Literal["supported", "partly_supported", "contradicted", "insufficient"]
    reason: str
