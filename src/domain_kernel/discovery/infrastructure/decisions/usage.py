"""Discovery usage."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = ["_Usage"]


class _Usage(BaseModel, strict=True):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
