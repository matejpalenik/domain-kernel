"""Discovery action confirmation."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class ActionConfirmation(ClosedRecord):
    """Decisive excerpt for the proposed action involving a single referent."""

    index: int
    action: Anchor | None
