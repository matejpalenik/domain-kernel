"""Discovery question test."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.expected_link import _ExpectedLink
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.evidence.witness import Witness
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_QuestionTest"]


class _QuestionTest(_Record):
    """An evidence-backed example and contrast for an issued question."""

    question_id: _Text
    facet: _Text
    example: _Text | None
    contrast: _Text | None
    status: Literal["supported", "missing_model", "insufficient", "clarify"]
    concepts: list[_Name]
    links: Annotated[list[_ExpectedLink], Field(max_length=4)]
    witnesses: Annotated[list[Witness], Field(max_length=6)]
    reason: _Text
