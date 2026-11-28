"""Persist the outcome of a focused omission recovery window."""

from __future__ import annotations

from pydantic import Field

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
from domain_kernel.discovery.application.schemas.omissions.window import Window


class FollowUp(ClosedRecord):
    """Private checkpoint and audit data for one source's follow-up."""

    excerpts: list[Window]
    proposed: list[IdentifiedClaim] = Field(default_factory=list)
    verified: list[IdentifiedClaim] = Field(default_factory=list)
    additions: list[IdentifiedClaim] = Field(default_factory=list)
    reason: str | None = None
