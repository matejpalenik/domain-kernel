"""Translate invocation, lease, and outcome fields for persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, final

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.catalog_fields import incompatible
from domain_kernel.shared.infrastructure.persistence.stored_records import invalid_record
from domain_kernel.shared.infrastructure.persistence.workspace_format import FAMILIES

if TYPE_CHECKING:
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease
    from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow

type _Owner = tuple[str, str, str, str, str]


def _binding(*, owner: _Owner, outcome: OperationOutcome) -> str:
    return Hashing.hash_json(
        value=(
            "operation-result-v1",
            owner,
            outcome.resource_kind,
            outcome.resource_id,
            outcome.resource_version,
        )
    ).value


def _invalid_result(*, kind: str, identity: str) -> DatabaseCompatibilityError:
    family_name = {
        "coordinated_case": "review_case",
        "discovery_draft": "extraction_result",
        "artifact": "audit_artifact",
    }.get(kind, kind)
    for family in FAMILIES:
        if family.name == family_name:
            return invalid_record(family=family, identifier=identity, content=b"")
    return DatabaseCompatibilityError(
        inspection=incompatible(reason="Stored operation result is incompatible.")
    )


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
    def stored_kinds(*, kind: str) -> tuple[str, str]:
        """Accept both original WS-1 results and completions with an owner check."""
        return kind, kind + "@1"

    @staticmethod
    def outcome(*, row: OperationRow) -> OperationOutcome:
        """Check the scoped completion before returning its original resource version."""
        stored, identity, version = row.result_kind, row.result_id, row.result_version
        if stored is None or identity is None:
            raise ValueError("An incomplete operation has no outcome")
        kind, marker, revision = stored.partition("@")
        if not marker:
            return OperationOutcome(
                resource_kind=kind, resource_id=identity, resource_version=version
            )
        if revision != "1" or version is None:
            raise _invalid_result(kind=kind, identity=identity)
        digest, separator, resource_version = version.partition("/")
        outcome = OperationOutcome(
            resource_kind=kind, resource_id=identity, resource_version=resource_version or None
        )
        owner = (row.project_id, row.model_key, row.operation, row.request_key, row.request_hash)
        if not separator or digest != _binding(owner=owner, outcome=outcome):
            raise _invalid_result(kind=kind, identity=identity)
        return outcome

    @staticmethod
    def outcome_values(
        *, invocation: Invocation, outcome: OperationOutcome
    ) -> dict[str, str | None]:
        """Commit the exact scoped key and original outcome under the existing lease."""
        owner = (
            invocation.project_id.value,
            invocation.model_id.value if invocation.model_id else "",
            invocation.operation,
            invocation.idempotency_key,
            invocation.request_hash.value,
        )
        digest = _binding(owner=owner, outcome=outcome)
        return {
            **OperationMapper.lease_values(lease=None),
            "result_kind": OperationMapper.stored_kinds(kind=outcome.resource_kind)[1],
            "result_id": outcome.resource_id,
            "result_version": digest + "/" + (outcome.resource_version or ""),
        }
