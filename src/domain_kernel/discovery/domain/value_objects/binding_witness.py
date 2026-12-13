"""Discovery binding witness."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, kw_only=True)
class BindingWitness:
    """The issued citation and quotation that support an action or identity decision."""

    evidence: Evidence
    quote: str

    def __post_init__(self) -> None:
        """Require a nonblank quotation from a recorded source."""
        RuntimeTypeValidation.require_exact(
            value=self.evidence, expected=Evidence, field="Binding evidence"
        )
        TextValidation.require_text(value=self.quote, field="Binding quotation")
