"""Discovery proposal batch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.snapshots.proposal import Proposal

__all__ = ["_ProposalBatch"]


@dataclass(frozen=True, kw_only=True)
class _ProposalBatch:
    draft_id: DiscoveryDraftId
    ordinal: int
    proposals: tuple[Proposal, ...]
