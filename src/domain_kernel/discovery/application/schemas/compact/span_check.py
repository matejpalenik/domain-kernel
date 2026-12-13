"""Discovery span check."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.expected_link import _ExpectedLink
from domain_kernel.discovery.application.schemas.compact.index import _Index
from domain_kernel.discovery.application.schemas.compact.span_ids import _SpanIds
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_SpanCheck"]


class _SpanCheck(_Record):
    """A facet check whose evidence is identified by issued span IDs."""

    facet_id: _Index
    example: _Text | None
    contrast: _Text | None
    status: Literal["supported", "missing_model", "insufficient", "clarify"]
    concepts: list[_Name]
    links: Annotated[list[_ExpectedLink], Field(max_length=4)]
    witnesses: _SpanIds
    reason: _Text
