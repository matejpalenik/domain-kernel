"""Check the relational results of guarded workspace operations."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import TYPE_CHECKING, final

from sqlalchemy import NotNullable, Nullable, exists, select

from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.discovery.infrastructure.persistence.run_links import DiscoveryRunLinks
from domain_kernel.modeling.domain.snapshots import DecisionRecord
from domain_kernel.review.application.proposal_intent import proposal_intent
from domain_kernel.review.domain.models import ReviewCase
from domain_kernel.review.infrastructure.decision_audit import DecisionAudit
from domain_kernel.review.infrastructure.rows.case_version import _CaseVersion
from domain_kernel.review.infrastructure.rows.decision import _Decision
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease import Lease
from domain_kernel.shared.application.idempotency.operation_validation import OperationValidation
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values
from domain_kernel.shared.infrastructure.persistence.mappers.operation_mapper import OperationMapper
from domain_kernel.shared.infrastructure.persistence.publication_links import (
    verify_preparations,
    verify_releases,
)
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords
from domain_kernel.sources.application.capture_identity import (
    capture_version,
    copy_event,
    copy_subject,
)
from domain_kernel.sources.application.payload_intent import payload_intent
from domain_kernel.sources.domain.models import (
    FileOrigin,
    IngestedSource,
    OriginalWriteIntent,
    Source,
)
from domain_kernel.sources.domain.parsed import ParsedSourceOrigin
from domain_kernel.sources.infrastructure.rows.copy_intent_row import _CopyIntentRow
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow
from domain_kernel.sources.infrastructure.rows.source_row import _SourceRow

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


@final
class OutcomeLinks:
    """Verify recoverable outcome identities within the reserved snapshot."""

    @staticmethod
    async def verify(*, session: AsyncSession) -> None:
        """Check invocation metadata and the owners of retained replay records."""
        requests = await session.stream_scalars(select(OperationRow))
        async for row in requests.yield_per(64):
            with catalog_values():
                OperationValidation.require_nonblank(value=row.request_key, field="Request key")
                OperationValidation.require_nonblank(value=row.operation, field="Operation")
                _ = ContentHash(value=row.request_hash)
                if (
                    row.lease_token is not None
                    and row.lease_owner is not None
                    and row.expires_at is not None
                ):
                    _ = Lease(
                        token=row.lease_token,
                        owner=row.lease_owner,
                        expires_at=datetime.fromisoformat(row.expires_at),
                    )
                if row.result_kind is not None and row.result_id is not None:
                    _ = OperationMapper.outcome(row=row)
        await OutcomeLinks._discovery(session)
        await OutcomeLinks._proposals(session)
        await OutcomeLinks._decisions(session)
        await OutcomeLinks._ingestions(session)
        await OutcomeLinks._copies(session)
        await verify_preparations(session=session)
        await verify_releases(session=session)

    @staticmethod
    async def _discovery(session: AsyncSession, /) -> None:
        # Continuation creates a run and a parent linkage in one transaction.
        # A later resume can reference the same run but cannot replace its owner.
        op, run = OperationRow, _DiscoveryRow
        creation = op.operation.in_(("discover", "link_discovery_continuation"))
        reference = op.operation.in_(("continue_discovery", "resume_discovery"))
        target = (
            (op.project_id == run.project_id)
            & (op.model_key == run.model_id)
            & (op.result_id == run.id)
        )
        correct_kind = op.result_kind.in_(OperationMapper.stored_kinds(kind="discovery_run"))
        missing = await session.scalar(
            select(op.result_id)
            .where(
                creation | reference,
                op.result_id.is_not(None),
                ~correct_kind | ~exists().where(target),
            )
            .limit(1)
        )
        if missing is not None:
            raise StoredRecords.mismatch(expected=DiscoveryRun, identifier=missing)
        runs = await session.stream_scalars(select(run))
        async for record in runs.yield_per(8):
            _ = await DiscoveryRunLinks.checked(session=session, row=record)

    @staticmethod
    async def _authors(
        *, session: AsyncSession, action: AuditAction, kind: str
    ) -> dict[tuple[str, str, str], str]:
        # Creation records carry the original actor, even when the person who
        # recorded a statement differs from the caller who ingested it.
        rows = await session.stream(
            select(AuditRow.project_id, AuditRow.model_id, EffectRow.identity, AuditRow.actor)
            .join(EffectRow, EffectRow.event == AuditRow.number)
            .where(
                AuditRow.action == action.value,
                AuditRow.outcome == AuditOutcome.SUCCEEDED.value,
                EffectRow.group == "after",
                EffectRow.kind == kind,
                EffectRow.revision == 1,
            )
        )
        return {
            (project, model or "", subject): actor async for project, model, subject, actor in rows
        }

    @staticmethod
    async def _proposals(session: AsyncSession, /) -> None:
        op, case = OperationRow, _CaseVersion
        # The original actor and version one suffice to recover the request.
        authors = await OutcomeLinks._authors(
            session=session, action=AuditAction.PROPOSE_CHANGE, kind="ReviewCaseId"
        )
        links = await session.stream(
            select(op, Nullable(case))
            .outerjoin(
                case,
                (case.project_id == op.project_id)
                & (case.model_id == op.model_key)
                & (case.identity == op.result_id)
                & (case.version == 1),
            )
            .where(op.operation == "propose_change", op.result_id.is_not(None))
        )
        async for request, outcome in links.yield_per(8):
            result = OperationMapper.outcome(row=request)
            if (
                outcome is None
                or result.resource_kind != "review_case"
                or result.resource_version != "1"
            ):
                raise StoredRecords.mismatch(expected=ReviewCase, identifier=request.result_id)
            actor = authors.pop((request.project_id, request.model_key, outcome.identity), None)
            if actor is None:
                raise StoredRecords.mismatch(expected=ReviewCase, identifier=outcome.identity)
            original = StoredRecords.decode(content=outcome.content, expected=ReviewCase)
            with catalog_values():
                invocation = Invocation.resolve(
                    project_id=original.scope.project_id,
                    model_id=original.scope.model_id,
                    actor=actor,
                    operation=request.operation,
                    key=request.request_key,
                    intent=proposal_intent(case=original),
                )
            if invocation.request_hash.value != request.request_hash:
                raise StoredRecords.mismatch(
                    expected=ReviewCase, identifier=outcome.identity, content=outcome.content
                )

    @staticmethod
    async def _ingestions(session: AsyncSession, /) -> None:
        op, result = OperationRow, _IngestionRow
        # A folder item and a direct request can legitimately share one result.
        # Each committed capture must still have at least one durable owner.
        operation = op.operation.in_(("ingest_source", "ingest_source_revision"))
        target = (op.project_id == result.project_id) & (op.result_id == result.identity)
        correct_kind = op.result_kind.in_(OperationMapper.stored_kinds(kind="source_ingestion"))
        # The operation key indexes requests, not results. Subtract the completed
        # owners once instead of searching a project's operations for each receipt.
        owners = select(op.project_id, NotNullable(op.result_id)).where(
            operation, correct_kind, op.result_id.is_not(None)
        )
        receipts = select(result.project_id, result.identity)
        unowned = (await session.execute(receipts.except_(owners).limit(1))).first()
        if unowned is not None:
            raise StoredRecords.mismatch(expected=IngestedSource, identifier=unowned[1])
        missing = await session.scalar(
            select(op.result_id)
            .where(
                operation,
                op.result_id.is_not(None),
                ~correct_kind | ~exists().where(target),
            )
            .limit(1)
        )
        if missing is not None:
            raise StoredRecords.mismatch(expected=IngestedSource, identifier=missing)
        await OutcomeLinks._check_captures(session)

    @staticmethod
    async def _check_captures(session: AsyncSession, /) -> None:
        # Only the initial capture has a unique source creation event. File
        # descriptors and subsequent revision requests require the caller's retry.
        authors = await OutcomeLinks._authors(
            session=session, action=AuditAction.INGEST_SOURCE, kind="SourceId"
        )
        op, result, source = OperationRow, _IngestionRow, _SourceRow
        pairs = await session.stream(
            select(op, result, Nullable(source))
            .join(result, (result.identity == op.result_id) & (result.project_id == op.project_id))
            .outerjoin(
                source,
                (source.identity == result.source_id) & (source.project_id == result.project_id),
            )
            .where(op.operation.in_(("ingest_source", "ingest_source_revision")))
        )
        async for request, row, identity in pairs.yield_per(8):
            version = OperationMapper.outcome(row=request).resource_version
            if version is not None and version != capture_version(
                receipt=row.data, profile=row.profile_data
            ):
                raise StoredRecords.mismatch(
                    expected=IngestedSource, identifier=row.identity, content=row.data
                )
            if request.operation != "ingest_source" or row.profile_data is not None:
                continue
            capture = StoredRecords.decode(content=row.data, expected=IngestedSource)
            origin = capture.revision.origin
            if isinstance(origin, FileOrigin):
                continue
            actor = authors.get((request.project_id, request.model_key, row.source_id))
            if identity is None or actor is None:
                raise StoredRecords.mismatch(expected=IngestedSource, identifier=row.identity)
            subject = StoredRecords.decode(content=identity.data, expected=Source)
            invocation = Invocation.resolve(
                project_id=subject.project_id,
                model_id=None,
                actor=actor,
                operation=request.operation,
                key=request.request_key,
                intent=payload_intent(
                    kind="normalized" if isinstance(origin, ParsedSourceOrigin) else "statement",
                    names=(subject.name, subject.display_name),
                    digest=row.revision_id,
                    source_id=None,
                ),
            )
            if invocation.request_hash.value != request.request_hash:
                raise StoredRecords.mismatch(
                    expected=IngestedSource, identifier=row.identity, content=row.data
                )

    @staticmethod
    async def _copies(session: AsyncSession, /) -> None:
        # Ingestion journals an intended artifact before I/O, with no prior
        # resource. Standalone copies instead identify their source in "before".
        starts = await session.stream(
            select(AuditRow.id, EffectRow.identity)
            .join(EffectRow, EffectRow.event == AuditRow.number)
            .where(
                AuditRow.action == AuditAction.COPY_SOURCE_ORIGINAL.value,
                AuditRow.outcome == AuditOutcome.STARTED.value,
                EffectRow.group == "intent",
            )
        )
        destinations = {
            identity: hashlib.sha256(data.encode()).digest() async for identity, data in starts
        }
        if (
            not destinations
            and (await session.scalar(select(_CopyIntentRow.identity).limit(1))) is None
        ):
            return
        linked: set[str] = set()
        reservations: dict[str, tuple[str, list[str]]] = {}
        copies = await session.stream_scalars(select(_CopyIntentRow))
        async for row in copies.yield_per(8):
            intent = StoredRecords.decode(content=row.data, expected=OriginalWriteIntent)
            identity = intent.audit_id.value
            destination = hashlib.sha256(RecordCodec.encode(value=intent.artifact)).digest()
            if destinations.get(identity) != destination:
                raise StoredRecords.mismatch(
                    expected=OriginalWriteIntent, identifier=row.identity, content=row.data
                )
            if identity.startswith("copy-1-"):
                subject = copy_subject(
                    source=intent.source,
                    result=intent.ingestion,
                    profile=intent.profile,
                    artifact=intent.artifact,
                )
                previous, keys = reservations.setdefault(identity, (subject, []))
                if previous != subject:
                    raise StoredRecords.mismatch(
                        expected=OriginalWriteIntent, identifier=row.identity, content=row.data
                    )
                keys.append(row.identity)
            linked.add(identity)
        for event, (subject, keys) in reservations.items():
            if event != copy_event(subject=subject, keys=keys).value:
                raise StoredRecords.mismatch(expected=OriginalWriteIntent, identifier=event)
        standalone = await session.stream_scalars(
            select(AuditRow.id)
            .join(EffectRow, EffectRow.event == AuditRow.number)
            .where(
                EffectRow.group == "before",
                AuditRow.action == AuditAction.COPY_SOURCE_ORIGINAL.value,
            )
        )
        async for identity in standalone:
            linked.add(identity)
        for identity in destinations.keys() - linked:
            raise StoredRecords.mismatch(expected=OriginalWriteIntent, identifier=identity)

    @staticmethod
    async def _decisions(session: AsyncSession, /) -> None:
        operation, decision, case = OperationRow, _Decision, _CaseVersion
        # A coordinated decision has one operation but a separate audit effect for each member.
        audit = await DecisionAudit.load(session=session)
        decisions = await session.stream_scalars(select(decision))
        async for row in decisions.yield_per(8):
            audit.check(row=row)
        links = await session.stream(
            select(operation, Nullable(decision), Nullable(case))
            .outerjoin(
                decision,
                (decision.project_id == operation.project_id)
                & (decision.model_id == operation.model_key)
                & (decision.id == operation.result_id),
            )
            .outerjoin(
                case,
                (case.project_id == decision.project_id)
                & (case.model_id == decision.model_id)
                & (case.identity == decision.case_id)
                & (case.version == decision.version),
            )
            .where(operation.operation == "decide_review", operation.result_id.is_not(None))
        )
        async for request, outcome, inspected in links.yield_per(8):
            if (
                outcome is None
                or inspected is None
                or OperationMapper.outcome(row=request).resource_kind != "decision"
            ):
                raise StoredRecords.mismatch(expected=DecisionRecord, identifier=request.result_id)
            # Rebuild the original request from the immutable *inspected* case.
            record = StoredRecords.decode(content=outcome.content, expected=DecisionRecord)
            original = StoredRecords.decode(content=inspected.content, expected=ReviewCase)
            invocation = Invocation.resolve(
                project_id=record.scope.project_id,
                model_id=record.scope.model_id,
                actor=record.actor,
                operation=request.operation,
                key=request.request_key,
                intent=RecordCodec.to_value(value=(original, record.action)),
            )
            if invocation.request_hash.value != request.request_hash:
                raise StoredRecords.mismatch(
                    expected=DecisionRecord, identifier=outcome.id, content=outcome.content
                )
