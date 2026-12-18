"""Trusted commitments to original run intent, strategy, approved context and pins."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceContext:
    """Trusted commitments to original run intent, strategy, approved context and pins."""

    scope: ModelScope
    run_id: DiscoveryRunId
    intent: ContentHash
    strategy: ContentHash
    approved: ContentHash
    pins: ContentHash
