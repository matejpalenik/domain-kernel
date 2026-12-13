"""Translate ingested source results and profile snapshots into receipt rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow

if TYPE_CHECKING:
    from datetime import datetime

    from domain_kernel.projects.domain.identifiers.project_id import ProjectId
    from domain_kernel.sources.domain.models import (
        IngestedSource,
        SourceProfile,
    )


@final
class IngestionResultMapper:
    """Translate ingested source results and profile snapshots into receipt rows."""

    @staticmethod
    def to_row(  # noqa: PLR0913 - Keep the captured row inputs and recording time explicit.
        *,
        project_id: ProjectId,
        key: str,
        result: IngestedSource,
        profile: SourceProfile | None,
        data: bytes,
        recorded_at: datetime,
    ) -> _IngestionRow:
        """Build the ingestion receipt row with the supplied recording time."""
        return _IngestionRow(
            project_id=project_id.value,
            identity=key,
            data=data,
            source_id=result.source_id.value,
            revision_id=result.revision_id.value,
            recorded_at=recorded_at.isoformat(),
            profile_data=None if profile is None else RecordCodec.encode(value=profile),
        )
