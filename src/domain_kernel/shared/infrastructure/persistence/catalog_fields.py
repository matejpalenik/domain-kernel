"""Validate catalog discriminators and timestamps before constructing SDK values."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, final

from sqlalchemy import String, literal, select, union_all

from domain_kernel.diagnostics import DatabaseCompatibilityError, DatabaseInspection
from domain_kernel.modeling.domain.enums.model_kind import ModelKind
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.model_row import ModelRow
from domain_kernel.shared.infrastructure.persistence.rows.project_row import ProjectRow

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection


def incompatible(
    *,
    reason: str,
    schema: str | None = None,
    family: str | None = None,
    version: int | None = None,
    generation: str | None = None,
) -> DatabaseInspection:
    """Keep arbitrary file contents, paths and SQL out of diagnostics."""
    return DatabaseInspection(
        status="incompatible",
        code="database_format",
        schema_version=schema,
        generation=generation,
        record_family=family,
        record_version=version,
        recovery_guidance=(
            f"{reason} Preserve the original. Use the matching SDK on a private copy "
            "to recover or export historical records."
        ),
    )


def _invalid() -> DatabaseCompatibilityError:
    return DatabaseCompatibilityError(
        inspection=incompatible(reason="Stored catalog metadata is incompatible.")
    )


@final
class CatalogFields:
    """Apply the same safe conversions on scoped reads and full workspace checks."""

    @staticmethod
    def timestamp(value: str, /) -> datetime:
        """Require the aware timestamps written by the SDK."""
        try:
            stamp = datetime.fromisoformat(value)
            if stamp.utcoffset() is None:
                raise _invalid()
        except (ValueError, TypeError):
            raise _invalid() from None
        return stamp

    @staticmethod
    def model_kind(value: str, /) -> ModelKind:
        """Keep unfamiliar persisted enum strings out of diagnostics."""
        try:
            return ModelKind(value)
        except (TypeError, ValueError):
            raise _invalid() from None

    @staticmethod
    def audit(action: str, outcome: str, /) -> tuple[AuditAction, AuditOutcome]:
        """Restore only the registered audit action and outcome names."""
        try:
            return AuditAction(action), AuditOutcome(outcome)
        except (TypeError, ValueError):
            raise _invalid() from None

    @staticmethod
    async def verify(*, connection: AsyncConnection) -> None:
        """Validate the scalar metadata that precedes scoped record decoding."""
        empty = literal("", String)
        query = union_all(
            select(literal("project"), ProjectRow.created_at, empty, empty),
            select(literal("model"), ModelRow.created_at, ModelRow.kind, empty),
            select(literal("audit"), AuditRow.recorded_at, AuditRow.action, AuditRow.outcome),
        )
        result = await connection.stream(query)
        try:
            async for kind, stamp, tag, outcome in result.yield_per(128):
                _ = CatalogFields.timestamp(stamp)
                if kind == "model":
                    _ = CatalogFields.model_kind(tag)
                elif kind == "audit":
                    _ = CatalogFields.audit(tag, outcome)
        finally:
            await result.close()
