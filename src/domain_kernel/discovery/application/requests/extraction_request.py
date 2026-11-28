"""Discovery extraction request."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
    from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.sources.domain.models import SourceRevision


@dataclass(frozen=True, kw_only=True)
class ExtractionRequest:
    """An exact interpretation request retained before provider execution."""

    context: InterpretationContext
    revisions: tuple[SourceRevision, ...]
    prompt: DiscoveryPrompt
    schema: str
    callback: ProgressCallback | None
    run_id: DiscoveryRunId | None = None
    ancestry: tuple[DiscoveryDraft, ...] = ()
    schema_version: str | None = None
    schema_sources: tuple[DiscoveryDraft, ...] | None = None
    schema_prior: DiscoveryDraft | None = None
