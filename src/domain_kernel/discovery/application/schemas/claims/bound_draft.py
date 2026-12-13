"""Discovery bound draft."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.linked_qualifier import LinkedQualifier


class BoundDraft(ClosedRecord):
    """A candidate with source-local participant references and linked qualifications."""

    kind: Literal["concept", "relationship"]
    name: str
    title: str
    meaning: str
    mention: str | None
    source: str | None
    target: str | None
    modality: str | None
    evidence: list[Anchor]
    qualifiers: list[LinkedQualifier]
