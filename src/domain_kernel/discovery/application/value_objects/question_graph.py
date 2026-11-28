"""Discovery question graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.compact.draft import _Draft
    from domain_kernel.discovery.application.schemas.compact.question_test import _QuestionTest
    from domain_kernel.discovery.application.schemas.compact.relationship import _Relationship


__all__ = ["_QuestionGraph"]


@dataclass(frozen=True, kw_only=True)
class _QuestionGraph:
    """The concepts, links, and clarifications protected by a completed question check."""

    concepts: set[str]
    links: dict[str, _Relationship]
    clarifications: set[str]

    @classmethod
    def read(cls, *, draft: _Draft, approved: set[str]) -> _QuestionGraph:
        """Index the admitted draft and approved concepts for question verification."""
        return cls(
            concepts=approved | {row.name for row in draft.concepts},
            links={row.name: row for row in draft.relationships},
            clarifications={q for row in draft.questions for q in row.question_ids},
        )

    def matches(self, *, test: _QuestionTest) -> bool:
        """Check whether the test still describes the current graph."""
        if test.status == "clarify":
            return test.question_id in self.clarifications

        if test.status not in ("supported", "missing_model"):
            return True

        passed = set(test.concepts) <= self.concepts and all(
            (row := self.links.get(link.name)) is not None
            and (row.source, row.target) == (link.source, link.target)
            and all(slot <= len(row.qualifiers) + 1 for slot in link.condition_slots)
            for link in test.links
        )

        return passed == (test.status == "supported")
