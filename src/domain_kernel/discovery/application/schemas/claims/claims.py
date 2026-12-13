"""Discovery claims."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.claim import Claim
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Claims(ClosedRecord):
    """Response from extraction or coverage review."""

    claims: list[Claim]
