"""SQLAlchemy storage for case version."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.review.infrastructure.rows.scoped import _Scoped
from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_CaseVersion"]


@final
class _CaseVersion(_Scoped, SqlAlchemyBase):
    __tablename__ = "dk_review_case_version"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "model_id", "identity"],
            ["dk_review_case.project_id", "dk_review_case.model_id", "dk_review_case.id"],
        ),
    )

    identity: Mapped[str] = mapped_column(String, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
