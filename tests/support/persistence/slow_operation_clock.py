"""Coordinate simulated slow I/O with the real database lease renewal."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from threading import Event
from typing import TYPE_CHECKING, final

from domain_kernel.shared.infrastructure.persistence.repositories import (
    sqlalchemy_idempotency_repository,
)

if TYPE_CHECKING:
    import pytest

    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease


@final
class SlowOperationClock:
    """Keep the worker inside the initial lease until a heartbeat covers completion."""

    def __init__(self) -> None:
        """Schedule completion beyond the initial one-minute lease."""
        self._now = datetime(2026, 11, 17, tzinfo=UTC)
        self._finish = self._now + timedelta(seconds=75)
        self._renewed = Event()

    def __call__(self) -> datetime:
        """Supply the transaction factory's current time."""
        return self._now

    @property
    def finished(self) -> bool:
        """Confirm that the worker reached completion under an extended lease."""
        return self._renewed.is_set() and self._now == self._finish

    def observe_renewals(self, *, monkeypatch: pytest.MonkeyPatch) -> None:
        """Ignore early heartbeats that leave the original expiry unchanged."""
        repository_type = sqlalchemy_idempotency_repository.SqlAlchemyIdempotencyRepository
        renew = repository_type.renew

        async def observe(
            repository: sqlalchemy_idempotency_repository.SqlAlchemyIdempotencyRepository,
            *,
            invocation: Invocation,
            lease: Lease,
        ) -> Lease:
            updated = await renew(repository, invocation=invocation, lease=lease)
            if lease.expires_at <= self._finish < updated.expires_at:
                self._renewed.set()
            return updated

        monkeypatch.setattr(repository_type, "renew", observe)

    def wait_for_renewal(self) -> None:
        """Pause the I/O worker at 45 seconds. Wall time only guards against a deadlock."""
        self._now += timedelta(seconds=45)
        if not self._renewed.wait(timeout=10):
            raise AssertionError("No heartbeat extended the lease through the slow operation")
        self._now = self._finish
