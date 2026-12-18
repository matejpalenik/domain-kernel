"""A requested binding supplied by the future proposal or receipt owner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.value_objects.cell_claim import CellClaim
    from domain_kernel.discovery.application.value_objects.text_claim import TextClaim
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId


@dataclass(frozen=True, slots=True, kw_only=True)
class WitnessClaim:
    """A requested binding supplied by the future proposal or receipt owner."""

    witness_id: IssuedWitnessId
    selector: TextClaim | CellClaim | None = None
    role: str | None = None
