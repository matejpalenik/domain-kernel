"""Bounded SQLAlchemy reads shared by the SQLite and PostgreSQL source adapters."""

from __future__ import annotations

from dataclasses import replace
from itertools import batched
from typing import TYPE_CHECKING

from sqlalchemy import Integer, LargeBinary, case, func, or_, select, type_coerce

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords
from domain_kernel.sources.application.capture_access import (
    MAX_CITATIONS,
    MAX_RECEIPT_BYTES,
    CaptureRecords,
    capture_pin,
)
from domain_kernel.sources.domain.errors.evidence_unavailable_error import EvidenceUnavailableError
from domain_kernel.sources.domain.models import (
    Evidence,
    FileOrigin,
    IngestedSource,
    RetainedDocument,
    RetainedExcerpt,
    SourceProfile,
)
from domain_kernel.sources.domain.parsed import ParsedPayload
from domain_kernel.sources.domain.statements import StatementOrigin, StatementPayload
from domain_kernel.sources.infrastructure.rows.evidence_row import _EvidenceRow
from domain_kernel.sources.infrastructure.rows.excerpt_row import _ExcerptRow
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow
from domain_kernel.sources.infrastructure.rows.parsed_payload_row import _ParsedPayloadRow
from domain_kernel.sources.infrastructure.rows.retained_document_row import _RetainedDocumentRow

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.sources.application.capture_access import CapturePin


def restore_capture(
    *, receipt: bytes, metadata: bytes | None, key: RecordKey
) -> tuple[IngestedSource, SourceProfile | None]:
    """Check a receipt and its optional profile together in every selection path."""
    result = StoredRecords.decode(
        content=receipt,
        expected=IngestedSource,
        key=replace(key, peer=metadata),
    )
    profile = (
        None
        if metadata is None
        else StoredRecords.decode(
            content=metadata,
            expected=SourceProfile,
            key=RecordKey.source(revision=result.revision, peer=receipt),
        )
    )
    return result, profile


async def select_capture(*, session: AsyncSession, inspected: IngestedSource) -> CapturePin:
    """Match the inspected receipt, independent of recording time and later processings."""
    if len(inspected.evidence) > MAX_CITATIONS:
        raise ResourceLimitError(message="Select fewer citations per capture.")
    encoded = RecordCodec.encode(value=inspected)
    if len(encoded) > MAX_RECEIPT_BYTES:
        raise ResourceLimitError(message="Select a smaller source receipt.")
    row = _IngestionRow
    match = (
        row.project_id == inspected.revision.project_id.value,
        row.source_id == inspected.source_id.value,
        row.revision_id == inspected.revision_id.value,
        row.data == encoded,
        row.registered_revision() == RecordCodec.encode(value=inspected.revision),
    )
    found = (
        await session.execute(
            select(row.identity, row.profile_data)
            .where(
                *match,
                or_(row.profile_data.is_(None), func.length(row.profile_data) <= MAX_RECEIPT_BYTES),
            )
            .order_by(row.identity)
            .limit(1)
        )
    ).first()
    if found is None:
        raise EvidenceUnavailableError
    key, data = found
    if (
        await session.scalar(
            select(row.identity).where(*match, row.profile_data.is_distinct_from(data)).limit(1)
        )
        is not None
    ):
        raise EvidenceUnavailableError
    profile = (
        None
        if data is None
        else StoredRecords.decode(
            content=data,
            expected=SourceProfile,
            key=RecordKey.source(revision=inspected.revision, peer=encoded),
        )
    )
    return capture_pin(key=key, result=inspected, profile=profile)


async def _check_citations(
    *, session: AsyncSession, project: str, batch: tuple[Evidence, ...]
) -> None:
    expected = {item.id.value: item for item in batch}
    row = _EvidenceRow
    rows = await session.execute(
        select(row.identity, row.data).where(
            row.project_id == project,
            row.identity.in_(expected.keys()),
            func.length(row.data) <= max(len(RecordCodec.encode(value=item)) for item in batch),
        )
    )
    for key, data in rows:
        if StoredRecords.decode(
            content=data, expected=Evidence, key=RecordKey(project_id=project, identifier=key)
        ) != expected.pop(key):
            raise EvidenceUnavailableError
    if expected:
        raise EvidenceUnavailableError


async def _citations(
    *, session: AsyncSession, result: IngestedSource, limit: int
) -> tuple[RetainedExcerpt, ...]:
    """Check all coordinates in batches and bound retained excerpts before transfer."""
    project = result.revision.project_id.value
    excerpts: dict[str, RetainedExcerpt] = {}
    for batch in batched(result.evidence, 128, strict=False):
        await _check_citations(session=session, project=project, batch=batch)
        excerpt = _ExcerptRow
        selected = {item.id.value: item for item in batch}
        query = select(excerpt.identity, excerpt.data).where(
            excerpt.project_id == project,
            excerpt.identity.in_(selected.keys()),
        )
        size = await session.scalar(
            query.with_only_columns(type_coerce(func.sum(func.length(excerpt.data)), Integer))
        )
        if size is None:
            continue
        limit -= size
        if limit < 0:
            raise ResourceLimitError(message="Select a smaller retained capture.")
        for key, data in await session.execute(query):
            value = StoredRecords.decode(
                content=data,
                expected=RetainedExcerpt,
                key=RecordKey(project_id=project, identifier=key),
            )
            if value.evidence != selected[key]:
                raise EvidenceUnavailableError
            excerpts[key] = value
    if not excerpts:
        return ()
    if len(excerpts) != len(result.evidence):
        raise EvidenceUnavailableError
    return tuple(excerpts[item.id.value] for item in result.evidence)


async def _retained_payload(*, session: AsyncSession, pin: CapturePin, limit: int) -> bytes | None:
    """Distinguish absent storage from a record too large to transfer."""
    revision = pin.revision
    row = _RetainedDocumentRow if isinstance(revision.origin, FileOrigin) else _ParsedPayloadRow
    size = type_coerce(func.length(row.data), Integer)
    bounded = type_coerce(case((size <= limit, row.data)), LargeBinary)
    query = select(size, bounded).where(
        row.project_id == revision.project_id.value,
        row.source_id == revision.source_id.value,
        row.revision_id == revision.revision_id.value,
    )
    if row is _RetainedDocumentRow:
        query = query.where(_RetainedDocumentRow.fingerprint == pin.fingerprint)
    stored = (await session.execute(query)).one_or_none()
    if stored is None:
        return None
    if stored[0] > limit:
        raise ResourceLimitError(message="Select a smaller retained capture.")
    return stored[1]


async def read_capture(*, session: AsyncSession, pin: CapturePin, limit: int) -> CaptureRecords:
    """Check a pinned receipt before detaching one retained representation."""
    row = _IngestionRow
    revision = pin.revision
    project, source, version = (
        revision.project_id.value,
        revision.source_id.value,
        revision.revision_id.value,
    )
    found = (
        await session.execute(
            select(row.data, row.profile_data).where(
                row.project_id == project,
                row.identity == pin.key,
                row.registered_revision() == RecordCodec.encode(value=revision),
                row.source_id == source,
                row.revision_id == version,
                func.length(row.data) <= MAX_RECEIPT_BYTES,
                or_(row.profile_data.is_(None), func.length(row.profile_data) <= MAX_RECEIPT_BYTES),
            )
        )
    ).first()
    if found is None:
        raise EvidenceUnavailableError
    receipt, metadata = found
    key = RecordKey.source(revision=revision)
    result, profile = restore_capture(receipt=receipt, metadata=metadata, key=key)
    if capture_pin(key=pin.key, result=result, profile=profile) != pin:
        raise EvidenceUnavailableError
    excerpts = await _citations(session=session, result=result, limit=limit)
    cached: (
        tuple[RetainedExcerpt, ...] | RetainedDocument | ParsedPayload | StatementPayload | None
    ) = None
    if excerpts:
        cached = excerpts
    elif (data := await _retained_payload(session=session, pin=pin, limit=limit)) is not None:
        if isinstance(revision.origin, FileOrigin):
            cached = StoredRecords.decode(
                content=data,
                expected=RetainedDocument,
                key=RecordKey.source(revision=revision, fingerprint=pin.fingerprint),
            )
        elif isinstance(revision.origin, StatementOrigin):
            cached = StoredRecords.decode(content=data, expected=StatementPayload, key=key)
        else:
            cached = StoredRecords.decode(content=data, expected=ParsedPayload, key=key)
    return CaptureRecords(result=result, profile=profile, cached=cached)
