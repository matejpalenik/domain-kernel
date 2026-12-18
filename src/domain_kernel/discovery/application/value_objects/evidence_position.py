"""A private position whose registry exists for exactly one immutable manifest."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidencePosition:
    """A private position whose registry exists for exactly one immutable manifest."""

    capture: int
    offset: int
    filtered: EvidenceCaptureId | None
    limit: int
