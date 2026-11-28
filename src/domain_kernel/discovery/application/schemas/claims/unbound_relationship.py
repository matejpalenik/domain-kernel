"""Discovery unbound relationship."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class UnboundRelationship(ClosedRecord):
    """A relationship occurrence whose provider references could not be located."""

    claim_id: str
    evidence: list[Anchor]
