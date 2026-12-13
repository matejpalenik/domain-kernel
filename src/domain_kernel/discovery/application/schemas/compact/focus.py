"""Discovery focus."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.index import _Index
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_Focus"]


class _Focus(_Record):
    """One question with retrieval queries and the passage indexes to inspect."""

    question_id: _Text
    queries: Annotated[list[_Text], Field(min_length=1, max_length=5)]
    passages: Annotated[list[_Index], Field(max_length=6)]
