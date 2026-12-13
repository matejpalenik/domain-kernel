"""Discovery endpoint verdict."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class EndpointVerdict(ClosedRecord):
    """Support for one exact directed binding."""

    claim_id: str
    binding_key: str
    status: Literal["supported", "partly_supported", "contradicted", "insufficient"]
    evidence: list[Anchor]
    reason: str
