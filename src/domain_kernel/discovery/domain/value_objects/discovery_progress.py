"""Discovery discovery progress."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.enums.run_status import RunStatus
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@dataclass(frozen=True, kw_only=True)
class DiscoveryProgress:
    """A bounded progress notification for the caller."""

    scope: ModelScope
    run_id: DiscoveryRunId
    stage: RunStatus
    completed: int
    total: int | None
