"""Discovery bound repair."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.bound_draft import BoundDraft


class BoundRepair(BoundDraft):
    """A replacement formulation of a particular disputed claim."""

    claim_id: str
