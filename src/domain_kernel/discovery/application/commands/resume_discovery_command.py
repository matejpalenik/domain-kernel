"""Resume the exact persisted run under the supplied actor and retry key."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ResumeDiscoveryCommand:
    """Resume the exact persisted run under the supplied actor and retry key."""

    actor: str
    run_id: DiscoveryRunId
    idempotency_key: str | None
    on_progress: ProgressCallback | None
