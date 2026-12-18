"""One directed record. An optional join names the citation for the matching target key."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.value_objects.cell_claim import CellClaim
    from domain_kernel.discovery.domain.value_objects.text_claim import TextClaim
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordClaim:
    """One directed record. An optional join names the citation for the matching target key."""

    source_id: DefinitionReference
    target_id: DefinitionReference
    anchor: TextClaim | CellClaim
    source: TextClaim | CellClaim
    target: TextClaim | CellClaim
    join: IssuedWitnessId | None = None
