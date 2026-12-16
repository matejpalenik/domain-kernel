"""Translate the materialized reference pack and its persisted pin."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.models import ReferencePackPin
from domain_kernel.reference_packs.infrastructure.rows.selected_pack_row import SelectedPackRow
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from domain_kernel.reference_packs.api.packs import ReferencePack
    from domain_kernel.reference_packs.infrastructure.mappers._selected_pack_values import (
        _SelectedPackValues,
    )
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class SelectedPackMapper:
    """Translate the materialized reference pack and its persisted pin."""

    @staticmethod
    def to_row(*, scope: ModelScope, pack: ReferencePack) -> SelectedPackRow:
        """Build a row for the exact pack selected in this model."""
        return SelectedPackRow(
            project_id=scope.project_id.value,
            model_id=scope.model_id.value,
            **SelectedPackMapper.to_values(pack=pack),
        )

    @staticmethod
    def to_values(*, pack: ReferencePack) -> _SelectedPackValues:
        """Capture the exact materialized payload and its pin columns."""
        return {
            "key": pack.pin.key,
            "version": pack.pin.version,
            "content_hash": pack.pin.content_hash.value,
            "payload": pack.serialize(),
        }

    @staticmethod
    def from_row(*, row: SelectedPackRow) -> ReferencePack:
        """Restore the selected pack and verify it matches the stored pin."""
        pack = StoredRecords.pack(content=row.payload, identifier=row.model_id)
        pin = ReferencePackPin(
            key=row.key,
            version=row.version,
            content_hash=ContentHash(value=row.content_hash),
        )
        if pack.pin != pin:
            raise StaleStateError(message="Restore the exact materialized workspace pack.")
        return pack
