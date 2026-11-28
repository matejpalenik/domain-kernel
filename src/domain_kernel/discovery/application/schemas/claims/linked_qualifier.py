"""Discovery linked qualifier."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class LinkedQualifier(ClosedRecord):
    """A cited qualification of the claim or another qualification in it."""

    ref: str
    applies_to: str | None
    kind: Literal["condition", "exception", "override"]
    text: str
    evidence: list[Anchor]
