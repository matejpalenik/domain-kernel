"""Store an immutable selected pack alongside the model's other SQLite state."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from domain_kernel.reference_packs.application.selection_ports import SelectedPacks
from domain_kernel.reference_packs.domain.changes import pack_pin
from domain_kernel.reference_packs.infrastructure.mappers.selected_pack_mapper import (
    SelectedPackMapper,
)
from domain_kernel.reference_packs.infrastructure.rows.selected_pack_row import SelectedPackRow
from domain_kernel.shared.errors.stale_state_error import StaleStateError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.modeling.domain.models import ReferencePackPin
    from domain_kernel.reference_packs.api.packs import ReferencePack
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class SQLiteSelectedPacks(SelectedPacks):
    """Persist and load the pack selected in the owning operation."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the model creation and review transaction."""
        self._session = session

    @override
    async def attach(self, *, scope: ModelScope, pack: ReferencePack) -> None:
        """Save the exact optional materialization within model creation."""
        self._session.add(SelectedPackMapper.to_row(scope=scope, pack=pack))
        await self._session.flush()

    @override
    async def get(self, *, scope: ModelScope) -> ReferencePack | None:
        """Verify the persisted canonical bytes against the selected metadata."""
        row = await self._row(scope=scope)
        if row is None:
            return None
        return SelectedPackMapper.from_row(row=row)

    async def _row(self, *, scope: ModelScope) -> SelectedPackRow | None:
        return await self._session.get(
            SelectedPackRow, (scope.project_id.value, scope.model_id.value)
        )

    @override
    async def replace(
        self, *, scope: ModelScope, previous: ReferencePackPin | None, pack: ReferencePack | None
    ) -> None:
        """Apply a new working selection while preserving historical review snapshots."""
        row = await self._row(scope=scope)
        current = None if row is None else SelectedPackMapper.from_row(row=row)
        if pack_pin(pack=current) != previous:
            raise StaleStateError(message="Reload the current reference pack before accepting.")
        if row is None:
            if pack is not None:
                await self.attach(scope=scope, pack=pack)
        elif pack is None:
            await self._session.delete(row)
        else:
            values = SelectedPackMapper.to_values(pack=pack)
            row.payload = values["payload"]
            row.key = values["key"]
            row.version = values["version"]
            row.content_hash = values["content_hash"]

        await self._session.flush()
