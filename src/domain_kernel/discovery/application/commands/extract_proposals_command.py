"""Capture the authored inputs for standalone proposal extraction."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.sources.domain.models import SourceRevision
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ExtractProposalsCommand:
    """Capture the authored inputs for standalone proposal extraction."""

    actor: str
    context: InterpretationContext
    source_revisions: Sequence[SourceRevision]
    additional_instructions: str | None
    prompt_override: str | None
    idempotency_key: str | None
    on_progress: ProgressCallback | None
