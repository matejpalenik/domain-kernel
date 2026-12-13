"""Translate invocation, lease, and outcome fields for persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, final

from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome

if TYPE_CHECKING:
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease


@final
class OperationMapper:
    """Translate invocation, lease, and outcome fields for persistence."""

    @staticmethod
    def identity_values(*, invocation: Invocation) -> dict[str, str]:
        """Return the durable key and scope columns of the operation."""
        return {
            "project_id": invocation.project_id.value,
            "model_key": invocation.model_id.value if invocation.model_id else "",
            "operation": invocation.operation,
            "request_key": invocation.idempotency_key,
        }

    @staticmethod
    def timestamp(*, time: datetime) -> str:
        """Normalize a timestamp to the UTC representation used by lease comparisons."""
        if time.utcoffset() is None:
            raise ValueError("The operation clock must return a time with a time zone")

        return time.astimezone(UTC).isoformat(timespec="microseconds")

    @staticmethod
    def lease_values(*, lease: Lease | None) -> dict[str, str | None]:
        """Encode the current holder or clear the persisted lease fields."""
        if lease is None:
            return {"lease_token": None, "lease_owner": None, "expires_at": None}

        return {
            "lease_token": lease.token,
            "lease_owner": lease.owner,
            "expires_at": OperationMapper.timestamp(time=lease.expires_at),
        }

    @staticmethod
    def outcome(*, kind: str, identity: str, version: str | None) -> OperationOutcome:
        """Restore the exact stored completion outcome."""
        return OperationOutcome(resource_kind=kind, resource_id=identity, resource_version=version)

    @staticmethod
    def outcome_values(*, outcome: OperationOutcome) -> dict[str, str | None]:
        """Encode an outcome and clear the completed operation lease."""
        return {
            **OperationMapper.lease_values(lease=None),
            "result_kind": outcome.resource_kind,
            "result_id": outcome.resource_id,
            "result_version": outcome.resource_version,
        }
