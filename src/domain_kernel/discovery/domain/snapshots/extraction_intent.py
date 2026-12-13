"""Discovery extraction intent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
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
