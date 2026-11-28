"""Discovery glossary entry."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.index import _Index
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_GlossaryEntry"]


class _GlossaryEntry(_Record):
    """An observed term and the source passages that establish its meaning."""

    term: _Text
    kind: Literal["type", "role", "attribute", "value", "example", "predicate", "rule"]
    meaning: _Text
    citations: Annotated[list[_Index], Field(min_length=1, max_length=4)]
