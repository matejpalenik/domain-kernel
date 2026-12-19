"""Verify the stored request and the extraction selected by a discovery checkpoint."""

from __future__ import annotations

from itertools import batched
from typing import TYPE_CHECKING, final

from sqlalchemy import select

from domain_kernel.discovery.application.discovery_intent import DiscoveryIntent
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.mappers.discovery_run_mapper import (
    DiscoveryRunMapper,
)
from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.discovery.infrastructure.persistence.rows.extraction_row import _ExtractionRow
from domain_kernel.reconciliation.infrastructure.rows.alignment_row import _AlignmentRow
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values
from domain_kernel.shared.infrastructure.persistence.mappers.operation_mapper import OperationMapper
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.shared.json_value import JsonValue
    from domain_kernel.sources.domain.models import SourceRevision


_TASK_BATCH_SIZE = 128


@final
class DiscoveryRunLinks:
    """Check the stored relationships for a discovery run in the current transaction."""

    @staticmethod
    def _requested(*, request: OperationRow, run: DiscoveryRun) -> bool:
        """Check the original discovery inputs, including compatible historical retry forms."""
        prompt = run.snapshot.prompt
        intent = DiscoveryIntent.current(
            revisions=tuple(task.source for task in run.tasks), prompt=prompt
        )

        def matches(value: JsonValue, /) -> bool:
            """Compare a supported request form with the stored invocation."""
            invocation = Invocation.resolve(
                project_id=run.snapshot.scope.project_id,
                model_id=run.snapshot.scope.model_id,
                operation=request.operation,
                key=request.request_key,
                actor=run.actor,
                intent=value,
            )
            return invocation.request_hash.value == request.request_hash

        if matches(intent):
            return True
        return (
            run.schema_version == SchemaDiscoveryPolicy.SCHEMA_V23
            and prompt.schema_options is not None
            and any(
                matches(DiscoveryIntent.v23_requested(intent=intent, coverage=coverage))
                for coverage in ("parent_only", "focused")
            )
        )

    @staticmethod
    async def _owner(*, session: AsyncSession, row: _DiscoveryRow, run: DiscoveryRun) -> bool:
        """Require a single creation or continuation request for this run."""
        parent = run.snapshot.parent_run_id
        requests = (
            await session.scalars(
                select(OperationRow)
                .where(
                    OperationRow.project_id == row.project_id,
                    OperationRow.model_key == row.model_id,
                    OperationRow.result_id == row.id,
                    OperationRow.operation.in_(("discover", "link_discovery_continuation")),
                )
                .limit(2)
            )
        ).all()
        if len(requests) != 1:
            return False
        (request,) = requests
        with catalog_values():
            if OperationMapper.outcome(row=request).resource_kind != "discovery_run":
                return False
            if parent is None:
                return request.operation == "discover" and DiscoveryRunLinks._requested(
                    request=request, run=run
                )
        if (
            request.operation != "link_discovery_continuation"
            or request.request_key != parent.value
        ):
            return False
        original = await session.get(_DiscoveryRow, (row.project_id, row.model_id, parent.value))
        if original is None:
            return False
        ancestor = DiscoveryRunMapper.from_row(row=original)
        return (
            ancestor.snapshot.prompt == run.snapshot.prompt
            and request.request_hash
            == Invocation.resolve(
                project_id=run.snapshot.scope.project_id,
                model_id=run.snapshot.scope.model_id,
                operation=request.operation,
                key=parent.value,
                actor=ancestor.actor,
                intent=parent.value,
            ).request_hash.value
        )

    @staticmethod
    async def _extracted(
        *,
        session: AsyncSession,
        run: DiscoveryRun,
        tasks: set[tuple[SourceRevision, DiscoveryDraftId]],
    ) -> bool:
        """Resolve the source requests by primary key, including for single-source runs."""
        state = run.snapshot
        op, draft = OperationRow, _ExtractionRow
        for batch in batched(tasks, _TASK_BATCH_SIZE, strict=False):
            expected = {
                DiscoveryIntent.source_key(run_id=state.id, source=source): (source, identifier)
                for source, identifier in batch
            }
            results = await session.execute(
                select(op, draft.intent)
                .join(
                    draft,
                    (draft.project_id == op.project_id)
                    & (draft.model_id == op.model_key)
                    & (draft.identity == op.result_id),
                )
                .where(
                    op.project_id == state.scope.project_id.value,
                    op.model_key == state.scope.model_id.value,
                    op.operation == "extract_proposals",
                    op.request_key.in_(tuple(expected)),
                    draft.result.is_not(None),
                )
            )
            for request, content in results:
                source, identifier = expected.pop(request.request_key)
                with catalog_values():
                    outcome = OperationMapper.outcome(row=request)
                intent = StoredRecords.decode(content=content, expected=ExtractionIntent)
                if (
                    outcome.resource_kind != "discovery_draft"
                    or outcome.resource_id != identifier.value
                    or intent.id != identifier
                    or intent.run_id != state.id
                    or intent.source_revisions != (source,)
                    or intent.context != state.context
                    or intent.prompt != state.prompt
                ):
                    return False
            if expected:
                return False
        return True

    @staticmethod
    async def _checkpoints(*, session: AsyncSession, run: DiscoveryRun) -> bool:
        """Follow only unchanged source/draft pairs back to their originating run."""
        pending = {(task.source, task.draft_id) for task in run.tasks if task.draft_id is not None}
        seen = {run.snapshot.id}
        scope = run.snapshot.scope
        while pending and (parent := run.snapshot.parent_run_id) is not None:
            if parent in seen:
                return False
            seen.add(parent)
            row = await session.get(
                _DiscoveryRow, (scope.project_id.value, scope.model_id.value, parent.value)
            )
            if row is None:
                return False
            ancestor = DiscoveryRunMapper.from_row(row=row)
            inherited = pending.intersection(
                (task.source, task.draft_id) for task in ancestor.tasks if task.draft_id is not None
            )
            if not await DiscoveryRunLinks._extracted(
                session=session, run=run, tasks=pending - inherited
            ):
                return False
            run, pending = ancestor, inherited
        return await DiscoveryRunLinks._extracted(session=session, run=run, tasks=pending)

    @staticmethod
    async def _output(*, session: AsyncSession, row: _DiscoveryRow, run: DiscoveryRun) -> bool:
        """Match any selected results to this run and its completed extraction."""
        state = run.snapshot
        # v23 checkpoints the consolidated draft and its alignment together. Earlier
        # runs could expose a source draft while its alignment was still pending.
        if (
            run.schema_version == SchemaDiscoveryPolicy.SCHEMA_V23
            and state.reconciliation_id is None
        ):
            return state.discovery_id is None and state.status not in (
                RunStatus.NEEDS_REVIEW,
                RunStatus.READY_TO_PREPARE,
            )
        if state.discovery_id is None:
            return True
        content = await session.scalar(
            select(_ExtractionRow.intent).where(
                _ExtractionRow.project_id == row.project_id,
                _ExtractionRow.model_id == row.model_id,
                _ExtractionRow.identity == state.discovery_id.value,
                _ExtractionRow.result.is_not(None),
            )
        )
        if content is None:
            return False
        intent = StoredRecords.decode(content=content, expected=ExtractionIntent)
        if (
            intent.id != state.discovery_id
            or intent.run_id != state.id
            or intent.context != state.context
            or intent.prompt != state.prompt
        ):
            return False
        if state.reconciliation_id is None:
            return True
        draft = await session.scalar(
            select(_AlignmentRow.draft_id).where(
                _AlignmentRow.project_id == row.project_id,
                _AlignmentRow.model_id == row.model_id,
                _AlignmentRow.id == state.reconciliation_id.value,
            )
        )
        return draft == state.discovery_id.value

    @staticmethod
    async def checked(*, session: AsyncSession, row: _DiscoveryRow) -> DiscoveryRun:
        """Use only the original request and the matching completed extraction and alignment."""
        run = DiscoveryRunMapper.from_row(row=row)
        prompt = run.snapshot.prompt
        if (
            prompt.instructions_hash
            != Hashing.hash_bytes(content=prompt.effective_instructions.encode())
            or not await DiscoveryRunLinks._owner(session=session, row=row, run=run)
            or not await DiscoveryRunLinks._checkpoints(session=session, run=run)
            or not await DiscoveryRunLinks._output(session=session, row=row, run=run)
        ):
            raise StoredRecords.mismatch(
                expected=DiscoveryRun, identifier=row.id, content=row.content
            )
        return run
