"""Discovery span entry."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.span_ids import _SpanIds
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_SpanEntry"]


class _SpanEntry(_Record):
    """A proposed entry citing issued span IDs and question IDs."""

    name: _Name
    witnesses: _SpanIds
    question_ids: list[_Text]
