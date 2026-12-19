"""Store prepared scoped alignments in the review transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from sqlalchemy import select

from domain_kernel.reconciliation.application.ports import ReconciliationRepository
from domain_kernel.reconciliation.domain.models import Alignment
from domain_kernel.reconciliation.infrastructure.mappers.alignment_mapper import AlignmentMapper
from domain_kernel.reconciliation.infrastructure.rows.alignment_row import _AlignmentRow
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class SQLiteReconciliation(ReconciliationRepository):
    """Read exact alignments without loading the evidence bytes or a provider."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the current session."""
        self._session = session

    @staticmethod
    def _restore(row: _AlignmentRow, /) -> Alignment:
        return StoredRecords.decode(
            content=row.content,
            expected=Alignment,
            key=RecordKey(
                project_id=row.project_id,
                model_id=row.model_id,
                identifier=row.id,
                related_id=row.draft_id,
            ),
        )

    @override
    async def get(self, *, scope: ModelScope, alignment_id: AlignmentId) -> Alignment:
        payload = await self._session.scalar(
            select(_AlignmentRow).where(
                _AlignmentRow.project_id == scope.project_id.value,
                _AlignmentRow.model_id == scope.model_id.value,
                _AlignmentRow.id == alignment_id.value,
            )
        )
        if payload is None:
            raise StaleStateError(message="Open a prepared alignment from this model.")
        return SQLiteReconciliation._restore(payload)

    @override
    async def for_draft(
        self, *, scope: ModelScope, discovery_id: DiscoveryDraftId
    ) -> Alignment | None:
        payload = await self._session.scalar(
            select(_AlignmentRow).where(
                _AlignmentRow.project_id == scope.project_id.value,
                _AlignmentRow.model_id == scope.model_id.value,
                _AlignmentRow.draft_id == discovery_id.value,
            )
        )
        return None if payload is None else SQLiteReconciliation._restore(payload)

    @override
    async def add(self, *, alignment: Alignment) -> None:
        self._session.add(AlignmentMapper.to_row(alignment=alignment))
        await self._session.flush()
