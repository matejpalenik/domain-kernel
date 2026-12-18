"""The witness inventory frozen before one request or at custom strategy return."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import (
        StrategyInvocationId,
    )
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
    from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class OfferedEvidence:
    """The witness inventory frozen before one request or at custom strategy return."""

    invocation_id: StrategyInvocationId
    manifest: ContentHash
    context: EvidenceContext
    request: str | None
    attempt: str | None
    issued: tuple[IssuedEvidence, ...]
