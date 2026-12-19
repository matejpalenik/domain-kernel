"""Discovery sql alchemy extraction."""

from __future__ import annotations

from dataclasses import replace
from itertools import batched
from typing import TYPE_CHECKING, final, override

from sqlalchemy import Nullable, select

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.discovery.application.protocols.extraction_repository import ExtractionRepository
from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.batched_draft import _BatchedDraft
from domain_kernel.discovery.infrastructure.persistence.legacy_extraction import LegacyExtraction
from domain_kernel.discovery.infrastructure.persistence.mappers.extraction_draft_mapper import (
    ExtractionDraftMapper,
)
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.discovery.infrastructure.persistence.rows.extraction_row import _ExtractionRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.mappers.operation_mapper import OperationMapper
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords
from domain_kernel.sources.domain.models import IngestedSource
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.snapshots.proposal import Proposal
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.sources.domain.models import Evidence, SourceRevision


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

        value = await self._restore(saved=saved, content=saved.result)
        owners = await self._session.scalars(
            select(OperationRow)
            .where(
                OperationRow.operation == "extract_proposals",
                OperationRow.project_id == saved.project_id,
                OperationRow.model_key == saved.model_id,
                OperationRow.result_id == saved.identity,
            )
            .limit(2)
        )
        # The repository also supports private reserve/complete calls without an SDK request.
        requests = owners.all()
        if len(requests) > 1:
            raise StoredRecords.mismatch(expected=DiscoveryDraft, identifier=saved.identity)
        if requests:
            await self._check_outcome(row=saved, owner=requests[0], draft=value)
        return value

    async def verify_outcomes(self) -> None:
        """Check completed operations on the reserved snapshot, including warmed clients."""
        op, draft = OperationRow, _ExtractionRow
        pairs = await self._session.stream(
            select(op, Nullable(draft))
            .outerjoin(
                draft,
                (draft.project_id == op.project_id)
                & (draft.model_id == op.model_key)
                & (draft.identity == op.result_id),
            )
            .where(op.operation == "extract_proposals", op.result_id.is_not(None))
        )
        seen: set[tuple[str, str, str]] = set()
        async for owner, row in pairs.yield_per(8):
            if row is None or row.result is None:
                raise StoredRecords.mismatch(expected=DiscoveryDraft, identifier=owner.result_id)
            key = row.project_id, row.model_id, row.identity
            if key in seen:
                raise StoredRecords.mismatch(expected=DiscoveryDraft, identifier=row.identity)
            seen.add(key)
            await self._check_outcome(row=row, owner=owner, draft=None)

    async def _check_outcome(
        self, *, row: _ExtractionRow, owner: OperationRow, draft: DiscoveryDraft | None
    ) -> None:
        """Verify the original draft, independent of how its proposals were partitioned."""
        outcome = OperationMapper.outcome(row=owner)
        if row.result is None or outcome.resource_kind != "discovery_draft":
            raise StoredRecords.mismatch(expected=DiscoveryDraft, identifier=row.identity)
        version = outcome.resource_version
        if version is not None:
            # Inline results have already passed the closed codec. Batch headers need assembly.
            if Hashing.hash_bytes(content=row.result).value == version:
                return
            if draft is None:
                draft = await self._restore(saved=row, content=row.result)
            if Hashing.hash_bytes(content=RecordCodec.encode(value=draft)).value == version:
                return
        else:
            intent = StoredRecords.decode(content=row.intent, expected=ExtractionIntent)
            run = await self._session.get(
                _DiscoveryRow, (row.project_id, row.model_id, intent.run_id.value)
            )
            if run is not None:
                return
            if draft is None:
                draft = await self._restore(saved=row, content=row.result)
            if await self._original_capture(intent=intent, draft=draft):
                return
        raise StoredRecords.mismatch(
            expected=DiscoveryDraft, identifier=row.identity, content=row.result
        )

    async def _original_capture(self, *, intent: ExtractionIntent, draft: DiscoveryDraft) -> bool:
        """Recover the provable inputs of a standalone extraction predating result digests.

        Every source selection is made in its own transaction. Require all citations
        of a given revision to coexist in a single retained processing of that revision.
        """
        selected = intent.source_revisions
        required: dict[SourceRevision, set[Evidence]] = {item: set() for item in selected}
        for proposal in draft.proposals:
            for citation in proposal.evidence:
                required[citation.source].add(citation)
        for coverage in draft.coverage:
            if coverage.source not in required:
                return False
            required[coverage.source].update(window.evidence for window in coverage.windows)

        captures: dict[SourceRevision, list[tuple[Evidence, ...]]] = {
            revision: [] for revision in selected
        }
        rows = await self._session.stream_scalars(
            select(_IngestionRow.data)
            .where(
                _IngestionRow.project_id == intent.context.scope.project_id.value,
                _IngestionRow.revision_id.in_(tuple(item.revision_id.value for item in selected)),
            )
            .order_by(_IngestionRow.recorded_at.desc(), _IngestionRow.identity)
        )
        async for raw in rows.yield_per(8):
            source = StoredRecords.decode(content=raw, expected=IngestedSource)
            if source.revision not in required or not source.evidence:
                continue
            history = captures[source.revision]
            choice = tuple(source.evidence)
            if required[source.revision].issubset(choice) and choice not in history:
                history.append(choice)
        return LegacyExtraction.matches_capture(intent=intent, captures=captures)

    async def _restore(self, *, saved: _ExtractionRow, content: bytes) -> DiscoveryDraft:
        """Assemble only checked proposals from the original ordered batches."""
        key = RecordKey(
            project_id=saved.project_id,
            model_id=saved.model_id,
            identifier=saved.identity,
            peer=saved.intent,
        )
        try:
            return StoredRecords.decode(content=content, expected=DiscoveryDraft, key=key)
        except DatabaseCompatibilityError:
            header = StoredRecords.decode(content=content, expected=_BatchedDraft, key=key)
        identifier, scope = header.draft.id, header.draft.scope

        proposals: list[Proposal] = []
        for ordinal in range(header.batch_count):
            batch = await self._row(
                identifier=ExtractionDraftMapper.batch_id(draft_id=identifier, ordinal=ordinal),
                scope=scope,
            )
            if batch is None or batch.result is None or batch.intent != saved.intent:
                raise StoredRecords.mismatch(
                    expected=_BatchedDraft, identifier=saved.identity, content=content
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
                    expected=_BatchedDraft, identifier=saved.identity, content=content
                )

            proposals.extend(record.proposals)

        if len(proposals) != header.count:
            raise StoredRecords.mismatch(
                expected=_BatchedDraft, identifier=saved.identity, content=content
            )

        try:
            return replace(header.draft, proposals=tuple(proposals))
        except (TypeError, ValueError):
            raise StoredRecords.mismatch(
                expected=_BatchedDraft, identifier=saved.identity, content=content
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
