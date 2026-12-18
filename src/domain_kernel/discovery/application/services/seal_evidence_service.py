"""Bind verified citations to one captured response or strategy result."""

from __future__ import annotations

from datetime import datetime
from functools import partial
from itertools import batched
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.errors.invalid_witness_error import InvalidWitnessError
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
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.application.file_parsing import run_parser
from domain_kernel.sources.domain.parsed import ParsedTable, ParsedText
from domain_kernel.sources.domain.parsed_codec import cell_value

if TYPE_CHECKING:
    from domain_kernel.discovery.application.state.evidence_cache import EvidenceCache
    from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry
    from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
    from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
    from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
    from domain_kernel.discovery.domain.value_objects.offered_evidence import OfferedEvidence
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.models import Evidence
from domain_kernel.discovery.domain.value_objects.cell_claim import CellClaim
from domain_kernel.discovery.domain.value_objects.text_claim import TextClaim

MAX_CLOSURE_BYTES = 4 * 1024 * 1024
MAX_REFERENCES = 4096
_CLOSURE_VERSION = 2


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
        value = selector.value
        canonical = cell_value(value=expected)
        if (
            type(expected) is not type(value)
            or (isinstance(value, datetime) and value.utcoffset() is None)
            or canonical != cell_value(value=value)
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.INVALID_RANGE)
        wire = CanonicalJson.encode(value=canonical)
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
    def _text_spans(
        *, text: str, evidence: Evidence, selectors: list[tuple[int, TextClaim]]
    ) -> dict[int, Span]:
        """Join verified ranges to structural lines in one forward scan."""
        pending = sorted(selectors, key=lambda pair: pair[1].start, reverse=True)
        spans: dict[int, Span] = {}
        for start, end, scope, heading in SchemaSpansPolicy.prose_lines(text=text):
            while pending and pending[-1][1].start < end:
                index, selector = pending.pop()
                if selector.start < start or selector.end > end:
                    raise InvalidWitnessError(index=index)
                spans[index] = Span(
                    id=f"{selector.start}.{selector.end}",
                    passage=1,
                    start=selector.start,
                    end=selector.end,
                    evidence=evidence,
                    quote=selector.quote,
                    scope=scope,
                    heading=heading and selector.start == start,
                )
            if not pending:
                return spans
        raise InvalidWitnessError(index=pending[-1][0])

    @staticmethod
    def _cell_span(*, selector: CellClaim, evidence: Evidence) -> Span:
        """Project a verified cell into the structural binding policy."""
        return Span(
            id=f"{selector.row}.{selector.column}",
            passage=1,
            start=0,
            end=1,
            evidence=evidence,
            quote=CanonicalJson.encode(value=cell_value(value=selector.value)).decode(),
            row=selector.row,
            column=selector.column,
        )

    @staticmethod
    def _validate_roles(*, claims: tuple[WitnessClaim, ...], spans: dict[int, Span]) -> None:
        """Check contiguous triples in claim order, independent of passage order."""
        for indices in batched(sorted(spans), 3, strict=False):
            if [claims[i].role for i in indices] != ["anchor", "source", "target"]:
                raise InvalidWitnessError(index=indices[0])
            anchor, source, target = indices
            if (
                source != anchor + 1
                or target != source + 1
                or SchemaSpansPolicy.bind_record(
                    anchor=spans[anchor], source=spans[source], target=spans[target]
                )
                is None
            ):
                raise InvalidWitnessError(index=indices[0])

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
        citations: list[Evidence] | None,
    ) -> tuple[VerifiedReference, ...]:
        """Resolve only previously issued witnesses and preserve claim order."""
        groups: dict[EvidenceCaptureId, list[IssuedEvidence]] = {}
        for witness in issued:
            groups.setdefault(witness.capture_id, []).append(witness)
        positions: dict[IssuedWitnessId, list[int]] = {}
        for index, claim in enumerate(claims):
            positions.setdefault(claim.witness_id, []).append(index)
        if len(positions) != len(issued):
            known = {w.witness_id for w in issued}
            index = next(i for i, claim in enumerate(claims) if claim.witness_id not in known)
            raise InvalidWitnessError(index=index, reason=EvidenceReadReason.UNKNOWN_WITNESS)
        references: dict[int, VerifiedReference] = {}
        for capture_id, group in groups.items():
            items = await cache.by_citation(capture_id=capture_id)
            references.update(
                await run_parser(
                    parse=partial(
                        SealEvidenceService._verify_group,
                        items=items,
                        group=group,
                        positions=positions,
                        claims=claims,
                    )
                )
            )
            if citations is not None:
                citations.extend(items[w.evidence_id].excerpt.evidence for w in group)
            del items
        return tuple(references[i] for i in range(len(claims)))

    @staticmethod
    def _verify_group(
        *,
        items: dict[EvidenceId, MeasuredEntry],
        group: list[IssuedEvidence],
        positions: dict[IssuedWitnessId, list[int]],
        claims: tuple[WitnessClaim, ...],
    ) -> dict[int, VerifiedReference]:
        """Process a detached capture in one worker without holding a read transaction."""
        references: dict[int, VerifiedReference] = {}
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
        return references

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
        text_roles: list[tuple[int, TextClaim]] = []
        cells: dict[tuple[int, int], Span] = {}
        spans: dict[int, Span] = {}
        excerpt = item.excerpt
        for i in indices:
            claim = claims[i]
            try:
                references[i] = SealEvidenceService._reference(claim=claim, item=item)
            except EvidenceReadError as error:
                raise InvalidWitnessError(index=i, reason=error.reason) from None
            if claim.role is None:
                continue
            if isinstance(claim.selector, TextClaim):
                text_roles.append((i, claim.selector))
            elif isinstance(claim.selector, CellClaim):
                # Verify every claim above, but keep only one quoted copy per cell.
                coordinate = (claim.selector.row, claim.selector.column)
                if coordinate not in cells:
                    cells[coordinate] = SealEvidenceService._cell_span(
                        selector=claim.selector, evidence=excerpt.evidence
                    )
                spans[i] = cells[coordinate]
        if text_roles and isinstance(excerpt.part, ParsedText):
            spans = SealEvidenceService._text_spans(
                text=excerpt.part.text, evidence=excerpt.evidence, selectors=text_roles
            )
        SealEvidenceService._validate_roles(claims=claims, spans=spans)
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
        citations: list[Evidence] | None = None,
    ) -> SealedEvidence:
        """Bind the minimum referenced subset to the exact result observed by its owner."""
        if len(claims) > MAX_REFERENCES:
            raise EvidenceReadError(reason=EvidenceReadReason.MATERIALIZATION_LIMIT)
        relevant = {claim.witness_id for claim in claims}
        issued = tuple(item for item in offered.issued if item.witness_id in relevant)
        references = await SealEvidenceService._references(
            cache=cache, claims=claims, issued=issued, citations=citations
        )
        return await run_parser(
            parse=lambda: SealEvidenceService._encode(
                offered=offered, issued=issued, references=references, result=result
            )
        )

    @staticmethod
    def _encode(
        *,
        offered: OfferedEvidence,
        issued: tuple[IssuedEvidence, ...],
        references: tuple[VerifiedReference, ...],
        result: bytes,
    ) -> SealedEvidence:
        """Hash and serialize the verified result outside the invocation event loop."""
        closure = EvidenceClosure(
            version=_CLOSURE_VERSION,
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
            closure.version != _CLOSURE_VERSION
            or SealEvidenceService._receipt(closure=closure, payload=payload) != receipt
            or len(closure.references) > MAX_REFERENCES
            or len(ids) != len(closure.issued)
            or ids != {ref.witness_id for ref in closure.references}
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        return closure
