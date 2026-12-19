"""Verify the stored request and the extraction selected by a discovery checkpoint."""

from __future__ import annotations

from itertools import batched
from typing import TYPE_CHECKING, final

from sqlalchemy import select
from sqlalchemy.orm import aliased

from domain_kernel.discovery.application.discovery_intent import DiscoveryIntent
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.mappers.discovery_run_mapper import (
    DiscoveryRunMapper,
)
from domain_kernel.discovery.infrastructure.persistence.repositories.sqlalchemy_extraction import (
    SqlAlchemyExtraction,
)
from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.discovery.infrastructure.persistence.rows.extraction_row import _ExtractionRow
from domain_kernel.reconciliation.domain.models import Alignment
from domain_kernel.reconciliation.infrastructure.rows.alignment_row import _AlignmentRow
from domain_kernel.reconciliation.infrastructure.sqlite_reconciliation import SQLiteReconciliation
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.diagnostics.issue_severity import IssueSeverity
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values
from domain_kernel.shared.infrastructure.persistence.mappers.operation_mapper import OperationMapper
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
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
            return DiscoveryRunLinks._matches(run=run, request=request, intent=value)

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
                    or (
                        run.schema_version == SchemaDiscoveryPolicy.SCHEMA_V23
                        and not DiscoveryRunLinks._matches(
                            run=run,
                            request=request,
                            intent=DiscoveryIntent.extraction(
                                revisions=(source,),
                                prompt=state.prompt,
                                schema_version=run.schema_version,
                                sources=None,
                            ),
                        )
                    )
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
            return (
                state.discovery_id is None
                and state.status
                not in (
                    RunStatus.NEEDS_REVIEW,
                    RunStatus.READY_TO_PREPARE,
                    RunStatus.PARTIALLY_FAILED,
                )
                and await DiscoveryRunLinks._current(session=session, run=run, sources=())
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
        return await DiscoveryRunLinks._alignment(session=session, run=run, intent=intent)

    @staticmethod
    async def _alignment(
        *, session: AsyncSession, run: DiscoveryRun, intent: ExtractionIntent
    ) -> bool:
        """Select the declared alignment by its exact run scope and draft."""
        state = run.snapshot
        if state.reconciliation_id is None or state.discovery_id is None:
            return False
        alignment = await session.get(
            _AlignmentRow,
            (
                state.scope.project_id.value,
                state.scope.model_id.value,
                state.reconciliation_id.value,
            ),
        )
        if alignment is None or alignment.draft_id != state.discovery_id.value:
            return False
        if run.schema_version != SchemaDiscoveryPolicy.SCHEMA_V23:
            return True
        selected = StoredRecords.decode(
            content=alignment.content,
            expected=Alignment,
            key=RecordKey(
                project_id=alignment.project_id,
                model_id=alignment.model_id,
                identifier=alignment.id,
                related_id=alignment.draft_id,
            ),
        )
        return await DiscoveryRunLinks._consolidated(
            session=session,
            run=run,
            intent=intent,
            alignment=selected,
        )

    @staticmethod
    async def _consolidated(
        *, session: AsyncSession, run: DiscoveryRun, intent: ExtractionIntent, alignment: Alignment
    ) -> bool:
        """Follow the exact paired operations from the initial frame through any repairs."""
        state = run.snapshot
        complete = state.status in (RunStatus.NEEDS_REVIEW, RunStatus.READY_TO_PREPARE)
        # A previous partial result stays visible while further source work is checkpointed.
        revisions = intent.source_revisions
        tasks = tuple(task for task in run.tasks if task.source in revisions)
        sources = tuple(task.draft_id for task in tasks if task.draft_id is not None)
        if (
            not sources
            or intent.id in sources
            or len(sources) != len(revisions)
            or tuple(task.source for task in tasks) != revisions
            or (complete and len(tasks) != len(run.tasks))
        ):
            return False
        requested = DiscoveryIntent.extraction(
            revisions=revisions,
            prompt=state.prompt,
            schema_version=run.schema_version,
            sources=sources,
        )
        previous: DiscoveryDraftId | None = None
        seen: set[str] = set()
        scope = state.scope.project_id.value, state.scope.model_id.value
        while True:
            key = DiscoveryIntent.consolidation_key(
                schema_version=run.schema_version, run_id=state.id, sources=sources, prior=previous
            )
            extract = await session.get(OperationRow, (*scope, "extract_proposals", key))
            align = await session.get(OperationRow, (*scope, "propose_alignment", key))
            if (
                extract is None
                or align is None
                or extract.result_id is None
                or align.result_id is None
            ):
                return False
            with catalog_values():
                result = OperationMapper.outcome(row=extract)
                link = OperationMapper.outcome(row=align)
            if (
                result.resource_kind != "discovery_draft"
                or link.resource_kind != "alignment"
                or result.resource_id in seen
                or not DiscoveryRunLinks._matches(run=run, request=extract, intent=requested)
                or (
                    result.resource_version is None
                    and not await DiscoveryRunLinks._legacy_pair(
                        session=session, run=run, sources=sources, extract=extract, align=align
                    )
                )
            ):
                return False
            if result.resource_id == intent.id.value:
                profile = alignment.reference_shortlist_profile
                matched = link.resource_id == alignment.id.value and DiscoveryRunLinks._matches(
                    run=run,
                    request=align,
                    intent=(result.resource_id, profile) if profile else result.resource_id,
                )
                return matched and await DiscoveryRunLinks._current(
                    session=session, run=run, sources=sources
                )
            seen.add(result.resource_id)
            previous = DiscoveryDraftId(value=result.resource_id)

    @staticmethod
    async def aligned(
        *, session: AsyncSession, scope: ModelScope, key: str
    ) -> tuple[OperationRow, OperationRow] | None:
        """Return the paired commitments without starting either operation."""
        identity = scope.project_id.value, scope.model_id.value
        align = await session.get(OperationRow, (*identity, "propose_alignment", key))
        if align is None or align.result_id is None:
            return None
        extract = await session.get(OperationRow, (*identity, "extract_proposals", key))
        if extract is None or extract.result_id is None:
            raise StoredRecords.mismatch(expected=Alignment, identifier=align.result_id)
        with catalog_values():
            result = OperationMapper.outcome(row=extract)
            link = OperationMapper.outcome(row=align)
        if result.resource_kind != "discovery_draft" or link.resource_kind != "alignment":
            raise StoredRecords.mismatch(expected=Alignment, identifier=align.result_id)
        return extract, align

    @staticmethod
    async def _intermediate(
        *, session: AsyncSession, run: DiscoveryRun, earlier: int, available: int
    ) -> bool:
        """Stream the actual alignments between two source counts without enumerating subsets."""
        state = run.snapshot
        extract, align, draft = OperationRow, aliased(OperationRow), _ExtractionRow
        candidates = await session.stream(
            select(extract.request_key, draft.intent)
            .join_from(
                extract,
                align,
                (align.project_id == extract.project_id)
                & (align.model_key == extract.model_key)
                & (align.request_key == extract.request_key)
                & (align.operation == "propose_alignment"),
            )
            .join_from(
                extract,
                draft,
                (draft.project_id == extract.project_id)
                & (draft.model_id == extract.model_key)
                & (draft.identity == extract.result_id),
            )
            .where(
                extract.project_id == state.scope.project_id.value,
                extract.model_key == state.scope.model_id.value,
                extract.operation == "extract_proposals",
                align.result_id.is_not(None),
            )
        )
        async for key, raw in candidates.yield_per(8):
            intent = StoredRecords.decode(content=raw, expected=ExtractionIntent)
            revisions = intent.source_revisions
            if intent.run_id != state.id or not earlier < len(revisions) < available:
                continue
            inputs = tuple(
                task.draft_id
                for task in run.tasks
                if task.source in revisions and task.draft_id is not None
            )
            if key == DiscoveryIntent.consolidation_key(
                schema_version=run.schema_version, run_id=state.id, sources=inputs, prior=None
            ):
                return True
        return False

    @staticmethod
    async def _current(
        *, session: AsyncSession, run: DiscoveryRun, sources: tuple[DiscoveryDraftId, ...]
    ) -> bool:
        """Allow at most one committed alignment waiting for its run checkpoint."""
        state = run.snapshot
        available = tuple(task.draft_id for task in run.tasks if task.draft_id is not None)
        if not available:
            return not sources

        def key(inputs: tuple[DiscoveryDraftId, ...], prior: DiscoveryDraftId | None, /) -> str:
            """Reconstruct the successor request in this run's source order."""
            return DiscoveryIntent.consolidation_key(
                schema_version=run.schema_version, run_id=state.id, sources=inputs, prior=prior
            )

        prior = state.discovery_id
        if available != sources:
            # Expansion starts with a fresh key. Check both the old repair chain
            # and any aligned intermediate subsets before examining the full set.
            if (
                prior is not None
                and await DiscoveryRunLinks.aligned(
                    session=session, scope=state.scope, key=key(sources, prior)
                )
                is not None
            ):
                return False
            if len(available) > len(sources) + 1 and await DiscoveryRunLinks._intermediate(
                session=session, run=run, earlier=len(sources), available=len(available)
            ):
                return False
            prior = None
        pending = await DiscoveryRunLinks.aligned(
            session=session, scope=state.scope, key=key(available, prior)
        )
        if pending is None:
            return True
        extract, align = pending
        result = OperationMapper.outcome(row=extract)
        successor = DiscoveryDraftId(value=result.resource_id)
        # A subsequent repair takes the prior draft ID from the saved checkpoint.
        # Its extraction proves that the successor had already been selected.
        following = await session.get(
            OperationRow,
            (
                state.scope.project_id.value,
                state.scope.model_id.value,
                "extract_proposals",
                key(available, successor),
            ),
        )
        interrupted = state.status in (
            RunStatus.EXTRACTING,
            RunStatus.RECONCILING,
            RunStatus.CANCELLED,
        )
        if result.resource_version is not None:
            return following is None and interrupted
        # A retry changes the status before choosing its saved alignment. The
        # original audit must still attest that pair through every interruption.
        return (
            following is None
            and (interrupted or DiscoveryRunLinks._busy_checkpoint(run=run))
            and await DiscoveryRunLinks._legacy_pair(
                session=session, run=run, sources=available, extract=extract, align=align
            )
        )

    @staticmethod
    def _busy_checkpoint(*, run: DiscoveryRun) -> bool:
        """Recognize the earlier writer's retryable failure after a busy checkpoint commit."""
        state = run.snapshot
        expected = (
            RunStatus.FAILED if state.reconciliation_id is None else RunStatus.PARTIALLY_FAILED
        )
        if state.status is not expected or not state.failures:
            return False
        failure = state.failures[-1]
        return (
            tuple(state.failures[:-1]) == tuple(task.failure for task in run.tasks if task.failure)
            and failure.source is None
            and failure.source_label == "schema"
            and failure.issue.path == ("schema",)
            and failure.severity is IssueSeverity.ERROR
            and failure.code == "database_busy"
            and failure.retryable
        )

    @staticmethod
    async def _legacy_pair(
        *,
        session: AsyncSession,
        run: DiscoveryRun,
        sources: tuple[DiscoveryDraftId, ...],
        extract: OperationRow,
        align: OperationRow,
    ) -> bool:
        """Check each historical pair in the repair chain, including the pending successor."""
        state = run.snapshot
        identifier = DiscoveryDraftId(value=OperationMapper.outcome(row=extract).resource_id)
        link = OperationMapper.outcome(row=align)
        selected = set(sources)
        revisions = tuple(task.source for task in run.tasks if task.draft_id in selected)
        requested = DiscoveryIntent.extraction(
            revisions=revisions,
            prompt=state.prompt,
            schema_version=run.schema_version,
            sources=sources,
        )
        if (
            identifier in selected
            or link.resource_version is not None
            or not DiscoveryRunLinks._matches(run=run, request=extract, intent=requested)
        ):
            return False
        try:
            draft = await SqlAlchemyExtraction(session=session).draft(
                scope=state.scope, identifier=identifier
            )
        except StaleStateError:
            return False
        alignment = await SQLiteReconciliation(session=session).for_draft(
            scope=state.scope, discovery_id=identifier
        )
        if alignment is None or alignment.id.value != link.resource_id:
            return False
        profile = alignment.reference_shortlist_profile
        return (
            draft.run_id == state.id
            and draft.context == state.context
            and draft.prompt == state.prompt
            and tuple(draft.source_revisions) == revisions
            and DiscoveryRunLinks._matches(
                run=run,
                request=align,
                intent=(identifier.value, profile) if profile else identifier.value,
            )
            and await DiscoveryRunLinks._audited_pair(
                session=session, draft=draft, alignment=alignment
            )
        )

    @staticmethod
    async def _audited_pair(
        *, session: AsyncSession, draft: DiscoveryDraft, alignment: Alignment
    ) -> bool:
        """Recover both payload digests from the original alignment transaction."""
        before, after = aliased(EffectRow), aliased(EffectRow)
        pairs = await session.execute(
            select(before.content_hash, after.content_hash)
            .select_from(AuditRow)
            .join(before, before.event == AuditRow.number)
            .join(after, after.event == AuditRow.number)
            .where(
                AuditRow.project_id == draft.scope.project_id.value,
                AuditRow.model_id == draft.scope.model_id.value,
                AuditRow.action == AuditAction.PROPOSE_ALIGNMENT.value,
                AuditRow.outcome == AuditOutcome.SUCCEEDED.value,
                before.group == "before",
                before.position == 0,
                before.kind == "DiscoveryDraftId",
                before.identity == draft.id.value,
                before.revision.is_(None),
                after.group == "after",
                after.position == 0,
                after.kind == "AlignmentId",
                after.identity == alignment.id.value,
                after.revision == alignment.version,
            )
            .limit(2)
        )
        return pairs.all() == [
            (
                Hashing.hash_json(value=RecordCodec.to_value(value=draft)).value,
                Hashing.hash_json(value=RecordCodec.to_value(value=alignment)).value,
            )
        ]

    @staticmethod
    def _matches(*, run: DiscoveryRun, request: OperationRow, intent: JsonValue) -> bool:
        """Reconstruct the original actor and inputs independently of the selected output."""
        invocation = Invocation.resolve(
            project_id=run.snapshot.scope.project_id,
            model_id=run.snapshot.scope.model_id,
            operation=request.operation,
            key=request.request_key,
            actor=run.actor,
            intent=intent,
        )
        return invocation.request_hash.value == request.request_hash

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
