"""Discovery discovery failure."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import SourceRevision

if TYPE_CHECKING:
    from domain_kernel.shared.diagnostics.issue_severity import IssueSeverity


@dataclass(frozen=True, kw_only=True)
class DiscoveryFailure:
    """A sanitized failure at an exact source revision or run stage."""

    source_label: str
    source: SourceRevision | None
    issue: Issue
    retryable: bool

    def __post_init__(self) -> None:
        """Keep the single structured diagnostic and its scope."""
        TextValidation.require_text(value=self.source_label, field="Discovery source label")
        if self.source is not None:
            RuntimeTypeValidation.require_exact(
                value=self.source, expected=SourceRevision, field="Discovery source"
            )

        RuntimeTypeValidation.require_exact(
            value=self.issue, expected=Issue, field="Discovery issue"
        )
        RuntimeTypeValidation.require_exact(
            value=self.retryable, expected=bool, field="Retryability"
        )

    @property
    def message(self) -> str:
        """Return the underlying sanitized issue message."""
        return self.issue.message

    @property
    def code(self) -> str:
        """Return the underlying stable issue code."""
        return self.issue.code

    @property
    def severity(self) -> IssueSeverity:
        """Return the underlying issue severity."""
        return self.issue.severity
