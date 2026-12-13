"""Discovery field decision."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.status import Status


class FieldDecision(ClosedRecord):
    """One independently checkable dimension and its strongest source span."""

    status: Status
    evidence: Anchor | None
