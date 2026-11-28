"""Discovery claim."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.qualification import Qualification


class Claim(ClosedRecord):
    """One atomic meaning with supporting passages."""

    kind: Literal["concept", "relationship"]
    name: str
    title: str
    meaning: str
    source: str | None
    target: str | None
    evidence: list[Anchor]
    conditions: list[Qualification]
    exceptions: list[Qualification]
