"""Discovery held claim."""

from __future__ import annotations

from pydantic import Field

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim


class HeldClaim(ClosedRecord):
    """An original source claim and the issue requiring review."""

    claim: IdentifiedClaim
    reason: str
    dependency_ids: list[str] = Field(default_factory=list)
    proposal_name: str | None = None
