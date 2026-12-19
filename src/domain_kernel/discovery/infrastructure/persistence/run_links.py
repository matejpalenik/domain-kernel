"""Verify the stored request and the extraction selected by a discovery checkpoint."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from sqlalchemy import select

from domain_kernel.discovery.application.discovery_intent import DiscoveryIntent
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

    from domain_kernel.shared.json_value import JsonValue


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
    async def _output(*, session: AsyncSession, row: _DiscoveryRow, run: DiscoveryRun) -> bool:
        """Match any selected results to this run and its completed extraction."""
        state = run.snapshot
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
            or intent.context.scope != state.scope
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
            or not await DiscoveryRunLinks._output(session=session, row=row, run=run)
        ):
            raise StoredRecords.mismatch(
                expected=DiscoveryRun, identifier=row.id, content=row.content
            )
        return run
