"""Versioned correspondence attached to the exact response or returned work."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import (
        StrategyInvocationId,
    )
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
    from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
    from domain_kernel.discovery.domain.value_objects.verified_reference import VerifiedReference
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceClosure:
    """Versioned correspondence attached to the exact response or returned work."""

    version: int
    context: EvidenceContext
    invocation_id: StrategyInvocationId
    manifest: ContentHash
    request: str | None
    attempt: str | None
    result: ContentHash
    issued: tuple[IssuedEvidence, ...]
    references: tuple[VerifiedReference, ...]
