"""Discovery alias identity witness."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class AliasIdentityWitness(ClosedRecord):
    """An explicit identity statement, or a hold when the evidence does not establish one."""

    identity_witness: Anchor | None
