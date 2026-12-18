"""Monotonic observed allowances at an issuance boundary."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceUsage:
    """Monotonic observed allowances at an issuance boundary."""

    reads: int
    delivered_bytes: int
    captures: int
    witnesses: int
