"""Exercise replay and lease fencing over independent database transactions."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from domain_kernel import (
    ClientConfiguration,
    DatabaseCompatibilityError,
    ProjectId,
    StaleStateError,
)
from domain_kernel._database import SchemaManager, SQLiteSettings
from domain_kernel.shared.application.idempotency.idempotency_conflict_error import (
    IdempotencyConflictError,
)
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease import Lease
from domain_kernel.shared.application.idempotency.operation_in_progress_error import (
    OperationInProgressError,
)
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.application.protocols.lease_inspection import LeaseInspection
from domain_kernel.shared.infrastructure.persistence.repositories import (
    sqlalchemy_idempotency_repository as idempotency,
)
from tests.support.persistence.database_backend import DatabaseBackend

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def _invoke(*, actor: str = "editor", key: str | None = "workflow") -> Invocation:
    return Invocation.resolve(
        project_id=ProjectId(value="recruitment"),
        model_id=None,
        operation="register-source",
        actor=actor,
        key=key,
        intent={"name": "ai-act-en"},
    )


async def _matching_requests(*, database_backend: DatabaseBackend) -> list[OperationOutcome]:
    invocation = _invoke()

    async def request(*, owner: str) -> OperationOutcome:
        factory = database_backend.factory()
        async with factory() as transaction, transaction.begin():
            claim = await transaction.operations.claim(invocation=invocation, owner=owner)
            if isinstance(claim, OperationOutcome):
                return claim
            outcome = OperationOutcome(resource_kind="source", resource_id=owner)
            await transaction.operations.complete(
                invocation=invocation, lease=claim, outcome=outcome
            )
            return outcome

    # A failed contender must not leave the other five sessions running past test teardown.
    async with asyncio.TaskGroup() as group:
        jobs = [group.create_task(request(owner=f"worker-{i}")) for i in range(6)]
    return [job.result() for job in jobs]


async def test_concurrent_matching_requests_replay_a_single_outcome(
    database_backend: DatabaseBackend,
) -> None:
    results = await _matching_requests(database_backend=database_backend)
    assert len(set(results)) == 1
    factory = database_backend.factory()
    async with factory() as transaction, transaction.begin():
        with pytest.raises(IdempotencyConflictError):
            _ = await transaction.operations.claim(
                invocation=_invoke(actor="reviewer"), owner="retry"
            )


async def test_busy_contender_finishes_all_sibling_transactions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "operations.sqlite3"
    settings = SQLiteSettings(path=path, busy_timeout=1)
    await SchemaManager(settings=settings).initialize()
    backend = DatabaseBackend(config=ClientConfiguration(base_dir=tmp_path), settings=settings)
    held, released, unblock = asyncio.Event(), asyncio.Event(), asyncio.Event()
    complete = idempotency.SqlAlchemyIdempotencyRepository.complete

    async def hold_uncommitted(
        repository: idempotency.SqlAlchemyIdempotencyRepository,
        *,
        invocation: Invocation,
        lease: Lease,
        outcome: OperationOutcome,
    ) -> None:
        await complete(repository, invocation=invocation, lease=lease, outcome=outcome)
        held.set()
        try:
            _ = await unblock.wait()
        finally:
            released.set()

    with monkeypatch.context() as patch:
        patch.setattr(idempotency.SqlAlchemyIdempotencyRepository, "complete", hold_uncommitted)
        try:
            async with asyncio.timeout(10):
                with pytest.raises(ExceptionGroup) as failure:
                    _ = await _matching_requests(database_backend=backend)
            assert held.is_set()
            assert released.is_set()
            for error in failure.value.exceptions:
                assert isinstance(error, DatabaseCompatibilityError)
                assert error.code == "database_busy"
        finally:
            unblock.set()
    with closing(sqlite3.connect(database=path, timeout=0)) as sql:
        _ = sql.execute("BEGIN IMMEDIATE")
        assert sql.execute("SELECT COUNT(*) FROM dk_operation").fetchone() == (0,)
        sql.rollback()
    retry = DatabaseBackend(config=backend.config, settings=SQLiteSettings(path=path))
    assert len(set(await _matching_requests(database_backend=retry))) == 1


async def test_claim_renewal_release_and_expiry_are_fenced(
    database_backend: DatabaseBackend,
) -> None:
    now = datetime(2026, 11, 16, tzinfo=UTC)

    def clock() -> datetime:
        return now

    factory = database_backend.factory(clock=clock)
    invocation = _invoke()
    async with factory() as transaction, transaction.begin():
        initial = await transaction.operations.claim(invocation=invocation, owner="worker-a")
    assert isinstance(initial, Lease)

    now += timedelta(seconds=1)
    async with factory() as transaction, transaction.begin():
        with pytest.raises(OperationInProgressError):
            _ = await transaction.operations.claim(invocation=invocation, owner="worker-b")
        renewed = await transaction.operations.renew(invocation=invocation, lease=initial)
        with pytest.raises(StaleStateError):
            await transaction.operations.release(invocation=invocation, lease=initial)
    assert renewed.expires_at > initial.expires_at

    now = renewed.expires_at
    async with factory() as transaction, transaction.begin():
        next_lease = await transaction.operations.claim(invocation=invocation, owner="worker-b")
        assert isinstance(next_lease, Lease)
        assert next_lease.token != renewed.token
        with pytest.raises(StaleStateError):
            await transaction.operations.complete(
                invocation=invocation,
                lease=renewed,
                outcome=OperationOutcome(resource_kind="source", resource_id="expired"),
            )
        await transaction.operations.release(invocation=invocation, lease=next_lease)

    async with factory() as transaction, transaction.begin():
        with pytest.raises(IdempotencyConflictError):
            _ = await transaction.operations.claim(
                invocation=_invoke(actor="reviewer"), owner="retry"
            )
        assert isinstance(
            await transaction.operations.claim(invocation=invocation, owner="worker-c"),
            Lease,
        )


async def test_outcome_rolls_back_with_transaction(database_backend: DatabaseBackend) -> None:
    factory = database_backend.factory()
    first, second = _invoke(key=None), _invoke(key=None)
    assert first.request_hash == second.request_hash
    assert first.idempotency_key != second.idempotency_key

    async def write_and_fail() -> None:
        async with factory() as transaction, transaction.begin():
            lease = await transaction.operations.claim(invocation=first, owner="worker")
            assert isinstance(lease, Lease)
            await transaction.operations.complete(
                invocation=first,
                lease=lease,
                outcome=OperationOutcome(resource_kind="source", resource_id="rolled-back"),
            )
            raise RuntimeError("transaction interrupted")

    with pytest.raises(RuntimeError, match="transaction interrupted"):
        await write_and_fail()

    async with factory() as transaction, transaction.begin():
        assert isinstance(
            await transaction.operations.claim(invocation=first, owner="retry"), Lease
        )


@pytest.mark.parametrize("cancel_at", ["before_commit", "during_commit", "after_commit"])
async def test_cancellation_retains_transaction_ownership(
    database_backend: DatabaseBackend,
    monkeypatch: pytest.MonkeyPatch,
    cancel_at: str,
) -> None:
    factory = database_backend.factory()
    invocation = _invoke()
    outcome = OperationOutcome(resource_kind="source", resource_id="registered")
    reached_boundary = asyncio.Event()
    release_boundary = asyncio.Event()
    real_commit = AsyncSession.commit

    async def wait_at_boundary() -> None:
        reached_boundary.set()
        _ = await release_boundary.wait()

    async def controlled_commit(session: AsyncSession) -> None:
        if cancel_at == "during_commit":
            await wait_at_boundary()
        await real_commit(session)
        if cancel_at == "after_commit":
            await wait_at_boundary()

    async def request() -> None:
        async with factory() as transaction, transaction.begin():
            lease = await transaction.operations.claim(invocation=invocation, owner="worker")
            assert isinstance(lease, Lease)
            await transaction.operations.complete(
                invocation=invocation, lease=lease, outcome=outcome
            )
            if cancel_at == "before_commit":
                await wait_at_boundary()

    with monkeypatch.context() as replacement:
        replacement.setattr(AsyncSession, "commit", controlled_commit)
        async with asyncio.timeout(5):
            task = asyncio.create_task(request())
            try:
                _ = await reached_boundary.wait()
            finally:
                _ = task.cancel()
                release_boundary.set()
                with pytest.raises(asyncio.CancelledError):
                    await task

    async with factory() as transaction, transaction.begin():
        replay = await transaction.operations.claim(invocation=invocation, owner="retry")
        if cancel_at == "before_commit":
            assert isinstance(replay, Lease)
        else:
            assert replay == outcome


async def test_read_only_inspection_tracks_renewals_and_takeover(
    database_backend: DatabaseBackend,
) -> None:

    now = datetime(2026, 1, 1, tzinfo=UTC)
    factory = database_backend.factory(clock=lambda: now)
    operation = _invoke()
    async with factory() as transaction, transaction.begin():
        lease = await transaction.operations.claim(invocation=operation, owner="original")
    assert isinstance(lease, Lease)
    async with factory() as transaction, transaction.begin(read_only=True):
        inspector = transaction.operations
        assert isinstance(inspector, LeaseInspection)
        assert await inspector.is_current(invocation=operation, lease=lease)
    async with factory() as transaction, transaction.begin():
        renewed = await transaction.operations.renew(invocation=operation, lease=lease)
    async with factory() as transaction, transaction.begin(read_only=True):
        inspector = transaction.operations
        assert isinstance(inspector, LeaseInspection)
        assert not await inspector.is_current(invocation=operation, lease=lease)
        assert await inspector.is_current(invocation=operation, lease=renewed)
    now = renewed.expires_at
    async with factory() as transaction, transaction.begin():
        _ = await transaction.operations.claim(invocation=operation, owner="next")
    async with factory() as transaction, transaction.begin(read_only=True):
        inspector = transaction.operations
        assert isinstance(inspector, LeaseInspection)
        assert not await inspector.is_current(invocation=operation, lease=renewed)
