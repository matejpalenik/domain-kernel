"""Current owner observations for an exact retained response."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalAuthority:
    """Require an active intent and separate validation authority, including on replay."""

    current: EvidenceContext
    authorized: bool
    cancelled: bool
