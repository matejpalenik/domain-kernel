"""Independent invocation allowances. Repeated pages consume reads and delivered bytes."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceReadLimits:
    """Independent invocation allowances. Repeated pages consume reads and delivered bytes."""

    max_page_bytes: int
    max_total_bytes: int
    max_page_reads: int
    max_distinct_captures: int
    max_issued_witnesses: int
    max_elapsed_seconds: float
    max_concurrent_reads: int

    def __post_init__(self) -> None:
        """Bound all counters and require a positive finite lifetime."""
        for limit in (
            self.max_page_bytes,
            self.max_total_bytes,
            self.max_page_reads,
            self.max_distinct_captures,
            self.max_issued_witnesses,
            self.max_concurrent_reads,
        ):
            if type(limit) is not int or limit <= 0:
                raise ValueError("Supply exact positive evidence allowances.")
        duration = self.max_elapsed_seconds
        if type(duration) not in (int, float) or not isfinite(duration) or duration <= 0:
            raise ValueError("Supply a finite positive evidence lifetime.")
