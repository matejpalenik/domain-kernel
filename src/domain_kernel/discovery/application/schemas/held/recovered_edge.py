"""Discovery recovered edge."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim


class RecoveredEdge(ClosedRecord):
    """A directed repair and any concepts needed for its projection."""

    edge: IdentifiedClaim
    concepts: list[IdentifiedClaim]
    source_meaning: str
    target_meaning: str
