"""Discovery discovery window."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, kw_only=True)
class DiscoveryWindow:
    """Half-open Unicode offsets within the original evidence excerpt."""

    evidence: Evidence
    start: int
    end: int
    completed: bool
    reason: str | None = None

    def __post_init__(self) -> None:
        """Keep a nonempty source span and its coverage disposition together."""
        RuntimeTypeValidation.require_exact(
            value=self.evidence, expected=Evidence, field="Discovery window evidence"
        )
        RuntimeTypeValidation.require_exact(
            value=self.start, expected=int, field="Discovery window start"
        )
        RuntimeTypeValidation.require_exact(
            value=self.end, expected=int, field="Discovery window end"
        )
        RuntimeTypeValidation.require_exact(
            value=self.completed, expected=bool, field="Discovery window disposition"
        )
        if not 0 <= self.start < self.end or self.completed != (self.reason is None):
            raise ValueError("Use a nonempty source span and explain any deferred work.")

        if self.reason is not None:
            TextValidation.require_text(value=self.reason, field="Deferred reason")
