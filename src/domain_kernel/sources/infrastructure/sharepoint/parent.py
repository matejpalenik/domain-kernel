"""Graph parent identity and drive binding."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = ["_Parent"]


class _Parent(BaseModel):
    """Graph parent identity and drive binding."""

    id: str
    drive_id: str = Field(alias="driveId")
