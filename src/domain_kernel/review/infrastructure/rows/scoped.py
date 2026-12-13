"""SQLAlchemy storage for scoped."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

if TYPE_CHECKING:
    from sqlalchemy.sql.elements import ColumnElement

    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope

__all__ = ["_Scoped"]


class _Scoped:
    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    model_id: Mapped[str] = mapped_column(String, primary_key=True)

    @staticmethod
    def predicates(*, row: type[_Scoped], scope: ModelScope) -> tuple[ColumnElement[bool], ...]:
        """Bind a mapped row to the exact project and model scope."""
        return row.project_id == scope.project_id.value, row.model_id == scope.model_id.value
