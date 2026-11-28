"""Discovery batched draft."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft


__all__ = ["_BatchedDraft"]


@dataclass(frozen=True, kw_only=True)
class _BatchedDraft:
    draft: DiscoveryDraft
    count: int
    batch_count: int
