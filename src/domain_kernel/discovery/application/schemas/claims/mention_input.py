"""Discovery mention input."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class MentionInput(ClosedRecord):
    """A model-local reference to one cited participant occurrence."""

    ref: str
    anchor: Anchor
    context: str | None
    role: str | None
    approved_name: str | None
