"""Discovery extraction intent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.snapshots.proposal import Proposal
    from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.sources.domain.models import SourceRevision


@dataclass(frozen=True, kw_only=True)
class ExtractionIntent:
    """Immutable context and prompt recorded before asking the provider."""

    id: DiscoveryDraftId
    run_id: DiscoveryRunId
    context: InterpretationContext
    source_revisions: tuple[SourceRevision, ...]
    prompt: DiscoveryPrompt
    processing_fingerprint: str

    @staticmethod
    def proposals_match(
        *, proposals: Sequence[Proposal], scope: ModelScope, revisions: Sequence[SourceRevision]
    ) -> bool:
        """Check the same model and cited revisions for a whole draft or a single batch."""
        return all(
            proposal.scope == scope
            and all(citation.source in revisions for citation in proposal.evidence)
            for proposal in proposals
        )
