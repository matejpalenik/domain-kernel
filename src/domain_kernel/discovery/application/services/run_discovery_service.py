"""Coordinate checkpointed discovery without retaining transactions through inference."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, final, override
from uuid import uuid4

from pydantic import TypeAdapter

from domain_kernel.discovery.application.codecs.structured_output import StructuredOutput
from domain_kernel.discovery.application.commands.extract_captured_proposals_command import (
    ExtractCapturedProposalsCommand,
)
from domain_kernel.discovery.application.discovery_intent import DiscoveryIntent
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.factories.prompts import Prompts
from domain_kernel.discovery.application.protocols.extraction_transaction import (
    ExtractionTransaction,
)
from domain_kernel.discovery.application.protocols.run_discovery import RunDiscovery
from domain_kernel.discovery.application.requests.extraction_request import ExtractionRequest
from domain_kernel.discovery.application.state.worker import _Worker
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.value_objects.discovery_failure import DiscoveryFailure
from domain_kernel.discovery.domain.value_objects.discovery_progress import DiscoveryProgress
from domain_kernel.discovery.domain.value_objects.schema_discovery_options import (
    SchemaDiscoveryOptions,
)
from domain_kernel.discovery.domain.value_objects.source_checkpoint import SourceCheckpoint
from domain_kernel.review.application.ports import ReviewTransaction
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.shared.application.idempotency.idempotency_conflict_error import (
    IdempotencyConflictError,
)
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease_renewal import LeaseRenewal
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.audit_record import AuditRecord
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.domain.value_objects.audit_resource import AuditResource
from domain_kernel.shared.errors.database_schema_error import DatabaseSchemaError
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.audit_id import AuditId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.sources.domain.models import SourceRevision

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Coroutine

    from domain_kernel.discovery.application.commands.continue_discovery_command import (
        ContinueDiscoveryCommand,
    )
    from domain_kernel.discovery.application.commands.resume_discovery_command import (
        ResumeDiscoveryCommand,
    )
    from domain_kernel.discovery.application.commands.start_discovery_command import (
        StartDiscoveryCommand,
    )
    from domain_kernel.discovery.application.protocols.alignment_operation import AlignmentOperation
    from domain_kernel.discovery.application.protocols.discovery_transaction import (
        DiscoveryTransaction,
    )
    from domain_kernel.discovery.application.protocols.extract_proposals import ExtractProposals
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
    from domain_kernel.reconciliation.domain.models import Alignment
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.json_value import JsonValue


_IN_FLIGHT = frozenset({RunStatus.INGESTING, RunStatus.EXTRACTING, RunStatus.RECONCILING})
_RECOVERABLE = frozenset({RunStatus.PARTIALLY_FAILED, RunStatus.FAILED, RunStatus.CANCELLED})
_HEARTBEAT_SECONDS = 20


@final
class RunDiscoveryService(RunDiscovery):
    """Run independently recoverable source tasks under one immutable run identity."""

    def __init__(
        self,
        *,
        scope: ModelScope,
        resources: UnitOfWorkFactory[DiscoveryTransaction],
        extraction: ExtractProposals | None,
        align: AlignmentOperation,
    ) -> None:
        """Bind the original client's capabilities and workspace scope."""
        self._scope = scope
        self._resources = resources
        self._extraction = extraction
        self._align = align

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[DiscoveryTransaction]:
        """Open a short write transaction over the run capabilities."""
        async with self._resources() as transaction, transaction.begin():
            yield transaction

    @override
    async def discover(self, *, command: StartDiscoveryCommand) -> DiscoveryResult:
        """Register discovery intent before performing any inference or review preparation."""
        actor = command.actor
        context = command.context
        sources = command.sources
        additional_instructions = command.additional_instructions
        prompt_override = command.prompt_override
        idempotency_key = command.idempotency_key
        on_progress = command.on_progress
        schema_options = command.schema_options

        if self._extraction is None:
            raise MissingCapabilityError(
                message="Configure a model gateway to discover source meanings."
            )

        revisions = SequenceValidation.snapshot_sequence(
            items=sources, item_type=SourceRevision, field="Source revisions"
        )
        if not revisions or len(set(revisions)) != len(revisions):
            raise ValueError("Select distinct exact ingested source revisions.")

        if any(item.project_id != self._scope.project_id for item in revisions):
            raise ScopeMismatchError

        schema_options = SchemaDiscoveryOptions() if schema_options is None else schema_options
        RuntimeTypeValidation.require_exact(
            value=schema_options, expected=SchemaDiscoveryOptions, field="Schema options"
        )
        if any(item.revision not in revisions for item in schema_options.source_context):
            raise ValueError("Supply source context only for selected revisions.")

        self._extraction.require_discovery()
        schema = StructuredOutput.response_schema()
        prompt = Prompts.capture_prompt(
            additional_instructions=additional_instructions,
            prompt_override=prompt_override,
            schema_json=schema,
            schema_options=schema_options,
        )
        intent = DiscoveryIntent.current(revisions=revisions, prompt=prompt)
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="discover",
            actor=actor,
            key=idempotency_key,
            intent=intent,
        )
        run = await self._register(
            request=request,
            intent=intent,
            new=DiscoveryRun(
                snapshot=DiscoveryResult(
                    id=DiscoveryRunId(value=uuid4().hex),
                    scope=self._scope,
                    version=1,
                    status=RunStatus.INGESTING,
                    failures=(),
                    discovery_id=None,
                    reconciliation_id=None,
                    context=context,
                    prompt=prompt,
                ),
                actor=actor,
                schema_json=schema,
                tasks=tuple(SourceCheckpoint(source=item) for item in revisions),
                workflow_profile=self._extraction.workflow_profile,
                schema_version=SchemaDiscoveryPolicy.SCHEMA_V23,
            ),
        )
        if run.snapshot.status in _IN_FLIGHT:
            return await self._advance(run=run, on_progress=on_progress)

        return run.snapshot

    async def _register(
        self, *, request: Invocation, intent: tuple[JsonValue, ...], new: DiscoveryRun
    ) -> DiscoveryRun:
        """Persist the run and its idempotency outcome before attempting inference."""
        async with self._transaction() as transaction:
            owner = uuid4().hex

            try:
                claim = await transaction.operations.claim(invocation=request, owner=owner)
            except IdempotencyConflictError:
                for coverage in ("parent_only", "focused"):
                    original = Invocation.resolve(
                        project_id=request.project_id,
                        model_id=request.model_id,
                        operation=request.operation,
                        actor=request.actor,
                        key=request.idempotency_key,
                        intent=DiscoveryIntent.v23_requested(intent=intent, coverage=coverage),
                    )

                    try:
                        replay = await transaction.operations.claim(
                            invocation=original, owner=owner
                        )
                    except IdempotencyConflictError:
                        continue

                    if isinstance(replay, OperationOutcome):
                        restored = await self._restore_outcome(
                            transaction=transaction, outcome=replay
                        )
                        if restored.schema_version == SchemaDiscoveryPolicy.SCHEMA_V23:
                            return restored
                    break

                raise

            if isinstance(claim, OperationOutcome):
                return await self._restore_outcome(transaction=transaction, outcome=claim)

            await transaction.discovery_runs.add(run=new)
            await self._audit(
                transaction=transaction, run=new, actor=new.actor, action=AuditAction.DISCOVER
            )
            await transaction.operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="discovery_run", resource_id=new.snapshot.id.value
                ),
            )

            return new

    @override
    async def continue_discovery(self, *, command: ContinueDiscoveryCommand) -> DiscoveryResult:
        """Open a linked run over the persisted deferred spans of a completed draft."""
        actor = command.actor
        run_id = command.run_id
        context = command.context
        idempotency_key = command.idempotency_key

        RuntimeTypeValidation.require_exact(
            value=run_id, expected=DiscoveryRunId, field="Parent discovery run ID"
        )
        parent, tasks = await self._continuation_source(run_id=run_id)
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="continue_discovery",
            actor=actor,
            key=idempotency_key,
            intent=run_id.value,
        )
        captured = replace(
            parent.snapshot.context,
            approved_definitions=context.approved_definitions,
            workspace_revision=context.workspace_revision,
        )
        new = DiscoveryRun(
            snapshot=DiscoveryResult(
                id=DiscoveryRunId(value=uuid4().hex),
                scope=self._scope,
                version=1,
                status=RunStatus.INGESTING,
                failures=(),
                discovery_id=None,
                reconciliation_id=None,
                context=captured,
                prompt=parent.snapshot.prompt,
                parent_run_id=run_id,
            ),
            actor=actor,
            schema_json=parent.schema_json,
            tasks=tasks,
            workflow_profile=parent.workflow_profile,
            schema_version=parent.schema_version,
        )
        run = await self._register_continuation(request=request, parent=parent, new=new)

        return (
            await self._advance(run=run, on_progress=None)
            if run.snapshot.status in _IN_FLIGHT
            else run.snapshot
        )

    async def _continuation_source(
        self, *, run_id: DiscoveryRunId
    ) -> tuple[DiscoveryRun, tuple[SourceCheckpoint, ...]]:
        """Select the original run's unresolved sources and deferred omission windows."""
        if self._extraction is None:
            raise MissingCapabilityError(
                message="Configure the original discovery gateway to continue omissions."
            )

        async with self._transaction() as transaction:
            parent = await transaction.discovery_runs.get(scope=self._scope, run_id=run_id)
            if parent.workflow_profile != self._extraction.workflow_profile:
                raise StaleStateError(
                    message="Continue with the original discovery workflow and provider profile."
                )

            if not isinstance(transaction, ExtractionTransaction):
                raise MissingCapabilityError(message="Configure durable extraction persistence.")

            selected: list[SourceCheckpoint] = []
            pending = False
            if parent.schema_version != SchemaDiscoveryPolicy.SCHEMA_V23:
                raise StaleStateError(message="Start a new discovery run with the current SDK.")

            for task in parent.tasks:
                if task.draft_id is None:
                    selected.append(SourceCheckpoint(source=task.source))
                    continue

                draft = await transaction.extraction.draft(
                    identifier=task.draft_id, scope=self._scope
                )
                if any(manifest.has_deferred for manifest in draft.coverage):
                    selected.append(SourceCheckpoint(source=task.source))
                    pending = True
                else:
                    selected.append(task)

        if not pending:
            raise StaleStateError(
                message="Select a reviewable discovery draft with deferred omission work."
            )

        return parent, tuple(selected)

    async def _register_continuation(
        self, *, request: Invocation, parent: DiscoveryRun, new: DiscoveryRun
    ) -> DiscoveryRun:
        # Coalesce all callers for one immutable parent version while preserving caller attribution.
        """Reserve the linked run and retain its exact parent identity."""
        chain = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="link_discovery_continuation",
            actor=parent.actor,
            key=parent.snapshot.id.value,
            intent=parent.snapshot.id.value,
        )

        async with self._transaction() as transaction:
            claim = await transaction.operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                return await self._restore_outcome(transaction=transaction, outcome=claim)

            linkage = await transaction.operations.claim(invocation=chain, owner=uuid4().hex)
            if isinstance(linkage, OperationOutcome):
                run = await self._restore_outcome(transaction=transaction, outcome=linkage)
            else:
                run = new
                await transaction.discovery_runs.add(run=run)
                await self._audit(
                    transaction=transaction,
                    run=run,
                    actor=request.actor,
                    action=AuditAction.RESUME_DISCOVERY,
                )
                await transaction.operations.complete(
                    invocation=chain,
                    lease=linkage,
                    outcome=OperationOutcome(
                        resource_kind="discovery_run", resource_id=run.snapshot.id.value
                    ),
                )

            await transaction.operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="discovery_run", resource_id=run.snapshot.id.value
                ),
            )

            return run

    @override
    async def resume(self, *, command: ResumeDiscoveryCommand) -> DiscoveryResult:
        """Recover the stored request, using its original prompt and source checkpoints."""
        actor = command.actor
        run_id = command.run_id
        idempotency_key = command.idempotency_key
        on_progress = command.on_progress

        RuntimeTypeValidation.require_exact(
            value=run_id, expected=DiscoveryRunId, field="Discovery run ID"
        )
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="resume_discovery",
            actor=actor,
            key=idempotency_key,
            intent=run_id.value,
        )

        async with self._transaction() as transaction:
            claim = await transaction.operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                current = await self._restore_outcome(transaction=transaction, outcome=claim)
            else:
                current = await transaction.discovery_runs.get(scope=self._scope, run_id=run_id)
                if current.snapshot.status not in _RECOVERABLE | _IN_FLIGHT:
                    raise StaleStateError(message="Resume a run with unfinished discovery work.")

                _ = self._resume_gateway(run=current)
                await self._audit(
                    transaction=transaction,
                    run=current,
                    actor=actor,
                    action=AuditAction.RESUME_DISCOVERY,
                )
                await transaction.operations.complete(
                    invocation=request,
                    lease=claim,
                    outcome=OperationOutcome(
                        resource_kind="discovery_run",
                        resource_id=run_id.value,
                        resource_version=str(current.snapshot.version),
                    ),
                )

        if isinstance(claim, OperationOutcome) and (
            current.snapshot.status not in _IN_FLIGHT
            and claim.resource_version != str(current.snapshot.version)
        ):
            return current.snapshot

        return await self._advance(run=current, on_progress=on_progress)

    async def _restore_outcome(
        self,
        *,
        transaction: DiscoveryTransaction,
        outcome: OperationOutcome,
    ) -> DiscoveryRun:
        """Reload the run identified by the stored idempotency outcome."""
        if outcome.resource_kind != "discovery_run":
            raise StaleStateError(message="Inspect the stored discovery request.")

        return await transaction.discovery_runs.get(
            scope=self._scope, run_id=DiscoveryRunId(value=outcome.resource_id)
        )

    async def _audit(
        self,
        *,
        transaction: DiscoveryTransaction,
        run: DiscoveryRun,
        actor: str,
        action: AuditAction,
    ) -> None:
        """Append the attributed discovery event in the caller's transaction."""
        await transaction.audit.append(
            record=AuditRecord(
                id=AuditId(value=uuid4().hex),
                project_id=self._scope.project_id,
                model_id=self._scope.model_id,
                action=action,
                outcome=AuditOutcome.STARTED,
                actor=actor,
                recorded_at=datetime.now(tz=UTC),
                reason="Capture the exact discovery run and its prompt.",
                before=(),
                after=(
                    AuditResource(
                        resource_id=run.snapshot.id,
                        revision=run.snapshot.version,
                        content_hash=Hashing.hash_json(value=RecordCodec.to_value(value=run)),
                    ),
                ),
            )
        )

    def _resume_gateway(self, *, run: DiscoveryRun) -> ExtractProposals:
        """Refuse a different profile before recording a resume or advancing a saved request."""
        if self._extraction is None:
            raise MissingCapabilityError(message="Configure a model gateway to resume discovery.")
        if run.workflow_profile != self._extraction.workflow_profile:
            raise StaleStateError(
                message="Resume with the original discovery workflow and provider profile."
            )
        return self._extraction

    async def _advance(
        self, *, run: DiscoveryRun, on_progress: ProgressCallback | None
    ) -> DiscoveryResult:
        """Claim the run and advance only unfinished work under the current lease."""
        extraction = self._resume_gateway(run=run)
        identity = run.snapshot.id
        invocation = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="advance_discovery",
            actor=run.actor,
            key=identity.value,
            intent=identity.value,
        )

        async with self._transaction() as transaction:
            lease = await transaction.operations.claim(invocation=invocation, owner=uuid4().hex)
            if isinstance(lease, OperationOutcome):
                return (
                    await self._restore_outcome(transaction=transaction, outcome=lease)
                ).snapshot

            current = await transaction.discovery_runs.get(scope=self._scope, run_id=identity)
            if current.schema_version != SchemaDiscoveryPolicy.SCHEMA_V23:
                await transaction.operations.release(invocation=invocation, lease=lease)
                raise StaleStateError(message="Start a new discovery run with the current SDK.")

            if current.snapshot.status in (RunStatus.NEEDS_REVIEW, RunStatus.READY_TO_PREPARE):
                await transaction.operations.release(invocation=invocation, lease=lease)
                return current.snapshot

        worker = _Worker(invocation=invocation, lease=lease, run=current, progress=on_progress)

        try:
            if current.snapshot.status in (RunStatus.CANCELLED, RunStatus.EXTRACTING) and any(
                task.draft_id is None for task in current.tasks
            ):
                # A later source may become available on this attempt. First
                # checkpoint any alignment already committed for the old subset.
                pending = await self._consolidate(
                    worker=worker, extraction=extraction, recover_only=True
                )
                if pending is not None:
                    await self._checkpoint(
                        worker=worker, status=RunStatus.RECONCILING, consolidated=pending[0]
                    )
            for task in current.tasks:
                if task.draft_id is None:
                    await self._run_task(worker=worker, task=task, extraction=extraction)

            await self._review_checkpoint(worker=worker, extraction=extraction)
        except asyncio.CancelledError:
            with suppress(StaleStateError):
                await self._checkpoint(worker=worker, status=RunStatus.CANCELLED, report=False)

            raise
        finally:
            with suppress(StaleStateError):
                async with self._transaction() as transaction:
                    await transaction.operations.release(invocation=invocation, lease=worker.lease)

        return worker.run.snapshot

    async def _review_checkpoint(self, *, worker: _Worker, extraction: ExtractProposals) -> None:
        """Keep persistence failures outside the discovery outcome."""
        try:
            result = await self._consolidate(worker=worker, extraction=extraction)
        except DatabaseSchemaError:
            raise
        except DomainKernelError as error:
            await self._checkpoint(
                worker=worker,
                status=(
                    RunStatus.PARTIALLY_FAILED
                    if worker.run.snapshot.reconciliation_id
                    else RunStatus.FAILED
                ),
                modeling_error=error,
            )
            return

        if result is not None:
            # A failed checkpoint leaves the previous pair in flight. Its
            # transaction error must not become an automated review failure.
            alignment, errors = result
            await self._checkpoint(
                worker=worker,
                status=RunStatus.PARTIALLY_FAILED if errors else RunStatus.RECONCILING,
                consolidated=alignment,
                modeling_errors=errors,
            )

        if worker.run.snapshot.status is not RunStatus.PARTIALLY_FAILED:
            await self._finish(worker=worker)

    async def _run_task(
        self,
        *,
        worker: _Worker,
        task: SourceCheckpoint,
        extraction: ExtractProposals,
    ) -> None:
        """Extract one incomplete source and save its exact result before consolidation."""
        run = worker.run
        snapshot = run.snapshot
        key = DiscoveryIntent.source_key(run_id=snapshot.id, source=task.source)
        draft_id = task.draft_id
        if draft_id is None:
            await self._checkpoint(worker=worker, status=RunStatus.EXTRACTING)

            try:
                draft = await self._wait(
                    worker=worker,
                    work=extraction.extract_captured(
                        command=ExtractCapturedProposalsCommand(
                            actor=run.actor,
                            idempotency_key=key,
                            request=ExtractionRequest(
                                context=snapshot.context,
                                revisions=(task.source,),
                                prompt=snapshot.prompt,
                                schema=run.schema_json,
                                callback=None,
                                run_id=snapshot.id,
                                ancestry=await self._ancestry(
                                    parent=snapshot.parent_run_id, source=task.source
                                ),
                                schema_version=run.schema_version,
                            ),
                        ),
                    ),
                )
            except DatabaseSchemaError:
                raise
            except DomainKernelError as error:
                await self._fail_task(worker=worker, task=task, error=error)
                return

            draft_id = draft.id
            task = replace(task, draft_id=draft_id, failure=None)

        await self._checkpoint(worker=worker, status=RunStatus.RECONCILING, task=task)

    async def _consolidate(
        self, *, worker: _Worker, extraction: ExtractProposals, recover_only: bool = False
    ) -> tuple[Alignment, tuple[DomainKernelError, ...]] | None:
        """Recover or prepare the exact pair before checkpointing its review state."""
        run = worker.run
        snapshot = run.snapshot
        identities = tuple(task.draft_id for task in run.tasks if task.draft_id is not None)
        if not identities:
            return None

        revisions = tuple(task.source for task in run.tasks if task.draft_id is not None)
        prior = None

        async with self._transaction() as transaction:
            if not isinstance(transaction, ExtractionTransaction):
                raise MissingCapabilityError(message="Reopen the captured source observations.")

            drafts = tuple(
                [
                    await transaction.extraction.draft(identifier=identity, scope=self._scope)
                    for identity in identities
                ]
            )
            coverage_deferred = any(
                coverage.has_deferred for draft in drafts for coverage in draft.coverage
            )
            if snapshot.discovery_id is not None:
                saved = await transaction.extraction.draft(
                    identifier=snapshot.discovery_id, scope=self._scope
                )
                if tuple(saved.source_revisions) == revisions:
                    # An interrupted repair can lose the transient failure summary.
                    # Its immutable draft still identifies the unfinished checks.
                    if not self._integration_failures(
                        draft=saved, coverage_deferred=coverage_deferred
                    ):
                        # Alignment and the pair checkpoint already committed. Only
                        # the terminal status remains to be recorded.
                        return None
                    prior = saved

            key = DiscoveryIntent.consolidation_key(
                schema_version=run.schema_version,
                run_id=snapshot.id,
                sources=identities,
                prior=prior.id if prior is not None else None,
            )
            if recover_only and not await transaction.discovery_runs.aligned(
                scope=self._scope, key=key
            ):
                return None

        await self._checkpoint(worker=worker, status=RunStatus.EXTRACTING)
        draft = await self._wait(
            worker=worker,
            work=extraction.extract_captured(
                command=ExtractCapturedProposalsCommand(
                    actor=run.actor,
                    idempotency_key=key,
                    request=ExtractionRequest(
                        context=snapshot.context,
                        revisions=revisions,
                        prompt=snapshot.prompt,
                        schema=run.schema_json,
                        callback=None,
                        run_id=snapshot.id,
                        schema_version=run.schema_version,
                        schema_sources=drafts,
                        schema_prior=prior,
                    ),
                ),
            ),
        )
        alignment = await self._wait(
            worker=worker,
            work=self._align(actor=run.actor, discovery_id=draft.id, idempotency_key=key),
        )
        return alignment, self._integration_failures(
            draft=draft, coverage_deferred=coverage_deferred
        )

    @staticmethod
    def _integration_failures(
        *, draft: DiscoveryDraft, coverage_deferred: bool
    ) -> tuple[DomainKernelError, ...]:
        """Summarize the retained scope and coverage failures for the run."""
        errors: list[DomainKernelError] = []
        receipt = TypeAdapter(dict[str, object]).validate_json(draft.schema_review_receipt or "{}")
        if receipt.get("post_admission_pending"):
            errors.append(
                InferenceError(
                    message="The admitted draft has deferred competency-question checks.",
                    retryable=True,
                )
            )

        if receipt.get("mapping_pending"):
            errors.append(
                InferenceError(
                    message="The admitted draft has deferred reference mapping.", retryable=True
                )
            )

        if coverage_deferred:
            errors.append(
                InferenceError(
                    message="Continue deferred passage coverage before marking the draft complete.",
                    retryable=True,
                )
            )

        return tuple(errors)

    async def _ancestry(
        self, *, parent: DiscoveryRunId | None, source: SourceRevision
    ) -> tuple[DiscoveryDraft, ...]:
        """Load the exact earlier drafts needed to resume one source's deferred work."""
        if parent is None:
            return ()

        result: list[DiscoveryDraft] = []
        seen: set[DiscoveryRunId] = set()

        async with self._transaction() as transaction:
            if not isinstance(transaction, ExtractionTransaction):
                raise MissingCapabilityError(message="Configure durable extraction persistence.")

            while parent is not None:
                if parent in seen:
                    raise StaleStateError(message="Inspect the discovery continuation chain.")

                seen.add(parent)
                run = await transaction.discovery_runs.get(scope=self._scope, run_id=parent)
                task = next((task for task in run.tasks if task.source == source), None)
                if task is None or task.draft_id is None:
                    raise StaleStateError(
                        message="Reopen the exact parent draft for the continued source."
                    )

                result.append(
                    await transaction.extraction.draft(identifier=task.draft_id, scope=self._scope)
                )
                parent = run.snapshot.parent_run_id

        return tuple(result)

    async def _fail_task(
        self, *, worker: _Worker, task: SourceCheckpoint, error: DomainKernelError
    ) -> None:
        """Save the sanitized source failure in the current run checkpoint."""
        issue = error.issue if isinstance(error, InferenceError) else None
        if issue is None:
            issue = Issue(
                code=error.code, message=str(error), path=("sources", task.source.source_id.value)
            )

        failure = DiscoveryFailure(
            source_label=task.source.source_id.value,
            source=task.source,
            issue=issue,
            retryable=error.retryable,
        )
        await self._checkpoint(
            worker=worker,
            status=worker.run.snapshot.status,
            task=replace(task, failure=failure),
        )

    async def _checkpoint(  # noqa: PLR0913 - The workflow pins the request and checkpoint explicitly.
        self,
        *,
        worker: _Worker,
        status: RunStatus,
        task: SourceCheckpoint | None = None,
        report: bool = True,
        consolidated: Alignment | None = None,
        modeling_error: DomainKernelError | None = None,
        modeling_errors: tuple[DomainKernelError, ...] = (),
    ) -> None:
        """Renew the lease and save the next run version before reporting progress."""
        current = worker.run
        updated = current.advance(status=status, task=task)
        if consolidated is not None:
            updated = replace(
                updated,
                snapshot=replace(
                    updated.snapshot,
                    discovery_id=consolidated.discovery_id,
                    reconciliation_id=consolidated.id,
                ),
            )

        errors = (*modeling_errors, *((modeling_error,) if modeling_error is not None else ()))
        for error in errors:
            failure = DiscoveryFailure(
                source_label="schema",
                source=None,
                issue=Issue(code=error.code, message=str(error), path=("schema",)),
                retryable=error.retryable,
            )
            updated = replace(
                updated,
                snapshot=replace(updated.snapshot, failures=(*updated.snapshot.failures, failure)),
            )

        async with self._transaction() as transaction:
            lease = await transaction.operations.renew(
                invocation=worker.invocation, lease=worker.lease
            )
            await transaction.discovery_runs.save(
                run=updated, expected_version=current.snapshot.version
            )

        worker.lease = lease
        worker.run = updated
        if report and worker.progress is not None:
            worker.progress(
                DiscoveryProgress(
                    scope=self._scope,
                    run_id=updated.snapshot.id,
                    stage=status,
                    completed=sum(item.draft_id is not None for item in updated.tasks),
                    total=len(updated.tasks),
                )
            )

    async def _wait[T](self, *, worker: _Worker, work: Coroutine[object, object, T]) -> T:
        """Await work outside the transaction while renewing the run lease."""

        async def renew() -> None:
            """Renew the current lease in a short transaction before it expires."""
            async with self._transaction() as transaction:
                updated = await transaction.operations.renew(
                    invocation=worker.invocation, lease=worker.lease
                )

            worker.lease = updated

        return await LeaseRenewal.run(work=work, renew=renew, interval=_HEARTBEAT_SECONDS)

    async def _finish(self, *, worker: _Worker) -> None:
        """Derive the terminal discovery status and save the last checkpoint."""
        run = worker.run
        if run.snapshot.failures:
            status = (
                RunStatus.PARTIALLY_FAILED
                if run.snapshot.reconciliation_id is not None
                or any(item.alignment_id is not None for item in run.tasks)
                else RunStatus.FAILED
            )
        else:
            status = await self._review_status(run_id=run.snapshot.id)

        await self._checkpoint(worker=worker, status=status)

    async def _review_status(self, *, run_id: DiscoveryRunId) -> RunStatus:
        """Inspect pending review cases to distinguish reviewable and ready runs."""
        async with self._transaction() as transaction:
            if not isinstance(transaction, ReviewTransaction):
                return RunStatus.NEEDS_REVIEW

            page = await transaction.reviews.list(
                scope=self._scope,
                kind=None,
                status=CaseStatus.PENDING,
                limit=1,
                cursor=None,
                run_id=run_id,
            )
            return RunStatus.NEEDS_REVIEW if page.items else RunStatus.READY_TO_PREPARE
