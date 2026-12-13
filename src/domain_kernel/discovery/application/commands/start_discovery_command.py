"""Capture the exact model, source selection, and retry intent for a new discovery run."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.discovery.domain.value_objects.schema_discovery_options import (
        SchemaDiscoveryOptions,
    )
    from domain_kernel.sources.domain.models import SourceRevision
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class StartDiscoveryCommand:
    """Capture the exact model, source selection, and retry intent for a new discovery run."""

    actor: str
    context: InterpretationContext
    sources: Sequence[SourceRevision]
    additional_instructions: str | None
    prompt_override: str | None
    idempotency_key: str | None
    on_progress: ProgressCallback | None
    schema_options: SchemaDiscoveryOptions | None = None
