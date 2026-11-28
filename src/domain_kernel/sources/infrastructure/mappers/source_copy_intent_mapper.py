"""Translate source copy intent into a scoped persistence row."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.infrastructure.rows.copy_intent_row import _CopyIntentRow

if TYPE_CHECKING:
    from domain_kernel.projects.domain.identifiers.project_id import ProjectId
    from domain_kernel.sources.domain.models import (
        OriginalWriteIntent,
    )


@final
class SourceCopyIntentMapper:
    """Translate source copy intent into a scoped persistence row."""

    @staticmethod
    def to_row(*, project_id: ProjectId, key: str, intent: OriginalWriteIntent) -> _CopyIntentRow:
        """Build the row that records the exact reserved copy intent."""
        return _CopyIntentRow(
            project_id=project_id.value, identity=key, data=RecordCodec.encode(value=intent)
        )
