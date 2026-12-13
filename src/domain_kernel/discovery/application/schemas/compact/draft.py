"""Discovery draft."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.schemas.compact.clarification import _Clarification
from domain_kernel.discovery.application.schemas.compact.concept import _Concept
from domain_kernel.discovery.application.schemas.compact.relationship import _Relationship
from domain_kernel.discovery.application.schemas.model.record import _Record

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from domain_kernel.discovery.application.schemas.compact.entry import _Entry
    from domain_kernel.discovery.application.schemas.compact.span_entry import _SpanEntry


__all__ = ["_Draft"]


class _Draft(_Record):
    """The concepts, relationships, and open questions admitted against source evidence."""

    concepts: list[_Concept]
    relationships: list[_Relationship]
    questions: list[_Clarification]

    def entries(self) -> tuple[_Entry, ...]:
        """Return concept, relationship, and clarification rows in provider order."""
        return (*self.concepts, *self.relationships, *self.questions)

    @staticmethod
    def from_entries(*, entries: Iterable[_Entry]) -> _Draft:
        """Group bound proposals by kind while preserving their input order."""
        rows = tuple(entries)
        return _Draft(
            concepts=[
                r for r in rows if isinstance(r, _Concept) and not isinstance(r, _Relationship)
            ],
            relationships=[r for r in rows if isinstance(r, _Relationship)],
            questions=[r for r in rows if isinstance(r, _Clarification)],
        )

    @staticmethod
    def require_distinct(*, entries: Sequence[_Entry | _SpanEntry], maximum: int) -> None:
        """Enforce the draft size bound and unique proposal names."""
        if len(entries) > maximum:
            raise InferenceError(message="Keep the draft within the schema review limit.")

        if len({entry.name for entry in entries}) != len(entries):
            raise InferenceError(message="Use one unique name for each proposed item.")

    @staticmethod
    def connected(*, candidate: _Draft, approved: set[str]) -> _Draft:
        """Keep new concepts and relationships whose endpoints resolve."""
        concepts = [row for row in candidate.concepts if row.name not in approved]
        endpoints = approved | {row.name for row in concepts}
        return candidate.model_copy(
            update={
                "concepts": concepts,
                "relationships": [
                    row for row in candidate.relationships if {row.source, row.target} <= endpoints
                ],
            }
        )
