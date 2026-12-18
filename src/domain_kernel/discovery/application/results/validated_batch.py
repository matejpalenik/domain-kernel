"""Detached, structurally checked proposals with no review or admission authority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.discovery.domain.value_objects.proposal_member import ProposalMember
    from domain_kernel.shared.diagnostics.issue import Issue
    from domain_kernel.shared.domain.value_objects.definition_support import ProposedSupport
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class ValidatedBatch:
    """Detached, structurally checked proposals with no review or admission authority."""

    batch: ProposalBatch
    support: tuple[ProposedSupport, ...]
    members: tuple[ProposalMember, ...]
    reference_digest: ContentHash
    unsupported: tuple[Issue, ...]
