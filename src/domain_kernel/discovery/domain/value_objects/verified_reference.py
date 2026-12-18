"""Commit only the selected evidence coordinates and exact verified content digest."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifiedReference:
    """Commit only the selected evidence coordinates and exact verified content digest."""

    witness_id: IssuedWitnessId
    role: str | None
    digest: ContentHash
    start: int | None = None
    end: int | None = None
    row: int | None = None
    column: int | None = None
