"""Discovery located mention."""

from __future__ import annotations

from pydantic import Field

from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class LocatedMention(ClosedRecord):
    """SDK identity and exact excerpt offsets of one source occurrence."""

    id: str
    anchor: Anchor
    start: int
    end: int
    role: str | None
    approved_name: str | None
    identity_witness: Anchor | None = Field(
        default=None, exclude_if=ClaimExtractionPolicy.absent_anchor
    )

    @property
    def endpoint(self) -> str:
        """The approved or unresolved endpoint represented by this exact mention."""
        return self.approved_name or self.id
