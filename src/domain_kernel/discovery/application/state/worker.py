"""Track one discovery run, its current lease, and its progress callback."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease

__all__ = ["_Worker"]


@dataclass(kw_only=True)
class _Worker:
    """Track one discovery run, its current lease, and its progress callback."""

    invocation: Invocation
    lease: Lease
    run: DiscoveryRun
    progress: ProgressCallback | None
