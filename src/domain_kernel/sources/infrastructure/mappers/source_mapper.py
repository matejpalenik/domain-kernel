"""Translate source snapshots and revision identities into storage columns."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.infrastructure.rows.revision_row import _RevisionRow

if TYPE_CHECKING:
    from domain_kernel.sources.domain.models import (
        Source,
        SourceRevision,
    )


@final
class SourceMapper:
    """Translate source snapshots and revision identities into storage columns."""

    @staticmethod
    def to_values(*, source: Source, data: bytes) -> dict[str, str | int | bytes]:
        """Return the insert columns for the exact source snapshot."""
        return {
            "project_id": source.project_id.value,
            "identity": source.id.value,
            "name": source.name,
            "version": source.version,
            "data": data,
        }

    @staticmethod
    def revision_row(*, revision: SourceRevision) -> _RevisionRow:
        """Build the row for one immutable source revision."""
        return _RevisionRow(
            project_id=revision.project_id.value,
            source_id=revision.source_id.value,
            revision_id=revision.revision_id.value,
            data=RecordCodec.encode(value=revision),
        )
