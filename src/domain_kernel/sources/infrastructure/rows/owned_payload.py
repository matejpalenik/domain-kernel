"""SQLAlchemy storage for owned payload."""

from __future__ import annotations

from sqlalchemy import (
    ForeignKey,
    LargeBinary,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

__all__ = ["_OwnedPayload"]


class _OwnedPayload:
    project_id: Mapped[str] = mapped_column(ForeignKey("dk_project.id"), primary_key=True)
    identity: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
