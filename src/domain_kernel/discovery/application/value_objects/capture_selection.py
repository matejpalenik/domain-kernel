"""Trusted ordered selection supplied by the invocation owner."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.types.source_role import SourceRole
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.models import IngestedSource


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureSelection:
    """Trusted ordered selection supplied by the invocation owner."""

    inspected: IngestedSource = field(repr=False)
    role: SourceRole = "unknown"
    allowed: frozenset[EvidenceId] | None = None
