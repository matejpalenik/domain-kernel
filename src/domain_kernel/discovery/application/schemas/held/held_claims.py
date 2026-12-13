"""Discovery held claims."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.held.held_claim import HeldClaim


class HeldClaims(ClosedRecord):
    """Verified holds and links to recheck against the continuation's typed proposals."""

    held: list[HeldClaim]
