"""Bind verified citations to one captured response or strategy result."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.evidence.schema_spans_policy import (
    SchemaSpansPolicy,
)
from domain_kernel.discovery.application.value_objects.span import Span
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.discovery.domain.value_objects.evidence_closure import EvidenceClosure
from domain_kernel.discovery.domain.value_objects.evidence_receipt import EvidenceReceipt
from domain_kernel.discovery.domain.value_objects.sealed_evidence import SealedEvidence
from domain_kernel.discovery.domain.value_objects.verified_reference import VerifiedReference
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.parsed import ParsedTable, ParsedText

if TYPE_CHECKING:
    from domain_kernel.discovery.application.state.evidence_cache import EvidenceCache
    from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry
    from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
    from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
    from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
    from domain_kernel.discovery.domain.value_objects.offered_evidence import OfferedEvidence
from domain_kernel.discovery.application.value_objects.cell_claim import CellClaim
from domain_kernel.discovery.application.value_objects.text_claim import TextClaim

MAX_CLOSURE_BYTES = 4 * 1024 * 1024
MAX_REFERENCES = 4096


class SealEvidenceService:
    """Bind verified citations to one captured response or strategy result."""

    @staticmethod
    def _text(*, claim: WitnessClaim, selector: TextClaim, part: ParsedText) -> VerifiedReference:
        """Verify half-open character offsets and the original exact quotation."""
        start, end = selector.start, selector.end
        if (
            type(start) is not int
            or type(end) is not int
            or type(selector.quote) is not str
            or not 0 <= start < end <= len(part.text)
            or part.text[start:end] != selector.quote
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
        return VerifiedReference(
            witness_id=claim.witness_id,
            role=claim.role,
            digest=Hashing.hash_bytes(content=selector.quote.encode()),
            start=start,
            end=end,
        )

    @staticmethod
    def _cell(*, claim: WitnessClaim, selector: CellClaim, part: ParsedTable) -> VerifiedReference:
        """Check typed cell equality at one-based row and column coordinates."""
        row, column = selector.row, selector.column
        if (
            type(row) is not int
            or type(column) is not int
            or not 1 <= row <= len(part.rows)
            or not 1 <= column <= len(part.columns)
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
        expected = part.rows[row - 1][column - 1]
        wire = RecordCodec.encode(value=expected)
        if type(expected) is not type(selector.value) or wire != RecordCodec.encode(
            value=selector.value
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
        return VerifiedReference(
            witness_id=claim.witness_id,
            role=claim.role,
            digest=Hashing.hash_bytes(content=wire),
            row=row,
            column=column,
        )

    @staticmethod
    def _reference(*, claim: WitnessClaim, item: MeasuredEntry) -> VerifiedReference:
        """Validate a whole entry or a narrowed reference before sealing."""
        selector = claim.selector
        part = item.excerpt.part
        if selector is None and claim.role is None:
            return VerifiedReference(witness_id=claim.witness_id, role=None, digest=item.digest)
        if isinstance(selector, TextClaim) and isinstance(part, ParsedText):
            return SealEvidenceService._text(claim=claim, selector=selector, part=part)
        if isinstance(selector, CellClaim) and isinstance(part, ParsedTable):
            return SealEvidenceService._cell(claim=claim, selector=selector, part=part)
        raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)

    @staticmethod
    def _span(*, claim: WitnessClaim, item: MeasuredEntry) -> Span:
        """Project a verified selector into the existing structural binding policy."""
        selector = claim.selector
        excerpt = item.excerpt
        if isinstance(selector, CellClaim):
            return Span(
                id=f"{selector.row}.{selector.column}",
                passage=1,
                start=0,
                end=1,
                evidence=excerpt.evidence,
                quote=RecordCodec.encode(value=selector.value).decode(),
                row=selector.row,
                column=selector.column,
            )
        if isinstance(selector, TextClaim) and isinstance(excerpt.part, ParsedText):
            for start, end, scope, heading, _, _ in SchemaSpansPolicy.prose(text=excerpt.part.text):
                if start <= selector.start < selector.end <= end:
                    return Span(
                        id=f"{selector.start}.{selector.end}",
                        passage=1,
                        start=selector.start,
                        end=selector.end,
                        evidence=excerpt.evidence,
                        quote=selector.quote,
                        scope=scope,
                        heading=heading and selector.start == start,
                    )
        raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)

    @staticmethod
    def _validate_roles(*, roles: list[tuple[str, Span]]) -> None:
        """Require an ordered record triple supported by its structural spans."""
        if [role for role, _ in roles] != ["anchor", "source", "target"]:
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
        if (
            SchemaSpansPolicy.bind_record(
                anchor=roles[0][1], source=roles[1][1], target=roles[2][1]
            )
            is None
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)

    @staticmethod
    def _verify_item(*, issued: IssuedEvidence, item: MeasuredEntry) -> None:
        """Match rehydrated content and citation commitments to original issuance."""
        if (
            item.digest != issued.content_digest
            or item.size != issued.byte_length
            or Hashing.hash_bytes(content=RecordCodec.encode(value=item.excerpt.evidence))
            != issued.citation_digest
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)

    @staticmethod
    async def _references(
        *,
        cache: EvidenceCache,
        claims: tuple[WitnessClaim, ...],
        issued: tuple[IssuedEvidence, ...],
    ) -> tuple[VerifiedReference, ...]:
        """Resolve only previously issued witnesses and preserve claim order."""
        groups: dict[EvidenceCaptureId, list[IssuedEvidence]] = {}
        for witness in issued:
            groups.setdefault(witness.capture_id, []).append(witness)
        positions: dict[IssuedWitnessId, list[int]] = {}
        for index, claim in enumerate(claims):
            positions.setdefault(claim.witness_id, []).append(index)
        if len(positions) != len(issued):
            raise EvidenceReadError(reason=EvidenceReadReason.UNKNOWN_WITNESS)
        references: dict[int, VerifiedReference] = {}
        for capture_id, group in groups.items():
            items = await cache.by_citation(capture_id=capture_id)
            for witness in group:
                if witness.evidence_id not in items:
                    raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_UNAVAILABLE)
                references.update(
                    SealEvidenceService._verify_witness(
                        witness=witness,
                        item=items[witness.evidence_id],
                        indices=positions[witness.witness_id],
                        claims=claims,
                    )
                )
            del items
        return tuple(references[i] for i in range(len(claims)))

    @staticmethod
    def _verify_witness(
        *,
        witness: IssuedEvidence,
        item: MeasuredEntry,
        indices: list[int],
        claims: tuple[WitnessClaim, ...],
    ) -> dict[int, VerifiedReference]:
        """Bind contiguous record roles to one issued witness, even for repeated citations."""
        SealEvidenceService._verify_item(issued=witness, item=item)
        references: dict[int, VerifiedReference] = {}
        roles: list[tuple[str, Span]] = []
        for i in indices:
            claim = claims[i]
            references[i] = SealEvidenceService._reference(claim=claim, item=item)
            if roles and (i - 1 not in references or claim.role is None):
                raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
            if claim.role is not None:
                roles.append((claim.role, SealEvidenceService._span(claim=claim, item=item)))
                if claim.role == "target":
                    SealEvidenceService._validate_roles(roles=roles)
                    roles.clear()
        if roles:
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
        return references

    @staticmethod
    def _receipt(*, closure: EvidenceClosure, payload: bytes) -> EvidenceReceipt:
        """Bind the sealed bytes to independent parent commitments."""
        return EvidenceReceipt(
            context=closure.context,
            invocation_id=closure.invocation_id,
            manifest=closure.manifest,
            request=closure.request,
            attempt=closure.attempt,
            result=closure.result,
            closure=Hashing.hash_bytes(content=payload),
        )

    @staticmethod
    async def seal_captured(
        *,
        cache: EvidenceCache,
        offered: OfferedEvidence,
        claims: tuple[WitnessClaim, ...],
        result: bytes,
    ) -> SealedEvidence:
        """Bind the minimum referenced subset to the exact result observed by its owner."""
        if len(claims) > MAX_REFERENCES:
            raise EvidenceReadError(reason=EvidenceReadReason.MATERIALIZATION_LIMIT)
        relevant = {claim.witness_id for claim in claims}
        issued = tuple(item for item in offered.issued if item.witness_id in relevant)
        references = await SealEvidenceService._references(
            cache=cache, claims=claims, issued=issued
        )
        closure = EvidenceClosure(
            version=1,
            context=offered.context,
            invocation_id=offered.invocation_id,
            manifest=offered.manifest,
            request=offered.request,
            attempt=offered.attempt,
            result=Hashing.hash_bytes(content=result),
            issued=issued,
            references=references,
        )
        payload = RecordCodec.encode(value=closure, root_type=EvidenceClosure)
        if len(payload) > MAX_CLOSURE_BYTES:
            raise EvidenceReadError(reason=EvidenceReadReason.MATERIALIZATION_LIMIT)
        return SealedEvidence(
            receipt=SealEvidenceService._receipt(closure=closure, payload=payload), payload=payload
        )

    @staticmethod
    def validate_captured(
        *,
        receipt: EvidenceReceipt,
        payload: bytes | None,
        result: bytes,
        current: EvidenceContext,
        authorized: bool,
    ) -> EvidenceClosure:
        """Verify an original result against its trusted parent and current recovery decision.

        The caller supplies the SDK-owned parent binding independently of the untrusted body.
        This operation neither opens a reader nor grants permission to produce new effects.
        """
        if payload is None or not payload:
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_UNAVAILABLE)
        if (
            authorized is not True
            or receipt.context != current
            or len(payload) > MAX_CLOSURE_BYTES
            or Hashing.hash_bytes(content=result) != receipt.result
            or Hashing.hash_bytes(content=payload) != receipt.closure
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        try:
            closure = RecordCodec.decode(
                content=payload, expected=EvidenceClosure, root_type=EvidenceClosure
            )
        except (ValueError, TypeError, RecursionError, LookupError, ArithmeticError):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH) from None
        ids = {item.witness_id for item in closure.issued}
        if (
            closure.version != 1
            or SealEvidenceService._receipt(closure=closure, payload=payload) != receipt
            or len(closure.references) > MAX_REFERENCES
            or len(ids) != len(closure.issued)
            or ids != {ref.witness_id for ref in closure.references}
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        return closure
