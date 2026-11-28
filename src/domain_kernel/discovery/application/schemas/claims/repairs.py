"""Discovery repairs."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim


class Repairs(ClosedRecord):
    """Each edit must identify the specific disputed candidate it replaces."""

    claims: list[IdentifiedClaim]
