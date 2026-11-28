"""Discovery transport record."""

from __future__ import annotations

from typing import (
    ClassVar,
)

from pydantic import BaseModel, ConfigDict

__all__ = ["_TransportRecord"]


class _TransportRecord(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="ignore",
        strict=True,
        hide_input_in_errors=True,
    )
