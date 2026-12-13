"""Discovery discovery run."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.value_objects.source_checkpoint import SourceCheckpoint
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.enums.run_status import RunStatus
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult


@dataclass(frozen=True, kw_only=True)
class DiscoveryRun:
    """The replayable request and all of its durable source checkpoints."""

    snapshot: DiscoveryResult
    actor: str
    schema_json: str
    tasks: tuple[SourceCheckpoint, ...]
    workflow_profile: str | None = None
    schema_version: str | None = None

    def __post_init__(self) -> None:
        """Require the captured schema bytes and detached exact source checkpoints."""
        TextValidation.require_text(value=self.actor, field="Run actor")
        TextValidation.require_text(value=self.schema_json, field="Response schema")
        if self.workflow_profile is not None:
            TextValidation.require_text(
                value=self.workflow_profile, field="Discovery workflow profile"
            )

        if self.schema_version is not None:
            TextValidation.require_text(value=self.schema_version, field="Discovery schema policy")

        if self.snapshot.prompt.response_schema_hash != Hashing.hash_bytes(
            content=self.schema_json.encode()
        ):
            raise ValueError("Use the exact response schema captured before discovery.")

        tasks = SequenceValidation.snapshot_sequence(
            items=self.tasks, item_type=SourceCheckpoint, field="Source checkpoints"
        )
        if (
            not tasks
            or len({item.source for item in tasks}) != len(tasks)
            or any(item.source.project_id != self.snapshot.scope.project_id for item in tasks)
        ):
            raise ValueError("Use distinct source checkpoints scoped to this project.")

        object.__setattr__(self, "tasks", tasks)

    def advance(
        self,
        *,
        status: RunStatus,
        task: SourceCheckpoint | None = None,
    ) -> DiscoveryRun:
        """Record a stage or advance exactly one source while preserving earlier work."""
        tasks = self.tasks
        snapshot = self.snapshot
        draft_id = snapshot.discovery_id
        alignment_id = snapshot.reconciliation_id
        if task is not None:
            if all(item.source != task.source for item in tasks):
                raise ValueError("Advance a source captured by this discovery run.")

            tasks = tuple(task if item.source == task.source else item for item in tasks)
            if task.draft_id is not None and self.schema_version is None:
                draft_id, alignment_id = task.draft_id, task.alignment_id

        return replace(
            self,
            tasks=tasks,
            snapshot=replace(
                snapshot,
                version=snapshot.version + 1,
                status=status,
                failures=tuple(item.failure for item in tasks if item.failure is not None),
                discovery_id=draft_id,
                reconciliation_id=alignment_id,
            ),
        )
