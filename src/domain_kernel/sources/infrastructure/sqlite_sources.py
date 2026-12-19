"""Project-scoped source metadata, immutable revisions and completed outcomes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, final, override

from sqlalchemy import (
    select,
    update,
)

from domain_kernel.shared.application.idempotency.idempotency_conflict_error import (
    IdempotencyConflictError,
)
from domain_kernel.shared.application.results.page import Page
from domain_kernel.shared.application.results.page_cursor import PageCursor
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.sql_insert import SqlInsert
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords
from domain_kernel.sources.application.capture_access import (
    CapturePin,
    CaptureRecords,
    CaptureRepository,
)
from domain_kernel.sources.application.capture_identity import copy_event, copy_subject
from domain_kernel.sources.application.ports import (
    CorpusRepository,
    DocumentRepository,
    ExcerptRepository,
    ParsedSourceRepository,
    SourceRepository,
    StatementRepository,
)
from domain_kernel.sources.domain.errors.source_already_exists_error import SourceAlreadyExistsError
from domain_kernel.sources.domain.errors.source_not_found_error import SourceNotFoundError
from domain_kernel.sources.domain.models import (
    Evidence,
    IngestedSource,
    OriginalWriteIntent,
    ProcessingRecord,
    RetainedDocument,
    RetainedExcerpt,
    Source,
    SourceProfile,
    SourceRevision,
)
from domain_kernel.sources.domain.statements import StatementPayload
from domain_kernel.sources.infrastructure.capture_queries import (
    read_capture,
    restore_capture,
    select_capture,
)
from domain_kernel.sources.infrastructure.mappers.ingestion_result_mapper import (
    IngestionResultMapper,
)
from domain_kernel.sources.infrastructure.mappers.source_copy_intent_mapper import (
    SourceCopyIntentMapper,
)
from domain_kernel.sources.infrastructure.mappers.source_evidence_mapper import SourceEvidenceMapper
from domain_kernel.sources.infrastructure.mappers.source_manifest_mapper import SourceManifestMapper
from domain_kernel.sources.infrastructure.mappers.source_mapper import SourceMapper
from domain_kernel.sources.infrastructure.mappers.source_payload_mapper import SourcePayloadMapper
from domain_kernel.sources.infrastructure.rows.copy_intent_row import _CopyIntentRow
from domain_kernel.sources.infrastructure.rows.evidence_row import _EvidenceRow
from domain_kernel.sources.infrastructure.rows.excerpt_row import _ExcerptRow
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow
from domain_kernel.sources.infrastructure.rows.manifest_entry_row import _ManifestEntryRow
from domain_kernel.sources.infrastructure.rows.manifest_row import _ManifestRow
from domain_kernel.sources.infrastructure.rows.parsed_payload_row import _ParsedPayloadRow
from domain_kernel.sources.infrastructure.rows.retained_document_row import _RetainedDocumentRow
from domain_kernel.sources.infrastructure.rows.revision_row import _RevisionRow
from domain_kernel.sources.infrastructure.rows.source_row import _SourceRow

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.projects.domain.identifiers.project_id import ProjectId
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.identifiers.source_id import SourceId
    from domain_kernel.sources.domain.identifiers.source_manifest_id import SourceManifestId
    from domain_kernel.sources.domain.identifiers.source_revision_id import SourceRevisionId
    from domain_kernel.sources.infrastructure.rows.owned_payload import _OwnedPayload

from domain_kernel.sources.domain.parsed import ParsedPayload


def _offset(*, cursor: PageCursor | None, binding: str, limit: int) -> str:
    if type(limit) is not int or limit < 1:
        raise ValueError("Use a positive page limit")
    if cursor is None:
        return ""
    key, delimiter, offset = cursor.value.rpartition(":")
    if not delimiter or key != binding or not offset:
        raise ValueError("Use a continuation from this source query")
    return offset


def _source(row: _SourceRow, /) -> Source:
    return StoredRecords.decode(
        content=row.data,
        expected=Source,
        key=RecordKey(
            project_id=row.project_id,
            identifier=row.identity,
            related_id=row.name,
            version=row.version,
        ),
    )


def _revision(row: _RevisionRow, /) -> SourceRevision:
    return StoredRecords.decode(
        content=row.data,
        expected=SourceRevision,
        key=RecordKey(
            project_id=row.project_id, identifier=row.revision_id, related_id=row.source_id
        ),
    )


def _page[T, R](
    *,
    rows: Sequence[tuple[str | int, R]],
    binding: str,
    limit: int,
    restore: Callable[[R], T],
) -> Page[T]:
    selected = rows[:limit]
    continuation = PageCursor(value=f"{binding}:{selected[-1][0]}") if len(rows) > limit else None
    return Page(
        items=tuple(restore(row) for _, row in selected),
        next_cursor=continuation,
    )


@final
class SQLiteSources(
    SourceRepository,
    ParsedSourceRepository,
    DocumentRepository,
    StatementRepository,
    ExcerptRepository,
    CorpusRepository,
    CaptureRepository,
):
    """Store scoped immutable acquisition state in the caller's transaction."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the existing operation session."""
        self._session = session

    @override
    async def get(self, *, project_id: ProjectId, source_id: SourceId) -> Source:
        row = await self._session.scalar(
            select(_SourceRow).where(_SourceRow.identity == source_id.value)
        )
        if row is None:
            raise SourceNotFoundError
        if row.project_id != project_id.value:
            raise ScopeMismatchError
        return _source(row)

    @override
    async def find_by_name(self, *, project_id: ProjectId, name: str) -> Source | None:
        data = await self._session.scalar(
            select(_SourceRow).where(
                _SourceRow.project_id == project_id.value, _SourceRow.name == name
            ),
        )
        return _source(data) if data is not None else None

    @override
    async def save(self, *, source: Source, expected_version: int | None) -> None:
        data = RecordCodec.encode(value=source)
        if expected_version is None:
            created = await self._session.scalar(
                SqlInsert.for_session(session=self._session, row=_SourceRow)
                .values(**SourceMapper.to_values(source=source, data=data))
                .on_conflict_do_nothing(index_elements=(_SourceRow.project_id, _SourceRow.name))
                .returning(_SourceRow.identity),
            )
            if created is None:
                raise SourceAlreadyExistsError
        else:
            updated = await self._session.scalar(
                update(_SourceRow)
                .where(
                    _SourceRow.project_id == source.project_id.value,
                    _SourceRow.identity == source.id.value,
                    _SourceRow.version == expected_version,
                )
                .values(version=source.version, data=data)
                .returning(_SourceRow.identity),
            )
            if updated is None:
                raise StaleStateError(message="Reload and inspect the current source revision")

    @override
    async def list(
        self,
        *,
        project_id: ProjectId,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[Source]:
        binding = Hashing.hash_json(value=("sources", project_id.value)).value
        offset = _offset(cursor=cursor, binding=binding, limit=limit)
        result = await self._session.execute(
            select(_SourceRow.name, _SourceRow)
            .where(_SourceRow.project_id == project_id.value, _SourceRow.name > offset)
            .order_by(_SourceRow.name)
            .limit(limit + 1),
        )
        return _page(
            rows=tuple((offset, data) for offset, data in result),
            binding=binding,
            limit=limit,
            restore=_source,
        )

    @override
    async def revision(
        self,
        *,
        project_id: ProjectId,
        source_id: SourceId,
        revision_id: SourceRevisionId,
    ) -> SourceRevision | None:
        data = await self._session.scalar(
            select(_RevisionRow).where(
                _RevisionRow.project_id == project_id.value,
                _RevisionRow.source_id == source_id.value,
                _RevisionRow.revision_id == revision_id.value,
            ),
        )
        return _revision(data) if data is not None else None

    @override
    async def add_revision(self, *, revision: SourceRevision) -> None:
        self._session.add(
            SourceMapper.revision_row(revision=revision),
        )
        await self._session.flush()

    @override
    async def list_revisions(
        self,
        *,
        project_id: ProjectId,
        source_id: SourceId,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[SourceRevision]:
        binding = Hashing.hash_json(
            value=("source-revisions", project_id.value, source_id.value)
        ).value
        offset = int(_offset(cursor=cursor, binding=binding, limit=limit) or "0")
        result = await self._session.execute(
            select(_RevisionRow.position, _RevisionRow)
            .where(
                _RevisionRow.project_id == project_id.value,
                _RevisionRow.source_id == source_id.value,
                _RevisionRow.position > offset,
            )
            .order_by(_RevisionRow.position)
            .limit(limit + 1),
        )
        return _page(
            rows=tuple((offset, data) for offset, data in result),
            binding=binding,
            limit=limit,
            restore=_revision,
        )

    @override
    async def add_result(
        self,
        *,
        project_id: ProjectId,
        key: str,
        result: IngestedSource,
        profile: SourceProfile | None,
    ) -> None:
        data = RecordCodec.encode(value=result)
        self._session.add(
            IngestionResultMapper.to_row(
                project_id=project_id,
                key=key,
                result=result,
                profile=profile,
                data=data,
                recorded_at=datetime.now(tz=UTC),
            ),
        )
        await self._session.flush()

    @override
    async def profile(
        self, *, revision: SourceRevision, processing_fingerprint: str | None = None
    ) -> SourceProfile | None:
        query = (
            select(_IngestionRow.profile_data, _IngestionRow.data)
            .where(
                _IngestionRow.project_id == revision.project_id.value,
                _IngestionRow.source_id == revision.source_id.value,
                _IngestionRow.revision_id == revision.revision_id.value,
            )
            .order_by(_IngestionRow.recorded_at.desc(), _IngestionRow.identity)
        )
        profiles = await self._session.stream(query.execution_options(yield_per=1))
        try:
            async for content, receipt in profiles:
                _, profile = restore_capture(
                    receipt=receipt, metadata=content, key=RecordKey.source(revision=revision)
                )
                if profile is not None and (
                    processing_fingerprint is None
                    or profile.processing.fingerprint == processing_fingerprint
                ):
                    return profile
            return None
        finally:
            await profiles.close()

    @override
    async def result(
        self, *, project_id: ProjectId, key: str
    ) -> tuple[IngestedSource, SourceProfile | None]:
        row = (
            await self._session.execute(
                select(
                    _IngestionRow.data,
                    _IngestionRow.source_id,
                    _IngestionRow.revision_id,
                    _IngestionRow.profile_data,
                    _IngestionRow.registered_revision(),
                ).where(_IngestionRow.project_id == project_id.value, _IngestionRow.identity == key)
            )
        ).one_or_none()
        if row is None:
            raise StaleStateError(message="Reload the exact completed source operation")
        data, source_id, revision_id, metadata, registered = row
        return restore_capture(
            receipt=data,
            metadata=metadata,
            key=RecordKey(
                project_id=project_id.value,
                identifier=revision_id,
                related_id=source_id,
                revision_data=registered,
            ),
        )

    @override
    async def reserve_copy(
        self,
        *,
        project_id: ProjectId,
        key: str,
        intent: OriginalWriteIntent,
    ) -> None:
        self._session.add(
            SourceCopyIntentMapper.to_row(project_id=project_id, key=key, intent=intent),
        )
        await self._session.flush()

    @override
    async def copy_intent(
        self, *, project_id: ProjectId, key: str, actor: str
    ) -> OriginalWriteIntent | None:
        content = await self._session.scalar(
            select(_CopyIntentRow.data).where(
                _CopyIntentRow.project_id == project_id.value,
                _CopyIntentRow.identity == key,
            ),
        )
        if content is None:
            return None
        intent = StoredRecords.decode(
            content=content,
            expected=OriginalWriteIntent,
            key=RecordKey(project_id=project_id.value, identifier=key),
        )
        author = await self._session.scalar(
            select(AuditRow.actor).where(
                AuditRow.project_id == project_id.value,
                AuditRow.model_id.is_(None),
                AuditRow.id == intent.audit_id.value,
                AuditRow.action == AuditAction.COPY_SOURCE_ORIGINAL.value,
                AuditRow.outcome == AuditOutcome.STARTED.value,
            )
        )
        if author != actor:
            raise IdempotencyConflictError
        if intent.audit_id.value.startswith("copy-1-"):
            keys = await self._session.scalars(
                select(_CopyIntentRow.identity).where(
                    _CopyIntentRow.project_id == project_id.value, _CopyIntentRow.data == content
                )
            )
            subject = copy_subject(
                source=intent.source,
                result=intent.ingestion,
                profile=intent.profile,
                artifact=intent.artifact,
            )
            if intent.audit_id != copy_event(subject=subject, keys=keys):
                raise IdempotencyConflictError
        return intent

    @override
    async def add_manifest(
        self,
        *,
        project_id: ProjectId,
        identifier: SourceManifestId,
        content: bytes,
        entry_keys: Sequence[str],
    ) -> None:
        self._session.add(
            SourceManifestMapper.to_row(
                project_id=project_id, identifier=identifier, content=content
            ),
        )
        await self._session.flush()

        self._session.add_all(
            SourceManifestMapper.entry_row(project_id=project_id, key=key, identifier=identifier)
            for key in entry_keys
        )
        await self._session.flush()

    @override
    async def manifest(self, *, project_id: ProjectId, identifier: SourceManifestId) -> bytes:
        data = await self._payload(row=_ManifestRow, project_id=project_id, key=identifier.value)
        return StoredRecords.manifest(
            content=data, key=RecordKey(project_id=project_id.value, identifier=identifier.value)
        )

    @override
    async def manifest_for_item(self, *, project_id: ProjectId, key: str) -> bytes | None:
        row = (
            await self._session.execute(
                select(_ManifestRow.data, _ManifestRow.identity)
                .join(
                    _ManifestEntryRow,
                    (_ManifestEntryRow.project_id == _ManifestRow.project_id)
                    & (_ManifestEntryRow.manifest_id == _ManifestRow.identity),
                )
                .where(
                    _ManifestEntryRow.project_id == project_id.value, _ManifestEntryRow.key == key
                )
            )
        ).first()
        if row is None:
            return None
        content, identity = row
        return StoredRecords.manifest(
            content=content, key=RecordKey(project_id=project_id.value, identifier=identity)
        )

    @override
    async def pin_capture(self, *, inspected: IngestedSource) -> CapturePin:
        return await select_capture(session=self._session, inspected=inspected)

    @override
    async def capture_records(self, *, pin: CapturePin, limit: int) -> CaptureRecords:
        return await read_capture(session=self._session, pin=pin, limit=limit)

    @override
    async def citations(self, *, revision: SourceRevision) -> tuple[Evidence, ...]:
        result = await self._session.execute(
            select(_IngestionRow.data, _IngestionRow.profile_data)
            .where(
                _IngestionRow.project_id == revision.project_id.value,
                _IngestionRow.source_id == revision.source_id.value,
                _IngestionRow.revision_id == revision.revision_id.value,
            )
            .order_by(_IngestionRow.recorded_at.desc(), _IngestionRow.identity)
            .limit(1)
        )
        row = result.one_or_none()
        if row is None:
            return ()
        capture, _ = restore_capture(
            receipt=row[0], metadata=row[1], key=RecordKey.source(revision=revision)
        )
        return tuple(capture.evidence)

    @override
    async def add_evidence(self, *, evidence: Evidence) -> None:
        stored = await self.evidence(project_id=evidence.source.project_id, identity=evidence.id)
        if stored is not None:
            if stored != evidence:
                raise StaleStateError(message="Use the existing exact source citation.")
            return
        self._session.add(SourceEvidenceMapper.evidence_row(evidence=evidence))
        await self._session.flush()

    @override
    async def evidence(self, *, project_id: ProjectId, identity: EvidenceId) -> Evidence | None:
        data = await self._session.scalar(
            select(_EvidenceRow.data).where(
                _EvidenceRow.project_id == project_id.value,
                _EvidenceRow.identity == identity.value,
            )
        )
        return (
            StoredRecords.decode(
                content=data,
                expected=Evidence,
                key=RecordKey(project_id=project_id.value, identifier=identity.value),
            )
            if data is not None
            else None
        )

    @override
    async def retain_excerpt(self, *, excerpt: RetainedExcerpt) -> None:
        evidence = excerpt.evidence
        if (existing := await self.excerpt(evidence=evidence)) is not None:
            if existing != excerpt:
                raise StaleStateError(message="Use the existing exact retained excerpt")
            return
        self._session.add(
            SourceEvidenceMapper.excerpt_row(excerpt=excerpt),
        )
        await self._session.flush()

    @override
    async def excerpt(self, *, evidence: Evidence) -> RetainedExcerpt | None:
        row = await self._session.get(
            _ExcerptRow,
            (evidence.source.project_id.value, evidence.id.value),
        )
        return (
            None
            if row is None
            else StoredRecords.decode(
                content=row.data,
                expected=RetainedExcerpt,
                key=RecordKey(project_id=row.project_id, identifier=row.identity),
            )
        )

    async def _normalized_payload(self, *, revision: SourceRevision) -> bytes | None:
        return await self._session.scalar(
            select(_ParsedPayloadRow.data).where(
                _ParsedPayloadRow.project_id == revision.project_id.value,
                _ParsedPayloadRow.source_id == revision.source_id.value,
                _ParsedPayloadRow.revision_id == revision.revision_id.value,
            )
        )

    async def _retain_normalized(
        self,
        *,
        revision: SourceRevision,
        payload: ParsedPayload | StatementPayload,
    ) -> None:
        if await self._normalized_payload(revision=revision) is None:
            self._session.add(SourcePayloadMapper.payload_row(revision=revision, payload=payload))
            await self._session.flush()

    @override
    async def retain_payload(self, *, revision: SourceRevision, payload: ParsedPayload) -> None:
        await self._retain_normalized(revision=revision, payload=payload)

    @override
    async def payload(self, *, revision: SourceRevision) -> ParsedPayload | None:
        data = await self._normalized_payload(revision=revision)
        return (
            None
            if data is None
            else StoredRecords.decode(
                content=data, expected=ParsedPayload, key=RecordKey.source(revision=revision)
            )
        )

    @override
    async def retain_statement(
        self, *, revision: SourceRevision, payload: StatementPayload
    ) -> None:
        await self._retain_normalized(revision=revision, payload=payload)

    @override
    async def statement(self, *, revision: SourceRevision) -> StatementPayload | None:
        data = await self._normalized_payload(revision=revision)
        return (
            None
            if data is None
            else StoredRecords.decode(
                content=data, expected=StatementPayload, key=RecordKey.source(revision=revision)
            )
        )

    @override
    async def retain_document(self, *, document: RetainedDocument) -> None:
        source = document.source
        identity = (
            source.project_id.value,
            source.source_id.value,
            source.revision_id.value,
            document.fingerprint,
        )
        encoded = RecordCodec.encode(value=document)
        existing = await self._session.get(_RetainedDocumentRow, identity)
        if existing is None:
            self._session.add(SourcePayloadMapper.document_row(identity=identity, encoded=encoded))
            await self._session.flush()
        elif existing.data != encoded:
            raise StaleStateError(message="Use the existing exact document processing capture")

    @override
    async def document(self, *, processing: ProcessingRecord) -> RetainedDocument | None:
        source = processing.source
        row = await self._session.get(
            _RetainedDocumentRow,
            (
                source.project_id.value,
                source.source_id.value,
                source.revision_id.value,
                processing.fingerprint,
            ),
        )
        return (
            None
            if row is None
            else StoredRecords.decode(
                content=row.data,
                expected=RetainedDocument,
                key=RecordKey.source(revision=source, fingerprint=processing.fingerprint),
            )
        )

    async def _payload(
        self,
        *,
        row: type[_OwnedPayload],
        project_id: ProjectId,
        key: str,
    ) -> bytes:
        data = await self._session.scalar(
            select(row.data).where(row.project_id == project_id.value, row.identity == key),
        )
        if data is None:
            raise StaleStateError(message="Reload the exact completed source operation")
        return data
