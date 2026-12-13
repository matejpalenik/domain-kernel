"""Translate discovery snapshots into their scoped checkpoint rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun


@final
class DiscoveryRunMapper:
    """Translate discovery snapshots into their scoped checkpoint rows."""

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
