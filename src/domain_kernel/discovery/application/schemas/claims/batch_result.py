"""Discovery batch result."""

from __future__ import annotations

from pydantic import Field

from domain_kernel.discovery.application.schemas.claims.assessment import Assessment
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.finding import Finding
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
from domain_kernel.discovery.application.schemas.claims.unbound_relationship import (
    UnboundRelationship,
)


class BatchResult(ClosedRecord):
    """Passage membership, proposed claims and review results."""

    passages: list[int]
    candidates: list[BoundClaim | IdentifiedClaim] = Field(default_factory=list)
    accepted: list[BoundClaim | IdentifiedClaim] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    assessments: list[Assessment] = Field(default_factory=list)
    held: list[BoundClaim] = Field(default_factory=list)
    unbound: list[UnboundRelationship] = Field(default_factory=list)
