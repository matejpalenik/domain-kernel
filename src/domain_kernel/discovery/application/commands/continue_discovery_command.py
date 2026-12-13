"""Start a linked run for deferred spans using the inspected model context."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ContinueDiscoveryCommand:
    """Start a linked run for deferred spans using the inspected model context."""

    actor: str
    run_id: DiscoveryRunId
    context: InterpretationContext
    idempotency_key: str | None
