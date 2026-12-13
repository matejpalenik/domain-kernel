"""Store a workspace's exact direct-baseline publication pin."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from sqlalchemy import select

from domain_kernel.modeling.infrastructure.mappers.baseline_pin_mapper import BaselinePinMapper
from domain_kernel.modeling.infrastructure.rows.baseline_row import _BaselineRow

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


@final
class SQLiteBaseline:
    """Read and attach immutable baseline provenance in the active operation."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the operation's session."""
        self._session = session

    async def attach(self, *, scope: ModelScope, pin: ModelVersion) -> None:
        """Record the registered source of a newly created workspace."""
        self._session.add(BaselinePinMapper.to_row(scope=scope, pin=pin))
        await self._session.flush()

    async def get(self, *, scope: ModelScope) -> ModelVersion | None:
        """Read a detached pin without loading the original publication."""
        row = await self._session.scalar(
            select(_BaselineRow).where(
                _BaselineRow.project_id == scope.project_id.value,
                _BaselineRow.model_id == scope.model_id.value,
            ),
        )
        if row is None:
            return None
        return BaselinePinMapper.from_row(row=row, scope=scope)
