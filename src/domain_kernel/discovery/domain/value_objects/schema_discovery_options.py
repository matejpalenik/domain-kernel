"""Discovery schema discovery options."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from domain_kernel.discovery.domain.value_objects.competency_question import CompetencyQuestion
from domain_kernel.discovery.domain.value_objects.discovery_source_context import (
    DiscoverySourceContext,
)
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation


@dataclass(frozen=True, kw_only=True)
class SchemaDiscoveryOptions:
    """Pin the business purpose and source context used by schema discovery."""

    competency_questions: tuple[CompetencyQuestion, ...] = ()
    source_context: tuple[DiscoverySourceContext, ...] = ()
    as_of: date | None = None

    def __post_init__(self) -> None:
        """Capture one purpose and context per revision."""
        questions = SequenceValidation.snapshot_sequence(
            items=self.competency_questions,
            item_type=CompetencyQuestion,
            field="Competency questions",
        )
        contexts = SequenceValidation.snapshot_sequence(
            items=self.source_context, item_type=DiscoverySourceContext, field="Source contexts"
        )
        if len({question.id for question in questions}) != len(questions):
            raise ValueError("Supply distinct competency question IDs.")

        if len({context.revision for context in contexts}) != len(contexts):
            raise ValueError("Supply one context per exact source revision.")

        if self.as_of is not None:
            RuntimeTypeValidation.require_exact(
                value=self.as_of, expected=date, field="Discovery as-of date"
            )

        object.__setattr__(self, "competency_questions", questions)
        object.__setattr__(self, "source_context", contexts)
