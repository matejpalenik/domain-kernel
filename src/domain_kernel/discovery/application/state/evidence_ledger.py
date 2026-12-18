"""Reserve admitted reads and atomically publish exact pages without a suspension point."""

from __future__ import annotations

from dataclasses import replace
from secrets import token_hex
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.domain.enums.evidence_page_status import EvidencePageStatus
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
from domain_kernel.discovery.domain.identifiers.evidence_cursor import EvidenceCursor
from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
from domain_kernel.discovery.domain.value_objects.evidence_entry import EvidenceEntry
from domain_kernel.discovery.domain.value_objects.evidence_page import EvidencePage
from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.parsed import ParsedText

if TYPE_CHECKING:
    from collections.abc import Callable

    from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry
    from domain_kernel.discovery.domain.value_objects.evidence_capture import EvidenceCapture
    from domain_kernel.discovery.domain.value_objects.evidence_manifest import EvidenceManifest
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
from domain_kernel.discovery.application.value_objects.evidence_position import EvidencePosition
from domain_kernel.discovery.application.value_objects.evidence_usage import EvidenceUsage


@final
class EvidenceLedger:
    """Reserve admitted reads and atomically publish exact pages without a suspension point."""

    def __init__(
        self, *, manifest: EvidenceManifest, incomplete: frozenset[EvidenceCaptureId]
    ) -> None:
        """Create fresh cursor and witness namespaces for one immutable manifest."""
        self.manifest = manifest
        self._incomplete = incomplete
        self._indices = {header.id: i for i, header in enumerate(manifest.captures)}
        self._accessed: set[int] = set()
        self._reads = 0
        self._delivered = 0
        self._positions: dict[EvidenceCursor, EvidencePosition] = {}
        self._tokens: dict[EvidencePosition, EvidenceCursor] = {}
        self._issued: dict[tuple[EvidenceCaptureId, EvidenceId], IssuedEvidence] = {}

    @property
    def usage(self) -> EvidenceUsage:
        """Return detached counters with no reference to issued content."""
        return EvidenceUsage(
            reads=self._reads,
            delivered_bytes=self._delivered,
            captures=len(self._accessed),
            witnesses=len(self._issued),
        )

    def inventory(
        self, *, selected: frozenset[IssuedWitnessId] | None = None
    ) -> tuple[IssuedEvidence, ...]:
        """Freeze only already issued correspondences in first-delivery order."""
        if selected is None:
            return tuple(self._issued.values())
        items = tuple(item for item in self._issued.values() if item.witness_id in selected)
        if len(items) != len(selected):
            raise EvidenceReadError(reason=EvidenceReadReason.UNKNOWN_WITNESS)
        return items

    def _position(
        self,
        *,
        cursor: EvidenceCursor | None,
        capture_id: EvidenceCaptureId | None,
        byte_limit: int,
    ) -> EvidencePosition:
        """Check opaque continuation ownership, filter and requested size."""
        if type(byte_limit) is not int or byte_limit <= 0:
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_BYTE_LIMIT)
        maximum = self.manifest.limits.max_page_bytes
        if byte_limit > maximum:
            raise EvidenceReadError(
                reason=EvidenceReadReason.PAGE_LIMIT_EXCEEDED, limit=maximum, required=byte_limit
            )
        if capture_id is not None and (
            type(capture_id) is not EvidenceCaptureId or capture_id not in self._indices
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED)
        if cursor is None:
            return EvidencePosition(
                capture=0 if capture_id is None else self._indices[capture_id],
                offset=0,
                filtered=capture_id,
                limit=byte_limit,
            )
        if type(cursor) is not EvidenceCursor or cursor not in self._positions:
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_CURSOR)
        position = self._positions[cursor]
        if position.filtered != capture_id or position.limit != byte_limit:
            raise EvidenceReadError(reason=EvidenceReadReason.CURSOR_SCOPE_MISMATCH)
        return position

    def admit(
        self,
        *,
        cursor: EvidenceCursor | None,
        capture_id: EvidenceCaptureId | None,
        byte_limit: int,
    ) -> EvidencePosition:
        """Charge valid admitted work once, including failed or cancelled retrievals."""
        position = self._position(cursor=cursor, capture_id=capture_id, byte_limit=byte_limit)
        limits = self.manifest.limits
        if self._reads >= limits.max_page_reads:
            raise EvidenceReadError(
                reason=EvidenceReadReason.PAGE_READ_LIMIT, limit=limits.max_page_reads
            )
        if self.manifest.captures:
            header = self.manifest.captures[position.capture]
            if header.evidence_count and self._delivered >= limits.max_total_bytes:
                raise EvidenceReadError(
                    reason=EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED, limit=limits.max_total_bytes
                )
            if (
                position.capture not in self._accessed
                and len(self._accessed) >= limits.max_distinct_captures
            ):
                raise EvidenceReadError(
                    reason=EvidenceReadReason.CAPTURE_LIMIT, limit=limits.max_distinct_captures
                )
            self._accessed.add(position.capture)
        self._reads += 1
        return position

    def _next(self, *, position: EvidencePosition, count: int) -> EvidenceCursor | None:
        """Intern a single continuation for an exact next position."""
        captures = self.manifest.captures
        if not captures:
            return None
        offset = position.offset + count
        if offset < captures[position.capture].evidence_count:
            following = replace(position, offset=offset)
        elif position.filtered is None and position.capture + 1 < len(captures):
            following = replace(position, capture=position.capture + 1, offset=0)
        else:
            return None
        if following not in self._tokens:
            token = EvidenceCursor(value=token_hex(24))
            self._tokens[following] = token
            self._positions[token] = following
        return self._tokens[following]

    def publish(
        self,
        *,
        position: EvidencePosition,
        entries: tuple[MeasuredEntry, ...],
        check: Callable[[], None] | None = None,
    ) -> EvidencePage:
        """Decide exact byte and unique-witness consumption in one serialized step."""
        if not self.manifest.captures:
            return EvidencePage(
                capture_id=None,
                entries=(),
                consumed_bytes=0,
                coverage=(),
                next_cursor=None,
                status=EvidencePageStatus.COMPLETE,
            )
        header = self.manifest.captures[position.capture]
        limits = self.manifest.limits
        size = sum(item.size for item in entries)
        remaining = limits.max_total_bytes - self._delivered
        if size > remaining:
            raise EvidenceReadError(
                reason=EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED, limit=remaining, required=size
            )
        additions: dict[tuple[EvidenceCaptureId, EvidenceId], IssuedEvidence] = {}
        delivered: list[EvidenceEntry] = []
        for item in entries:
            key = (header.id, item.excerpt.evidence.id)
            prior = self._issued.get(key)
            token = prior.witness_id if prior is not None else IssuedWitnessId(value=token_hex(24))
            mapping = EvidenceLedger._mapping(item=item, header=header, token=token)
            if prior is None:
                additions[key] = mapping
            elif prior != mapping:
                raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_MISMATCH)
            delivered.append(
                EvidenceEntry(
                    witness_id=token,
                    capture_id=header.id,
                    source_id=header.source_id,
                    revision_id=header.revision_id,
                    evidence_id=mapping.evidence_id,
                    source_role=header.source_role,
                    part=item.excerpt.part,
                )
            )
        if len(self._issued) + len(additions) > limits.max_issued_witnesses:
            raise EvidenceReadError(
                reason=EvidenceReadReason.WITNESS_LIMIT, limit=limits.max_issued_witnesses
            )
        cursor = self._next(position=position, count=len(entries))
        limited = (
            bool(self._incomplete) if position.filtered is None else header.id in self._incomplete
        )
        terminal = EvidencePageStatus.INCOMPLETE if limited else EvidencePageStatus.COMPLETE
        page = EvidencePage(
            capture_id=header.id,
            entries=tuple(delivered),
            consumed_bytes=size,
            coverage=header.coverage,
            next_cursor=cursor,
            status=terminal if cursor is None else EvidencePageStatus.MORE,
        )
        if check is not None:
            check()
        self._issued.update(additions)
        self._delivered += size
        return page

    @staticmethod
    def _mapping(
        *, item: MeasuredEntry, header: EvidenceCapture, token: IssuedWitnessId
    ) -> IssuedEvidence:
        """Bind a newly delivered token to its immutable citation and typed digest."""
        citation = item.excerpt.evidence
        part = item.excerpt.part
        return IssuedEvidence(
            witness_id=token,
            capture_id=header.id,
            source_id=header.source_id,
            revision_id=header.revision_id,
            fingerprint=header.processing_fingerprint,
            evidence_id=citation.id,
            locator=citation.locator,
            source_role=header.source_role,
            citation_digest=Hashing.hash_bytes(content=RecordCodec.encode(value=citation)),
            content_digest=item.digest,
            byte_length=item.size,
            kind=part.kind,
            characters=len(part.text) if isinstance(part, ParsedText) else None,
        )
