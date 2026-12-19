"""Store ordered same-project release selections in SQLite."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from sqlalchemy import delete

from domain_kernel.modeling.application.dependencies import WritableDependencyPins
from domain_kernel.modeling.infrastructure.mappers.dependency_pin_mapper import DependencyPinMapper
from domain_kernel.modeling.infrastructure.registered_pins import registered_pin, selected_releases
from domain_kernel.modeling.infrastructure.rows.dependency_row import _DependencyRow
from domain_kernel.shared.errors.stale_state_error import StaleStateError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


@final
class SQLiteDependencyPins(WritableDependencyPins):
    """Read exact selections and attach validated pins on model creation."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the current operation's session."""
        self._session = session

    async def attach(self, *, scope: ModelScope, pins: Sequence[ModelVersion]) -> None:
        """Save the order and hashes of an already verified selection."""
        self._session.add_all(
            DependencyPinMapper.to_row(scope=scope, pin=pin, position=position)
            for position, pin in enumerate(pins)
        )
        await self._session.flush()

    @override
    async def pins(self, *, scope: ModelScope) -> tuple[ModelVersion, ...]:
        matches = await self._session.stream(
            selected_releases(_DependencyRow)
            .where(
                _DependencyRow.project_id == scope.project_id.value,
                _DependencyRow.model_id == scope.model_id.value,
            )
            .order_by(_DependencyRow.position)
        )
        return tuple([registered_pin(pin, release) async for pin, release in matches.yield_per(8)])

    @override
    async def replace(
        self,
        *,
        scope: ModelScope,
        before: Sequence[ModelVersion],
        after: Sequence[ModelVersion],
    ) -> None:
        if await self.pins(scope=scope) != before:
            raise StaleStateError(message="Reload and inspect the workspace's selected releases")
        _ = await self._session.execute(
            delete(_DependencyRow).where(
                _DependencyRow.project_id == scope.project_id.value,
                _DependencyRow.model_id == scope.model_id.value,
            ),
        )
        await self.attach(scope=scope, pins=after)
