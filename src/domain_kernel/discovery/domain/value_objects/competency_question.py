"""Discovery competency question."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.shared.validators.text_validation import TextValidation


@dataclass(frozen=True, kw_only=True)
class CompetencyQuestion:
    """One business question the proposed model should help answer."""

    id: str
    text: str

    def __post_init__(self) -> None:
        """Require a stable identifier and a question."""
        TextValidation.require_text(value=self.id, field="Competency question ID")
        TextValidation.require_text(value=self.text, field="Competency question text")
        if self.id != self.id.strip():
            raise ValueError("Use a stable competency question ID without surrounding whitespace.")
