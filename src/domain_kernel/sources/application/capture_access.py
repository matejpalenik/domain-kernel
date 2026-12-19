"""Pin individual acquisition outcomes and verify their detached normalized contents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.application.evidence_integrity import evidence_digest
from domain_kernel.sources.application.file_parsing import check_retained_expansion
from domain_kernel.sources.application.parsed_sources import capture_excerpts
from domain_kernel.sources.application.statements import resolve_statement
from domain_kernel.sources.domain.errors.evidence_unavailable_error import EvidenceUnavailableError
from domain_kernel.sources.domain.errors.source_revision_mismatch_error import (
    SourceRevisionMismatchError,
)
from domain_kernel.sources.domain.models import RetainedDocument, RetainedExcerpt
from domain_kernel.sources.domain.parsed import (
    CellRange,
    ParsedPayload,
    ParsedSourceOrigin,
    ParsedTable,
)
from domain_kernel.sources.domain.parsed_codec import canonical_capture
from domain_kernel.sources.domain.statements import StatementPayload

if TYPE_CHECKING:
    from domain_kernel.shared.identifiers.content_hash import ContentHash
    from domain_kernel.sources.domain.coverage import CoverageUnit
    from domain_kernel.sources.domain.models import (
        IngestedSource,
        ProcessingLimits,
        SourceProfile,
        SourceRevision,
    )
    from domain_kernel.sources.domain.parsed import ParsedPart

MAX_RECEIPT_BYTES = 16 * 1024 * 1024
MAX_RETAINED_BYTES = 256 * 1024 * 1024
MAX_CITATIONS = 32_768


@dataclass(frozen=True, slots=True, kw_only=True)
class CapturePin:
    """Private storage coordinates and commitments, without the full citation inventory."""

    key: str
    revision: SourceRevision
    fingerprint: str
    count: int
    coverage: tuple[CoverageUnit, ...] | None
    receipt: ContentHash
    identity: ContentHash


def matches_profile(*, result: IngestedSource, profile: SourceProfile | None) -> bool:
    """Require the processing that issued the citations, even on a replay."""
    if profile is None:
        return result.normalized_evidence_digest is None
    return (
        result.normalized_evidence_digest is not None
        and profile.source == result.revision
        and profile.processing.fingerprint == result.processing_fingerprint
        and all(item.processing == profile.processing for item in result.evidence)
    )


def capture_pin(*, key: str, result: IngestedSource, profile: SourceProfile | None) -> CapturePin:
    """Separate semantic capture identity from its exact storage receipt."""
    revision = result.revision
    if not matches_profile(result=result, profile=profile):
        raise SourceRevisionMismatchError
    # An empty file's coverage is visible in the manifest before any page is loaded.
    if (
        profile is not None
        and not result.evidence
        and evidence_digest(profile=profile, excerpts=()) != result.normalized_evidence_digest
    ):
        raise SourceRevisionMismatchError
    if len(result.evidence) > MAX_CITATIONS:
        raise ResourceLimitError(message="Select a smaller citation inventory.")
    if len({item.locator for item in result.evidence}) != len(result.evidence) or len(
        {item.id for item in result.evidence}
    ) != len(result.evidence):
        raise EvidenceUnavailableError
    coverage = tuple(profile.coverage) if profile is not None else None
    identity = (
        "exact-capture-v1",
        revision.project_id,
        revision.source_id,
        revision.revision_id,
        result.processing_fingerprint,
        result.normalized_evidence_digest,
        coverage,
        tuple((item.id, item.locator) for item in result.evidence),
    )
    return CapturePin(
        key=key,
        revision=revision,
        fingerprint=result.processing_fingerprint,
        count=len(result.evidence),
        coverage=coverage,
        receipt=Hashing.hash_bytes(content=RecordCodec.encode(value=(result, profile))),
        identity=Hashing.hash_bytes(content=RecordCodec.encode(value=identity)),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureRecords:
    """Only one bounded, detached processing outcome crosses a read transaction."""

    result: IngestedSource
    profile: SourceProfile | None
    cached: tuple[RetainedExcerpt, ...] | RetainedDocument | ParsedPayload | StatementPayload | None


@runtime_checkable
class CaptureRepository(Protocol):
    """Select and recheck the same stored processing outcome on each load."""

    async def pin_capture(self, *, inspected: IngestedSource) -> CapturePin:
        """Check exact recorded selection, including its associated profile."""
        ...

    async def capture_records(self, *, pin: CapturePin, limit: int) -> CaptureRecords:
        """Bound serialized storage bytes before detaching any retained content."""
        ...


def verify_file(
    *, records: CaptureRecords, excerpts: tuple[RetainedExcerpt, ...]
) -> tuple[RetainedExcerpt, ...]:
    """Reject changed parser output even at identical recorded locators."""
    profile = records.profile
    if profile is None or tuple(item.evidence for item in excerpts) != records.result.evidence:
        raise EvidenceUnavailableError
    expected = records.result.normalized_evidence_digest
    if evidence_digest(profile=profile, excerpts=excerpts) == expected:
        return excerpts
    # Earlier receipts included the full header on every spreadsheet row.
    # Never allow that representation to exceed the retained capture budget.
    if not any(isinstance(item.part.locator, CellRange) for item in excerpts) or (
        evidence_digest(profile=profile, excerpts=excerpts, legacy_limit=MAX_RETAINED_BYTES)
        != expected
    ):
        raise SourceRevisionMismatchError
    return excerpts


def host_excerpts(
    *, result: IngestedSource, payload: ParsedPayload, limits: ProcessingLimits
) -> tuple[RetainedExcerpt, ...]:
    """Verify a complete host payload once, then bind its table rows in one scan."""
    wire = canonical_capture(payload=payload, limits=limits)
    if (
        len(wire) != result.revision.byte_length
        or Hashing.hash_bytes(content=wire).value != result.revision_id.value
    ):
        raise SourceRevisionMismatchError
    return capture_excerpts(evidence=result.evidence, parts=payload.parts)


def retained_excerpts(
    *, records: CaptureRecords, limits: ProcessingLimits
) -> tuple[RetainedExcerpt, ...]:
    """Use each retained representation only under its own exact capture contract."""
    result = records.result
    origin = result.revision.origin
    cached = records.cached
    if isinstance(cached, StatementPayload):
        (citation,) = result.evidence
        part = resolve_statement(evidence=citation, payload=cached, limits=limits).part
        check_retained_expansion(parts=(part,), limits=limits)
        return (RetainedExcerpt(evidence=citation, part=part),)
    if isinstance(cached, ParsedPayload):
        return host_excerpts(result=result, payload=cached, limits=limits)
    if isinstance(cached, RetainedDocument):
        if cached.source != result.revision or cached.fingerprint != result.processing_fingerprint:
            raise SourceRevisionMismatchError
        check_retained_expansion(parts=cached.parts, limits=limits)
        return verify_file(
            records=records, excerpts=capture_excerpts(evidence=result.evidence, parts=cached.parts)
        )
    if cached is None:
        raise EvidenceUnavailableError
    if isinstance(origin, ParsedSourceOrigin):
        # Rows supplied alongside their parent table are citations, not additional input parts.
        parts: list[ParsedPart] = []
        position = 0
        while position < len(cached):
            item = cached[position].part
            parts.append(item)
            position += 1 + (len(item.row_locators) if isinstance(item, ParsedTable) else 0)
        restored = host_excerpts(
            result=result, payload=ParsedPayload(origin=origin, parts=parts), limits=limits
        )
        if restored != cached:
            raise SourceRevisionMismatchError
        return restored
    check_retained_expansion(parts=(item.part for item in cached), limits=limits)
    return verify_file(records=records, excerpts=cached)
