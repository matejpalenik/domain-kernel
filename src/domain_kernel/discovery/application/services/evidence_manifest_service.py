"""Verify and commit the exact ordered authorization scope."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import uuid4

from domain_kernel.discovery.application.policies.evidence.page_policy import MAX_LOCATOR_BYTES
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import StrategyInvocationId
from domain_kernel.discovery.domain.value_objects.evidence_capture import EvidenceCapture
from domain_kernel.discovery.domain.value_objects.evidence_manifest import EvidenceManifest
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.value_objects.evidence_read_limits import EvidenceReadLimits
    from domain_kernel.shared.identifiers.content_hash import ContentHash
    from domain_kernel.sources.application.service import Sources
from domain_kernel.discovery.application.value_objects.authorized_capture import AuthorizedCapture

MAX_CAPTURES = 1024
MAX_MANIFEST_BYTES = 4 * 1024 * 1024


class EvidenceManifestService:
    """Verify and commit the exact ordered authorization scope."""

    @staticmethod
    async def authorize_capture(
        *, selection: CaptureSelection, sources: Sources
    ) -> AuthorizedCapture:
        """Verify exact membership before projecting approved metadata."""
        inspected = selection.inspected
        pin = await sources.pin_capture(inspected=inspected)
        allowed = selection.allowed
        coverage = pin.coverage
        if allowed is not None:
            if (
                type(allowed) is not frozenset
                or not allowed
                or not allowed.issubset(item.id for item in inspected.evidence)
            ):
                raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED)
            locations = {item.locator for item in inspected.evidence if item.id in allowed}
            if coverage is not None:
                coverage = tuple(unit for unit in coverage if unit.locator in locations)
        if any(
            len(RecordCodec.encode(value=item.locator)) > MAX_LOCATOR_BYTES
            for item in inspected.evidence
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.MATERIALIZATION_LIMIT)
        return AuthorizedCapture(
            pin=pin,
            allowed=allowed,
            header=EvidenceCapture(
                id=EvidenceCaptureId(value=pin.identity.value),
                source_id=inspected.source_id,
                revision_id=inspected.revision_id,
                processing_fingerprint=pin.fingerprint,
                source_role=selection.role,
                coverage=coverage,
                evidence_count=pin.count if allowed is None else len(allowed),
            ),
        )

    @staticmethod
    def authorization_bytes(*, capture: AuthorizedCapture) -> bytes:
        """Bind hidden selections as well as exposed identities and roles."""
        return RecordCodec.encode(
            value=(
                capture.pin.identity,
                capture.pin.receipt,
                capture.pin.fingerprint,
                capture.header.source_role,
                tuple(sorted(item.value for item in capture.allowed))
                if capture.allowed is not None
                else None,
                capture.pin.coverage,
                capture.pin.revision,
            )
        )

    @staticmethod
    def manifest(
        *,
        run_id: DiscoveryRunId,
        captures: tuple[AuthorizedCapture, ...],
        context: ContentHash,
        limits: EvidenceReadLimits,
    ) -> EvidenceManifest:
        """Bind exact ordered selections, context and effective allowances to a fresh namespace."""
        invocation_id = StrategyInvocationId(value=uuid4().hex)
        digest = Hashing.hash_json(
            value=(
                "evidence-manifest-v1",
                run_id.value,
                invocation_id.value,
                context.value,
                tuple(
                    Hashing.hash_bytes(
                        content=EvidenceManifestService.authorization_bytes(capture=c)
                    ).value
                    for c in captures
                ),
                limits.max_page_bytes,
                limits.max_total_bytes,
                limits.max_page_reads,
                limits.max_distinct_captures,
                limits.max_issued_witnesses,
                limits.max_elapsed_seconds,
                limits.max_concurrent_reads,
            )
        )
        return EvidenceManifest(
            run_id=run_id,
            invocation_id=invocation_id,
            digest=digest,
            captures=tuple(c.header for c in captures),
            limits=limits,
        )
