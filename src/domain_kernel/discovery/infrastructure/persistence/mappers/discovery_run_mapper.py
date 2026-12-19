"""Translate discovery snapshots into their scoped checkpoint rows."""

from __future__ import annotations

from typing import final

from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords


@final
class DiscoveryRunMapper:
    """Translate discovery snapshots into their scoped checkpoint rows."""

    @staticmethod
    def from_row(*, row: _DiscoveryRow) -> DiscoveryRun:
        """Restore the checkpoint only if it matches the selected row."""
        key = RecordKey(
            project_id=row.project_id, model_id=row.model_id, identifier=row.id, version=row.version
        )
        return StoredRecords.decode(content=row.content, expected=DiscoveryRun, key=key)

    @staticmethod
    def to_row(*, run: DiscoveryRun) -> _DiscoveryRow:
        """Build the initial run row with its canonical checkpoint."""
        state = run.snapshot
        return _DiscoveryRow(
            project_id=state.scope.project_id.value,
            model_id=state.scope.model_id.value,
            id=state.id.value,
            version=state.version,
            content=RecordCodec.encode(value=run),
        )
