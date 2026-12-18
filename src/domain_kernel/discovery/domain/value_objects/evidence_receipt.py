"""Independent parent-record commitments supplied only by the trusted SDK owner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import (
        StrategyInvocationId,
    )
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceReceipt:
    """Independent parent-record commitments supplied only by the trusted SDK owner."""

    context: EvidenceContext
    invocation_id: StrategyInvocationId
    manifest: ContentHash
    request: str | None
    attempt: str | None
    result: ContentHash
    closure: ContentHash
