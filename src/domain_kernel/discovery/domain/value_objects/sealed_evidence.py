"""Bounded payload and binding for the parent owner's fenced persistence operation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.evidence_receipt import EvidenceReceipt


@dataclass(frozen=True, slots=True, kw_only=True)
class SealedEvidence:
    """Bounded payload and binding for the parent owner's fenced persistence operation."""

    receipt: EvidenceReceipt
    payload: bytes
