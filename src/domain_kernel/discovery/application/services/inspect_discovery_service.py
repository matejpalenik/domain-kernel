"""Inspect detached discovery results and evidence from short transactions."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, final, override

from domain_kernel.discovery.application.protocols.extraction_transaction import (
    ExtractionTransaction,
)
from domain_kernel.discovery.application.protocols.inspect_discovery import InspectDiscovery
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.sources.domain.models import SourceRevision

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain_kernel.discovery.application.protocols.discovery_transaction import (
        DiscoveryTransaction,
    )
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
    from domain_kernel.discovery.domain.value_objects.discovery_coverage import DiscoveryCoverage
    from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
    from domain_kernel.discovery.domain.value_objects.relationship_binding import (
        RelationshipBinding,
    )
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory
    from domain_kernel.shared.application.results.page import Page
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class InspectDiscoveryService(InspectDiscovery):
    """Read the current run and its persisted evidence through scoped capabilities."""

    def __init__(
        self,
        *,
        scope: ModelScope,
        resources: UnitOfWorkFactory[DiscoveryTransaction],
    ) -> None:
        """Capture only the scope and resources needed for inspection."""
        self._scope = scope
        self._resources = resources

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[DiscoveryTransaction]:
        """Read one detached snapshot inside a short transaction."""
        async with self._resources() as transaction, transaction.begin(read_only=True):
            yield transaction

    @override
    async def get(self, *, run_id: DiscoveryRunId) -> DiscoveryResult:
        """Return a run independently of any inference configuration."""
        RuntimeTypeValidation.require_exact(
            value=run_id, expected=DiscoveryRunId, field="Discovery run ID"
        )

        async with self._transaction() as transaction:
            return (await transaction.discovery_runs.get(scope=self._scope, run_id=run_id)).snapshot

    @override
    async def bindings(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> tuple[RelationshipBinding, ...]:
        """Read resolved bindings from one exact source in a run."""
        draft = await self._source_draft(run_id=run_id, source=source)
        return tuple(draft.relationship_bindings) if draft is not None else ()

    @override
    async def held_relationships(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> tuple[HeldRelationship, ...]:
        """Read verified claims awaiting endpoint review."""
        draft = await self._source_draft(run_id=run_id, source=source)
        return tuple(draft.held_relationships) if draft is not None else ()

    @override
    async def coverage(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> DiscoveryCoverage | None:
        """Read persisted omission coverage for a captured source."""
        draft = await self._source_draft(run_id=run_id, source=source)
        return (
            next((entry for entry in draft.coverage if entry.source == source), None)
            if draft
            else None
        )

    async def _source_draft(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> DiscoveryDraft | None:
        """Load the exact draft captured for one source in the selected run."""
        RuntimeTypeValidation.require_exact(
            value=run_id, expected=DiscoveryRunId, field="Discovery run ID"
        )
        RuntimeTypeValidation.require_exact(
            value=source, expected=SourceRevision, field="Source revision"
        )
        if source.project_id != self._scope.project_id:
            raise ScopeMismatchError

        async with self._transaction() as transaction:
            run = await transaction.discovery_runs.get(scope=self._scope, run_id=run_id)
            task = next((task for task in run.tasks if task.source == source), None)
            if task is None:
                raise ValueError("Select a source revision captured by this run.")

            if task.draft_id is None:
                return None

            if not isinstance(transaction, ExtractionTransaction):
                raise MissingCapabilityError(message="Configure durable extraction persistence.")

            return await transaction.extraction.draft(identifier=task.draft_id, scope=self._scope)

    @override
    async def list(self, *, limit: int, cursor: PageCursor | None) -> Page[DiscoveryResult]:
        """Page through this workspace's persisted runs."""
        async with self._transaction() as transaction:
            return await transaction.discovery_runs.list(
                scope=self._scope, limit=limit, cursor=cursor
            )
