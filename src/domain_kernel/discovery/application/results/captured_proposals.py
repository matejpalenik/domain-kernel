"""The SDK owner's bounded response material, subject to the applicable retention policy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, slots=True, kw_only=True)
class CapturedProposals:
    """Hold only the verified citations and sealed correspondence used by this result."""

    batch: ProposalBatch = field(repr=False)
    payload: bytes | None = field(repr=False)
    evidence: tuple[Evidence, ...] = field(repr=False)
