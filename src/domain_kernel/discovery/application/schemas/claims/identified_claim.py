"""Discovery identified claim."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.claim import Claim


class IdentifiedClaim(Claim):
    """An SDK-identified claim occurrence across verification, repair and reconciliation."""

    claim_id: str
