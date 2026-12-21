"""Force actual reader races during fixture resolution without scheduling sleeps."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, final

import pytest

import domain_kernel as dk
from domain_kernel.discovery.api.proposal_invocation import ProposalInvocation
from domain_kernel.discovery.application.services.proposal_service import ProposalService
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
from domain_kernel.shared.infrastructure.persistence.repositories import (
    sqlalchemy_idempotency_repository,
)
from tests.support.discovery.pipeline.fixtures import SCOPE, batch, propose
from tests.support.evidence_reader import LIMITS, ingest, prose, reading

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain_kernel.discovery.application.services.read_evidence_service import (
        ReadEvidenceService,
    )
    from domain_kernel.discovery.domain.value_objects.offered_evidence import OfferedEvidence
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@final
class _Gated:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.resume = asyncio.Event()
        self.cleaning = asyncio.Event()
        self.finish_cleanup = asyncio.Event()
        self.finish_cleanup.set()
        self.closed = asyncio.Event()
        self.calls = 0
        self.ignore_cancel = False
        self.clear_cancel = False
        self.fault: Exception | None = None

    @asynccontextmanager
    async def open(
        self, *, origin: dk.ParsedSourceOrigin, limits: dk.ProcessingLimits
    ) -> AsyncGenerator[dk.ParsedPayload]:
        assert limits.max_source_bytes > 0
        self.calls += 1
        self.started.set()
        try:
            if self.fault is not None:
                raise self.fault
            try:
                _ = await self.resume.wait()
            except asyncio.CancelledError:
                if not self.ignore_cancel:
                    raise
                if self.clear_cancel:
                    task = asyncio.current_task()
                    assert task is not None
                    _ = task.uncancel()
            yield dk.ParsedPayload(origin=origin, parts=prose("held"))
        finally:
            self.cleaning.set()
            _ = await self.finish_cleanup.wait()
            self.closed.set()


async def _fixture(
    backend: DatabaseBackend, gate: _Gated
) -> tuple[dk.ClientIntegrations, CaptureSelection]:
    integrations = dk.ClientIntegrations(
        parsed_source_providers=[dk.ParsedSourceProvider(name="test", resolver=gate)]
    )
    project = await dk.Client(
        actor="owner", config=backend.config, integrations=integrations
    ).create_project(name="rules")
    return integrations, CaptureSelection(
        inspected=await ingest(project=project, name="first", parts=prose("held"))
    )


async def test_two_reads_compete_for_four_bytes(database_backend: DatabaseBackend) -> None:
    gate = _Gated()
    integrations, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend,
        integrations=integrations,
        selections=(selection,),
        limits=replace(LIMITS, max_total_bytes=4, max_issued_witnesses=1),
    ) as service:
        reader = dk.EvidenceReader(service=service)
        left = asyncio.create_task(reader.page(byte_limit=4))
        right = asyncio.create_task(reader.page(byte_limit=4))
        async with asyncio.timeout(10):
            _ = await gate.started.wait()
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(byte_limit=4)
        assert error.value.reason is dk.EvidenceReadReason.CONCURRENT_READ_LIMIT
        gate.resume.set()
        results = await asyncio.gather(left, right, return_exceptions=True)
        assert sum(isinstance(item, dk.EvidencePage) for item in results) == 1
        assert [item.reason for item in results if isinstance(item, dk.EvidenceReadError)] == [
            dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED
        ]
        assert gate.closed.is_set()
        assert gate.calls == 1
        assert (service.usage.reads, service.usage.witnesses, service.usage.delivered_bytes) == (
            2,
            1,
            4,
        )


@pytest.mark.parametrize("event", ["cancel", "expiry", "lease", "return"])
async def test_close_during_retrieval(database_backend: DatabaseBackend, event: str) -> None:
    gate = _Gated()
    integrations, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend, integrations=integrations, selections=(selection,)
    ) as service:
        reader = dk.EvidenceReader(service=service)
        work = asyncio.create_task(reader.page(byte_limit=4))
        async with asyncio.timeout(10):
            _ = await gate.started.wait()
        if event == "lease":
            factory = database_backend.factory()
            async with factory() as tx, tx.begin():
                await tx.operations.release(
                    invocation=service.lease.operation, lease=service.lease.current
                )
                _ = await tx.operations.claim(invocation=service.lease.operation, owner="new")
            gate.resume.set()
            with pytest.raises(dk.EvidenceReadError) as error:
                _ = await work
            assert error.value.reason is dk.EvidenceReadReason.LEASE_LOST
        elif event == "expiry":
            with pytest.MonkeyPatch.context() as patch:
                loop = asyncio.get_running_loop()
                current = loop.time()
                patch.setattr(loop, "time", lambda: current + LIMITS.max_elapsed_seconds)
                gate.resume.set()
                with pytest.raises(dk.EvidenceReadError) as error:
                    _ = await work
                assert error.value.reason is dk.EvidenceReadReason.DEADLINE_EXCEEDED
        elif event == "cancel":
            _ = work.cancel()
            with pytest.raises(asyncio.CancelledError):
                _ = await work
            await service.close()
    if event == "return":
        with pytest.raises(asyncio.CancelledError):
            _ = await work
    assert gate.closed.is_set()
    assert (service.usage.reads, service.usage.delivered_bytes, service.usage.witnesses) == (
        1,
        0,
        0,
    )
    with pytest.raises(dk.EvidenceReadError):
        _ = await reader.page(byte_limit=4)


async def test_cancellation_of_invocation_before_access(database_backend: DatabaseBackend) -> None:
    gate = _Gated()
    integrations, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend, selections=(selection,), integrations=integrations
    ) as service:
        reader = dk.EvidenceReader(service=service)
        await service.close()
        with pytest.raises(dk.EvidenceReadError):
            _ = await reader.page(byte_limit=4)
    assert service.usage.reads == 0
    assert not gate.started.is_set()


@pytest.mark.parametrize("event", ["lease", "expiry"])
async def test_revocation_before_loading(database_backend: DatabaseBackend, event: str) -> None:
    gate = _Gated()
    integrations, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend, selections=(selection,), integrations=integrations
    ) as service:
        reader = dk.EvidenceReader(service=service)
        with pytest.MonkeyPatch.context() as patch:
            if event == "lease":
                factory = database_backend.factory()
                async with factory() as tx, tx.begin():
                    await tx.operations.release(
                        invocation=service.lease.operation, lease=service.lease.current
                    )
                reason = dk.EvidenceReadReason.LEASE_LOST
            else:
                loop = asyncio.get_running_loop()
                current = loop.time()
                patch.setattr(loop, "time", lambda: current + LIMITS.max_elapsed_seconds)
                reason = dk.EvidenceReadReason.DEADLINE_EXCEEDED
            with pytest.raises(dk.EvidenceReadError) as error:
                _ = await reader.page(byte_limit=4)
            assert error.value.reason is reason
        with pytest.raises(dk.EvidenceReadError):
            _ = await reader.page(byte_limit=4)
        assert not gate.started.is_set()
        assert (service.usage.witnesses, service.usage.delivered_bytes) == (0, 0)


async def test_competing_captures_share_last_witness(database_backend: DatabaseBackend) -> None:
    gate = _Gated()
    integrations = dk.ClientIntegrations(
        parsed_source_providers=[dk.ParsedSourceProvider(name="test", resolver=gate)]
    )
    project = await dk.Client(
        actor="owner", config=database_backend.config, integrations=integrations
    ).create_project(name="rules")
    choices = tuple(
        [
            CaptureSelection(
                inspected=await ingest(project=project, name=name, parts=prose("held"))
            )
            for name in ("left", "right")
        ]
    )
    async with reading(
        backend=database_backend,
        selections=choices,
        integrations=integrations,
        limits=replace(LIMITS, max_issued_witnesses=1),
    ) as service:
        reader = dk.EvidenceReader(service=service)
        tasks = [
            asyncio.create_task(reader.page(capture_id=c.id, byte_limit=4))
            for c in service.manifest.captures
        ]
        async with asyncio.timeout(10):
            _ = await gate.started.wait()
        assert service.usage.reads == len(tasks)
        gate.resume.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        assert [r.reason for r in results if isinstance(r, dk.EvidenceReadError)] == [
            dk.EvidenceReadReason.WITNESS_LIMIT
        ]
        assert sum(isinstance(r, dk.EvidencePage) for r in results) == 1
        assert (service.usage.witnesses, service.usage.delivered_bytes, service.usage.captures) == (
            1,
            4,
            2,
        )


@pytest.mark.parametrize("clear", [False, True])
async def test_resolver_suppressing_cancellation_cannot_issue(
    database_backend: DatabaseBackend, *, clear: bool
) -> None:
    gate = _Gated()
    gate.ignore_cancel = True
    gate.clear_cancel = clear
    adapters, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend, integrations=adapters, selections=(selection,)
    ) as service:
        reader = dk.EvidenceReader(service=service)
        work = asyncio.create_task(reader.page(byte_limit=4))
        async with asyncio.timeout(10):
            _ = await gate.started.wait()
        _ = work.cancel()
        with pytest.raises(asyncio.CancelledError):
            _ = await work
        assert gate.closed.is_set()
        assert (service.usage.reads, service.usage.delivered_bytes, service.usage.witnesses) == (
            1,
            0,
            0,
        )
        assert service.freeze().issued == ()


async def test_repeated_cancellation_waits_for_resolver_cleanup(
    database_backend: DatabaseBackend,
) -> None:
    gate = _Gated()
    gate.ignore_cancel = gate.clear_cancel = True
    gate.finish_cleanup.clear()
    adapters, selection = await _fixture(database_backend, gate)
    async with (
        reading(
            backend=database_backend, integrations=adapters, selections=(selection,)
        ) as service,
        asyncio.timeout(10),
    ):
        work = asyncio.create_task(dk.EvidenceReader(service=service).page(byte_limit=4))
        _ = await gate.started.wait()
        _ = work.cancel()
        _ = await gate.cleaning.wait()
        _ = work.cancel()
        _ = asyncio.get_running_loop().call_soon(gate.finish_cleanup.set)
        with pytest.raises(asyncio.CancelledError):
            _ = await work
        assert gate.closed.is_set()
        assert service.freeze().issued == ()


@asynccontextmanager
async def _evicted_witness(
    backend: DatabaseBackend, gate: _Gated
) -> AsyncGenerator[tuple[ReadEvidenceService, OfferedEvidence, WitnessClaim]]:
    gate.resume.set()
    adapters, first = await _fixture(backend, gate)
    project = await dk.Client(config=backend.config, integrations=adapters).get_project(
        name="rules"
    )
    second = await ingest(project=project, name="second", parts=prose("held"))
    third = await ingest(project=project, name="third", parts=prose("held"))
    selections = (first, CaptureSelection(inspected=second), CaptureSelection(inspected=third))
    async with reading(backend=backend, integrations=adapters, selections=selections) as service:
        reader = dk.EvidenceReader(service=service)
        page = await reader.page(byte_limit=4)
        offer = service.freeze()
        for capture in service.manifest.captures[1:]:
            _ = await reader.page(capture_id=capture.id, byte_limit=4)
        gate.started.clear()
        gate.closed.clear()
        yield service, offer, WitnessClaim(witness_id=page.entries[0].witness_id)


@pytest.mark.parametrize("cancel_read", ["never", "before_validation", "during_validation"])
@pytest.mark.parametrize("clear", [False, True])
async def test_cancelled_validation_drains_reader_cleanup(
    database_backend: DatabaseBackend, *, clear: bool, cancel_read: str
) -> None:
    gate = _Gated()
    async with _evicted_witness(database_backend, gate) as (service, _, claim):
        gate.resume.clear()
        gate.cleaning.clear()
        gate.finish_cleanup.clear()
        gate.ignore_cancel = gate.clear_cancel = clear
        owner = ProposalService(scope=replace(SCOPE, manifest=service.manifest), reader=service)
        request = ProposalInvocation.request(owner=owner)
        value = batch(
            propose("order", dk.ConceptDefinition(), witness=claim.witness_id), scope=owner.scope
        )
        read = asyncio.create_task(request.reader.page(byte_limit=4))
        async with asyncio.timeout(10):
            _ = await gate.started.wait()
            usage = service.usage
            if cancel_read == "before_validation":
                assert read.cancel()
                _ = await gate.cleaning.wait()
            validation = asyncio.create_task(
                dk.ProposalValidator(service=owner).validate(batch=value)
            )
            try:
                await asyncio.sleep(0)
                _ = await gate.cleaning.wait()
                if cancel_read == "during_validation":
                    assert read.cancel()
                for _ in range(2):
                    assert validation.cancel()
                    await asyncio.sleep(0)
                assert not validation.done()
                assert not read.done()
            finally:
                gate.finish_cleanup.set()
                outcomes = await asyncio.gather(validation, read, return_exceptions=True)
        assert isinstance(outcomes[0], asyncio.CancelledError)
        if cancel_read == "never" and clear:
            assert isinstance(outcomes[1], dk.EvidenceReadError)
            assert outcomes[1].reason is dk.EvidenceReadReason.INVOCATION_REVOKED
        else:
            assert isinstance(outcomes[1], asyncio.CancelledError)
        assert gate.closed.is_set()
        assert service.usage == usage
        assert owner.captured is None
        assert owner.receipt is None


@pytest.mark.parametrize("observation", [1, 2])
async def test_close_drains_seal_during_lease_inspection(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch, observation: int
) -> None:
    gate = _Gated()
    async with _evicted_witness(database_backend, gate) as (service, offer, claim):
        inspecting = asyncio.Event()
        resume = asyncio.Event()
        finished = asyncio.Event()
        verify = service.lease.verify
        observations = 0

        async def pause_inspection() -> None:
            nonlocal observations
            await verify()
            observations += 1
            if observations == observation:
                inspecting.set()
                try:
                    _ = await resume.wait()
                finally:
                    finished.set()

        monkeypatch.setattr(service.lease, "verify", pause_inspection)
        work = asyncio.create_task(service.seal(offered=offer, claims=(claim,), result=b"answer"))
        async with asyncio.timeout(10):
            _ = await inspecting.wait()
            loads = gate.calls
            await service.close()
            drained = finished.is_set()
            resume.set()
            (outcome,) = await asyncio.gather(work, return_exceptions=True)
        assert gate.calls == loads
        assert drained
        assert isinstance(outcome, asyncio.CancelledError)


@pytest.mark.parametrize("final", [False, True])
async def test_cancelled_seal_drains_a_resolver_that_clears_cancellation(
    database_backend: DatabaseBackend, *, final: bool
) -> None:
    gate = _Gated()
    gate.ignore_cancel = gate.clear_cancel = True
    async with _evicted_witness(database_backend, gate) as (service, offer, claim):
        before = service.usage
        gate.resume.clear()
        work = asyncio.create_task(
            service.seal(offered=offer, claims=(claim,), result=b"answer", final=final)
        )
        async with asyncio.timeout(10):
            _ = await gate.started.wait()
        _ = work.cancel()
        with pytest.raises(asyncio.CancelledError):
            _ = await work
        assert gate.closed.is_set()
        assert service.usage == before


@pytest.mark.parametrize("error_type", [TimeoutError, RuntimeError])
async def test_provider_failure_has_no_invocation_or_content_disclosure(
    database_backend: DatabaseBackend, error_type: type[Exception]
) -> None:
    gate = _Gated()
    gate.fault = error_type("sensitive provider details")
    adapters, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend, integrations=adapters, selections=(selection,)
    ) as service:
        reader = dk.EvidenceReader(service=service)
        with pytest.raises(dk.EvidenceReadError) as failure:
            _ = await reader.page(byte_limit=4)
        assert failure.value.reason is dk.EvidenceReadReason.EVIDENCE_UNAVAILABLE
        assert "sensitive" not in str(failure.value)
        assert (service.usage.reads, service.usage.delivered_bytes, service.usage.witnesses) == (
            1,
            0,
            0,
        )
        gate.fault = None
        gate.resume.set()
        assert (await reader.page(byte_limit=4)).status is dk.EvidencePageStatus.COMPLETE


async def test_failed_lease_observation_closes_access(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = _Gated()
    gate.resume.set()
    adapters, selection = await _fixture(database_backend, gate)
    async with reading(
        backend=database_backend, integrations=adapters, selections=(selection,)
    ) as service:
        reader = dk.EvidenceReader(service=service)
        _ = await reader.page(byte_limit=4)
        before = service.usage

        async def unavailable(*_args: object, **_kwargs: object) -> bool:
            raise OSError("private database connection detail")

        with monkeypatch.context() as patch:
            patch.setattr(
                sqlalchemy_idempotency_repository.SqlAlchemyIdempotencyRepository,
                "is_current",
                unavailable,
            )
            with pytest.raises(dk.EvidenceReadError) as error:
                _ = await reader.page(byte_limit=4)
        assert error.value.reason is dk.EvidenceReadReason.LEASE_LOST
        assert "private" not in str(error.value)
        with pytest.raises(dk.EvidenceReadError) as revoked:
            _ = await reader.page(byte_limit=4)
        assert revoked.value.reason is dk.EvidenceReadReason.LEASE_LOST
        assert service.usage == replace(before, reads=before.reads + 1)
