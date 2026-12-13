"""Discovery recovery."""

from __future__ import annotations

from pydantic import Field

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.held.held_claim import HeldClaim
from domain_kernel.discovery.application.schemas.held.recovered_edge import RecoveredEdge


class Recovery(ClosedRecord):
    """The checkpointable additive overlay on the aggregate graph."""

    recovered: list[RecoveredEdge] = Field(default_factory=list)
    held: list[HeldClaim] = Field(default_factory=list)
