"""Discovery endpoint binding."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, kw_only=True)
class EndpointBinding:
    """One source occurrence and its chosen concept, when resolved."""

    mention_id: str
    evidence: Evidence
    start: int
    end: int
    quote: str
    definition_id: DefinitionId | None
    definition_revision: int | None

    def __post_init__(self) -> None:
        """Keep the exact character span and definition pin together."""
        TextValidation.require_text(value=self.mention_id, field="Endpoint mention")
        TextValidation.require_text(value=self.quote, field="Endpoint quotation")
        RuntimeTypeValidation.require_exact(
            value=self.evidence, expected=Evidence, field="Endpoint evidence"
        )
        RuntimeTypeValidation.require_exact(value=self.start, expected=int, field="Endpoint start")
        RuntimeTypeValidation.require_exact(value=self.end, expected=int, field="Endpoint end")
        if self.start < 0 or self.end - self.start != len(self.quote):
            raise ValueError("Use the exact nonempty endpoint span.")

        if self.definition_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.definition_id, expected=DefinitionId, field="Endpoint concept"
            )
            if type(self.definition_revision) is not int or self.definition_revision < 1:
                raise ValueError("Pin the endpoint definition revision.")
        elif self.definition_revision is not None:
            raise ValueError("Supply the endpoint definition with its revision.")
