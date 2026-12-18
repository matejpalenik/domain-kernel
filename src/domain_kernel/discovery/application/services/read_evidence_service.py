"""Publish only after a fresh lease observation with no open read transaction."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.policies.evidence.page_policy import PagePolicy
from domain_kernel.discovery.application.services.evidence_manifest_service import (
    MAX_CAPTURES,
    MAX_MANIFEST_BYTES,
    EvidenceManifestService,
)
from domain_kernel.discovery.application.services.seal_evidence_service import SealEvidenceService
from domain_kernel.discovery.application.state.evidence_cache import EvidenceCache
from domain_kernel.discovery.application.state.evidence_ledger import EvidenceLedger
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.value_objects.offered_evidence import OfferedEvidence
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.application.file_parsing import run_parser
from domain_kernel.sources.domain.errors.source_revision_mismatch_error import (
    SourceRevisionMismatchError,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from domain_kernel.discovery.application.state.evidence_lease import EvidenceLease
    from domain_kernel.discovery.application.value_objects.authorized_capture import (
        AuthorizedCapture,
    )
    from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
    from domain_kernel.discovery.application.value_objects.evidence_position import EvidencePosition
    from domain_kernel.discovery.application.value_objects.evidence_usage import EvidenceUsage
    from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry
    from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
    from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
    from domain_kernel.discovery.domain.identifiers.evidence_cursor import EvidenceCursor
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
    from domain_kernel.discovery.domain.value_objects.evidence_manifest import EvidenceManifest
    from domain_kernel.discovery.domain.value_objects.evidence_page import EvidencePage
    from domain_kernel.discovery.domain.value_objects.evidence_read_limits import EvidenceReadLimits
    from domain_kernel.discovery.domain.value_objects.sealed_evidence import SealedEvidence
    from domain_kernel.sources.application.service import Sources
    from domain_kernel.sources.domain.models import Evidence
from domain_kernel.discovery.application.state.active_evidence import ActiveEvidence

_MAX_REQUEST_LENGTH = 512


@final
class ReadEvidenceService:
    """Publish only after a fresh lease observation with no open read transaction."""

    def __init__(self, *, active: ActiveEvidence) -> None:
        """Own one non-transferable reader state."""
        self._active: ActiveEvidence | None = active
        self._usage = active.ledger.usage
        self._reason = EvidenceReadReason.INVOCATION_REVOKED

    def _live(self) -> ActiveEvidence:
        """Require an open invocation on the owning event loop."""
        state = self._active
        if state is None:
            raise EvidenceReadError(reason=self._reason)
        if asyncio.get_running_loop() is not state.loop:
            raise EvidenceReadError(reason=EvidenceReadReason.INVOCATION_REVOKED)
        return state

    @property
    def manifest(self) -> EvidenceManifest:
        """Supply the authorized scope to the trusted invocation owner."""
        return self._live().ledger.manifest

    @property
    def deadline(self) -> float:
        """Expose the effective event-loop deadline to the invocation owner."""
        return self._live().deadline

    @property
    def lease(self) -> EvidenceLease:
        """Supply the shared snapshot only to the orchestrator."""
        return self._live().lease

    @property
    def usage(self) -> EvidenceUsage:
        """Retain numeric observations even after all capabilities are discarded."""
        return self._usage if self._active is None else self._active.ledger.usage

    @property
    def buffer_peaks(self) -> tuple[int, int]:
        """Report observed load slots and resident canonical content bytes."""
        cache = self._live().cache
        return cache.peak_slots, cache.peak_resident_bytes

    async def _prepare(self, *, position: EvidencePosition) -> tuple[MeasuredEntry, ...]:
        """Load a prefix between two read-only authority observations."""
        state = self._live()
        await state.lease.verify()
        self._live().check()
        prefix: tuple[MeasuredEntry, ...] = ()
        if state.ledger.manifest.captures:
            prefix = PagePolicy.page_prefix(
                entries=await state.cache.get(index=position.capture),
                start=position.offset,
                limit=position.limit,
            )
        self._live().check()
        await state.lease.verify()
        return prefix

    async def page(
        self,
        *,
        cursor: EvidenceCursor | None,
        capture_id: EvidenceCaptureId | None,
        byte_limit: int,
    ) -> EvidencePage:
        """Charge admission before retrieval and publish only under the current authority."""
        state = self._live()
        try:
            state.check()
            state.check_capacity()
            position = state.ledger.admit(
                cursor=cursor, capture_id=capture_id, byte_limit=byte_limit
            )
            async with asyncio.timeout_at(state.deadline):
                prepared = await state.run_pending(operation=self._prepare(position=position))
            self._live().check()
            return state.ledger.publish(position=position, entries=prepared, check=state.check)
        except TimeoutError:
            if state.loop.time() < state.deadline:
                raise EvidenceReadError(reason=EvidenceReadReason.EVIDENCE_UNAVAILABLE) from None
            await self.close(reason=EvidenceReadReason.DEADLINE_EXCEEDED)
            raise EvidenceReadError(reason=self._reason) from None
        except EvidenceReadError as error:
            if error.reason in (
                EvidenceReadReason.DEADLINE_EXCEEDED,
                EvidenceReadReason.LEASE_LOST,
            ):
                await self.close(reason=error.reason)
            raise
        except SourceRevisionMismatchError:
            raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_MISMATCH) from None
        except ResourceLimitError:
            raise EvidenceReadError(reason=EvidenceReadReason.MATERIALIZATION_LIMIT) from None
        except (DomainKernelError, OSError, ValueError, TypeError):
            raise EvidenceReadError(reason=EvidenceReadReason.EVIDENCE_UNAVAILABLE) from None

    def freeze(
        self,
        *,
        request: str | None = None,
        attempt: str | None = None,
        selected: frozenset[IssuedWitnessId] | None = None,
    ) -> OfferedEvidence:
        """Freeze this request's permissible inventory before accepting its response."""
        state = self._live()
        state.check()
        if (request is None) != (attempt is None) or any(
            value is not None and (not value.strip() or len(value) > _MAX_REQUEST_LENGTH)
            for value in (request, attempt)
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        return OfferedEvidence(
            invocation_id=self.manifest.invocation_id,
            manifest=self.manifest.digest,
            context=state.context,
            request=request,
            attempt=attempt,
            issued=state.ledger.inventory(selected=selected),
        )

    async def _verify_and_seal(
        self,
        *,
        state: ActiveEvidence,
        offered: OfferedEvidence,
        claims: tuple[WitnessClaim, ...],
        response: tuple[bytes, list[Evidence] | None],
        final: bool,
    ) -> SealedEvidence:
        """Keep both lease observations and all retrievals in the same drainable task."""
        await state.lease.verify()
        if not final:
            self._live().check()
        sealed = await SealEvidenceService.seal_captured(
            cache=state.cache,
            offered=offered,
            claims=claims,
            result=response[0],
            citations=response[1],
        )
        if not final:
            self._live().check()
        await state.lease.verify()
        return sealed

    async def seal(
        self,
        *,
        offered: OfferedEvidence,
        claims: tuple[WitnessClaim, ...],
        result: bytes,
        final: bool = False,
        citations: list[Evidence] | None = None,
    ) -> SealedEvidence:
        """Close access at strategy return and validate only the original offered inventory."""
        state = self._live()
        if final:
            await self.close()
        return await self._seal(
            state=state, offered=offered, claims=claims, response=(result, citations), final=final
        )

    async def seal_returned[T](
        self,
        *,
        offered: OfferedEvidence,
        prepare: Callable[[], tuple[T, tuple[WitnessClaim, ...], bytes]],
        citations: list[Evidence],
    ) -> tuple[T, SealedEvidence]:
        """Revoke live reads before detaching the returned response on a worker."""
        state = self._live()
        await self.close()
        state.check()
        detached, claims, result = await run_parser(parse=prepare)
        sealed = await self._seal(
            state=state, offered=offered, claims=claims, response=(result, citations), final=True
        )
        return detached, sealed

    async def _seal(
        self,
        *,
        state: ActiveEvidence,
        offered: OfferedEvidence,
        claims: tuple[WitnessClaim, ...],
        response: tuple[bytes, list[Evidence] | None],
        final: bool,
    ) -> SealedEvidence:
        """Check the frozen inventory and seal under the original lease and deadline."""
        state.check()
        scope = state.ledger.manifest
        if (
            offered.invocation_id != scope.invocation_id
            or offered.manifest != scope.digest
            or offered.context != state.context
            or state.ledger.inventory(selected=frozenset(w.witness_id for w in offered.issued))
            != offered.issued
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)

        try:
            async with asyncio.timeout_at(state.deadline):
                sealed = await state.run_pending(
                    operation=self._verify_and_seal(
                        state=state,
                        offered=offered,
                        claims=claims,
                        response=response,
                        final=final,
                    )
                )
        except TimeoutError:
            if state.loop.time() < state.deadline:
                raise EvidenceReadError(
                    reason=EvidenceReadReason.CORRESPONDENCE_UNAVAILABLE
                ) from None
            await self.close(reason=EvidenceReadReason.DEADLINE_EXCEEDED)
            raise EvidenceReadError(reason=EvidenceReadReason.DEADLINE_EXCEEDED) from None
        except EvidenceReadError as error:
            if error.reason in (
                EvidenceReadReason.DEADLINE_EXCEEDED,
                EvidenceReadReason.LEASE_LOST,
            ):
                await self.close(reason=error.reason)
            raise
        except (DomainKernelError, OSError, TypeError, ValueError):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_UNAVAILABLE) from None
        if not final:
            _ = self._live()
        state.check()
        return sealed

    async def close(
        self, *, reason: EvidenceReadReason = EvidenceReadReason.INVOCATION_REVOKED
    ) -> None:
        """Close the gate synchronously, then drain every SDK-owned load."""
        active = self._active
        if active is None:
            return
        self._reason = reason
        self._usage = active.ledger.usage
        self._active = None
        await active.cancel_pending()

    @staticmethod
    async def _select(
        *, lease: EvidenceLease, sources: Sources, selections: tuple[CaptureSelection, ...]
    ) -> tuple[AuthorizedCapture, ...]:
        """Verify project membership and bound all private manifest metadata."""
        if len(selections) > MAX_CAPTURES:
            raise EvidenceReadError(
                reason=EvidenceReadReason.MATERIALIZATION_LIMIT, limit=MAX_CAPTURES
            )
        result: list[AuthorizedCapture] = []
        remaining = MAX_MANIFEST_BYTES
        seen: set[EvidenceCaptureId] = set()
        await lease.verify()
        for selection in selections:
            if selection.inspected.revision.project_id != lease.operation.project_id:
                raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED)
            try:
                capture = await EvidenceManifestService.authorize_capture(
                    selection=selection, sources=sources
                )
            except ResourceLimitError:
                raise EvidenceReadError(reason=EvidenceReadReason.MATERIALIZATION_LIMIT) from None
            except EvidenceReadError:
                raise
            except DomainKernelError:
                raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED) from None
            remaining -= len(EvidenceManifestService.authorization_bytes(capture=capture))
            if remaining < 0:
                raise EvidenceReadError(
                    reason=EvidenceReadReason.MATERIALIZATION_LIMIT, limit=MAX_MANIFEST_BYTES
                )
            if capture.header.id in seen:
                raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED)
            seen.add(capture.header.id)
            result.append(capture)
        await lease.verify()
        return tuple(result)

    @staticmethod
    @asynccontextmanager
    async def open_evidence(
        *,
        lease: EvidenceLease,
        sources: Sources,
        selections: tuple[CaptureSelection, ...],
        limits: EvidenceReadLimits,
        context: EvidenceContext,
    ) -> AsyncGenerator[ReadEvidenceService]:
        """Bind the owner-approved intent and pins to one live strategy execution."""
        operation = lease.operation
        if (
            operation.operation != "advance_discovery"
            or operation.model_id is None
            or operation.project_id != context.scope.project_id
            or operation.model_id != context.scope.model_id
            or operation.idempotency_key != context.run_id.value
            or operation.request_hash != context.intent
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + limits.max_elapsed_seconds
        try:
            async with asyncio.timeout_at(deadline):
                authorized = await ReadEvidenceService._select(
                    lease=lease, sources=sources, selections=selections
                )
        except TimeoutError:
            raise EvidenceReadError(reason=EvidenceReadReason.DEADLINE_EXCEEDED) from None
        del selections
        scope = EvidenceManifestService.manifest(
            run_id=DiscoveryRunId(value=operation.idempotency_key),
            captures=authorized,
            context=Hashing.hash_bytes(content=RecordCodec.encode(value=context)),
            limits=limits,
        )
        state = ActiveEvidence(
            ledger=EvidenceLedger(
                manifest=scope,
                incomplete=frozenset(item.header.id for item in authorized if item.incomplete),
            ),
            cache=EvidenceCache(sources=sources, captures=authorized),
            lease=lease,
            deadline=deadline,
            loop=loop,
            context=context,
        )
        state.check()
        service = ReadEvidenceService(active=state)
        del state
        try:
            yield service
        finally:
            await service.close()
