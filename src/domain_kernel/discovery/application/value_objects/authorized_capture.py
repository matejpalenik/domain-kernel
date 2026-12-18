"""Keep row coordinates and any narrower citation selection inside Discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from domain_kernel.sources.domain.coverage import CoverageStatus

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.evidence_capture import EvidenceCapture
    from domain_kernel.sources.application.capture_access import CapturePin
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorizedCapture:
    """Keep row coordinates and any narrower citation selection inside Discovery."""

    pin: CapturePin = field(repr=False)
    header: EvidenceCapture
    allowed: frozenset[EvidenceId] | None

    @property
    def incomplete(self) -> bool:
        """Distinguish a known empty capture from an unprocessed original."""
        coverage = self.header.coverage
        if not coverage:
            return self.header.evidence_count == 0
        return any(
            unit.status not in (CoverageStatus.PROCESSED, CoverageStatus.EMPTY) for unit in coverage
        ) or (
            self.header.evidence_count == 0
            and any(unit.status is CoverageStatus.PROCESSED for unit in coverage)
        )
