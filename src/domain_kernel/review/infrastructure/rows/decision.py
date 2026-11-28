"""SQLAlchemy storage for decision."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.review.infrastructure.rows.scoped import _Scoped
from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_Decision"]


@final
class _Decision(_Scoped, SqlAlchemyBase):
    __tablename__ = "dk_decision"
    __table_args__: tuple[ForeignKeyConstraint | UniqueConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "model_id", "case_id"],
            ["dk_review_case.project_id", "dk_review_case.model_id", "dk_review_case.id"],
        ),
        UniqueConstraint("project_id", "model_id", "case_id", "version", name="dk_case_decision"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    case_id: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    receipt: Mapped[bytes] = mapped_column(LargeBinary)
