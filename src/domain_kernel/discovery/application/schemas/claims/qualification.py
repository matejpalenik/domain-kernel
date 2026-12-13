"""Discovery qualification."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Qualification(ClosedRecord):
    """Condition or exception attached to its parent claim."""

    text: str
    evidence: list[Anchor]
