"""Discovery sql alchemy extraction."""

from __future__ import annotations

from dataclasses import replace
from itertools import batched
from typing import TYPE_CHECKING, final, override

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.discovery.application.protocols.extraction_repository import ExtractionRepository
from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.batched_draft import _BatchedDraft
from domain_kernel.discovery.infrastructure.persistence.mappers.extraction_draft_mapper import (
    ExtractionDraftMapper,
)
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.discovery.infrastructure.persistence.rows.extraction_row import _ExtractionRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.snapshots.proposal import Proposal
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class SqlAlchemyExtraction(ExtractionRepository):
    """Use an operation-local session for exact scoped drafts."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind a shared session without opening a transaction."""
        self._session = session

    @override
    async def reserve(self, *, intent: ExtractionIntent) -> None:
        """Retain the exact extraction intent before inference starts."""
        self._session.add(
            ExtractionDraftMapper.intent_row(intent=intent),
        )
        await self._session.flush()

    @override
    async def complete(self, *, draft: DiscoveryDraft, batch_size: int | None = None) -> None:
        """Persist a completed draft and its optional proposal batches."""
        saved = await self._row(identifier=draft.id, scope=draft.scope)
        if saved is None or saved.result is not None:
            raise StaleStateError(message="Reload the exact pending extraction capture.")
        if not ExtractionDraftMapper.matches_intent(draft=draft, intent=saved.intent):
            raise StoredRecords.mismatch(
                expected=ExtractionIntent, identifier=saved.identity, content=saved.intent
            )

        if batch_size is None or not draft.proposals:
            saved.result = RecordCodec.encode(value=draft)
        else:
            saved.result = ExtractionDraftMapper.encode_header(draft=draft, batch_size=batch_size)
            for ordinal, group in enumerate(batched(draft.proposals, batch_size, strict=False)):
                self._session.add(
                    ExtractionDraftMapper.batch_row(
                        parent=saved, draft_id=draft.id, ordinal=ordinal, proposals=group
                    )
                )

        await self._session.flush()

    @override
    async def draft(self, *, identifier: DiscoveryDraftId, scope: ModelScope) -> DiscoveryDraft:
        """Restore the exact stored draft and verified proposal batch sequence."""
        saved = await self._row(identifier=identifier, scope=scope)
        if saved is None or saved.result is None:
            raise StaleStateError(message="Reload a completed extraction capture.")

        key = RecordKey(
            project_id=saved.project_id,
            model_id=saved.model_id,
            identifier=saved.identity,
            peer=saved.intent,
        )
        try:
            return StoredRecords.decode(content=saved.result, expected=DiscoveryDraft, key=key)
        except DatabaseCompatibilityError:
            header = StoredRecords.decode(content=saved.result, expected=_BatchedDraft, key=key)

        proposals: list[Proposal] = []
        for ordinal in range(header.batch_count):
            batch = await self._row(
                identifier=ExtractionDraftMapper.batch_id(draft_id=identifier, ordinal=ordinal),
                scope=scope,
            )
            if batch is None or batch.result is None or batch.intent != saved.intent:
                raise StoredRecords.mismatch(
                    expected=_BatchedDraft, identifier=saved.identity, content=saved.result
                )

            record = StoredRecords.decode(
                content=batch.result,
                expected=_ProposalBatch,
                key=RecordKey(
                    project_id=batch.project_id,
                    model_id=batch.model_id,
                    identifier=batch.identity,
                    peer=batch.intent,
                ),
            )
            if record.draft_id != identifier or record.ordinal != ordinal:
                raise StoredRecords.mismatch(
                    expected=_BatchedDraft, identifier=saved.identity, content=saved.result
                )

            proposals.extend(record.proposals)

        if len(proposals) != header.count:
            raise StoredRecords.mismatch(
                expected=_BatchedDraft, identifier=saved.identity, content=saved.result
            )

        try:
            return replace(header.draft, proposals=tuple(proposals))
        except (TypeError, ValueError):
            raise StoredRecords.mismatch(
                expected=_BatchedDraft, identifier=saved.identity, content=saved.result
            ) from None

    async def _row(
        self,
        *,
        identifier: DiscoveryDraftId,
        scope: ModelScope,
    ) -> _ExtractionRow | None:
        """Read an extraction row scoped to the exact model and draft."""
        return await self._session.get(
            _ExtractionRow,
            (scope.project_id.value, scope.model_id.value, identifier.value),
        )
