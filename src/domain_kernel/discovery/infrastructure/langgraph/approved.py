"""Discovery approved."""

from __future__ import annotations

from pydantic import BaseModel

__all__ = ["_Approved"]


class _Approved(BaseModel):
    name: str
    meaning: str
    kind: str | None = None
