"""Discovery facet test."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.expected_link import _ExpectedLink
from domain_kernel.discovery.application.schemas.compact.index import _Index
from domain_kernel.discovery.application.schemas.compact.question_test import _QuestionTest
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.evidence.witness import Witness
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

if TYPE_CHECKING:
    from domain_kernel.discovery.application.value_objects.facet import Facet


__all__ = ["_FacetTest"]


class _FacetTest(_Record):
    """A question check tied to its issued facet and supporting witnesses."""

    facet_id: _Index
    example: _Text | None
    contrast: _Text | None
    status: Literal["supported", "missing_model", "insufficient", "clarify"]
    concepts: list[_Name]
    links: Annotated[list[_ExpectedLink], Field(max_length=4)]
    witnesses: Annotated[list[Witness], Field(max_length=6)]
    reason: _Text

    def checked_as(self, *, facet: Facet) -> _QuestionTest:
        """Associate the returned result with its original question facet."""
        return _QuestionTest(
            question_id=facet.question_id,
            facet=facet.text,
            example=self.example,
            contrast=self.contrast,
            status=self.status,
            concepts=self.concepts,
            links=self.links,
            witnesses=self.witnesses,
            reason=self.reason,
        )
