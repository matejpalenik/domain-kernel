"""Require these witnesses together. Exactly one alternative must be selected."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalGroup:
    """Require these witnesses together. Exactly one alternative must be selected."""

    witnesses: tuple[IssuedWitnessId, ...]
    qualifying: tuple[IssuedWitnessId, ...] = ()
    selected: bool = True
