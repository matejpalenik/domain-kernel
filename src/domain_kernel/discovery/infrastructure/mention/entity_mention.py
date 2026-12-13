"""Discovery entity mention."""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class EntityMention(BaseModel):
    """A candidate span at zero-based offsets in the original passage."""

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="ignore", frozen=True)
    label: str
    text: str
    start: int
    end: int
