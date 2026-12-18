"""Cite an issued occurrence, optionally narrowed to a quotation, cell or record."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.value_objects.cell_claim import CellClaim
    from domain_kernel.discovery.domain.value_objects.record_claim import RecordClaim
    from domain_kernel.discovery.domain.value_objects.text_claim import TextClaim


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalCitation:
    """Cite an issued occurrence, optionally narrowed to a quotation, cell or record."""

    witness_id: IssuedWitnessId
    selection: TextClaim | CellClaim | RecordClaim | None = None
