"""Discovery span graph."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.schemas.compact.span_clarification import (
    _SpanClarification,
)
from domain_kernel.discovery.application.schemas.compact.span_concept import _SpanConcept
from domain_kernel.discovery.application.schemas.compact.span_relationship import _SpanRelationship
from domain_kernel.discovery.application.schemas.model.record import _Record

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.compact.span_entry import _SpanEntry


__all__ = ["_SpanGraph"]


class _SpanGraph(_Record):
    """The proposed concepts, links, and questions in the issued span frame."""

    concepts: list[_SpanConcept]
    relationships: list[_SpanRelationship]
    questions: list[_SpanClarification]

    def entries(self) -> tuple[_SpanEntry, ...]:
        """Return concept, relationship, and clarification rows in provider order."""
        return (*self.concepts, *self.relationships, *self.questions)
