"""Check the relational results of guarded workspace operations."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import TYPE_CHECKING, final

from sqlalchemy import Nullable, exists, func, select

from domain_kernel.modeling.domain.snapshots import DecisionRecord
from domain_kernel.review.domain.models import ReviewCase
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
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords
from domain_kernel.sources.domain.models import IngestedSource, OriginalWriteIntent
from domain_kernel.sources.infrastructure.rows.copy_intent_row import _CopyIntentRow
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow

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
                    _ = OperationMapper.outcome(
                        kind=row.result_kind, identity=row.result_id, version=row.result_version
                    )
        await OutcomeLinks._proposals(session)
        await OutcomeLinks._decisions(session)
        await OutcomeLinks._ingestions(session)
        await OutcomeLinks._copies(session)

    @staticmethod
    async def _proposals(session: AsyncSession, /) -> None:
        op, case = OperationRow, _CaseVersion
        # A manual proposal always creates a fresh case and pins version one.
        missing = ~exists().where(
            case.project_id == op.project_id,
            case.model_id == op.model_key,
            case.identity == op.result_id,
            case.version == 1,
        )
        invalid = await session.scalar(
            select(op.result_id)
            .where(
                op.operation == "propose_change",
                op.result_id.is_not(None),
                missing
                | (op.result_kind != "review_case")
                | op.result_version.is_distinct_from("1"),
            )
            .limit(1)
        )
        if invalid is None:
            invalid = await session.scalar(
                select(op.result_id)
                .where(op.operation == "propose_change", op.result_id.is_not(None))
                .group_by(op.project_id, op.model_key, op.result_id)
                .having(func.count() > 1)
                .limit(1)
            )
        if invalid is not None:
            raise StoredRecords.mismatch(expected=ReviewCase, identifier=invalid)

    @staticmethod
    async def _ingestions(session: AsyncSession, /) -> None:
        op, result = OperationRow, _IngestionRow
        # A folder item and a direct request can legitimately share one result.
        # Each committed capture must still have at least one durable owner.
        operation = op.operation.in_(("ingest_source", "ingest_source_revision"))
        target = (op.project_id == result.project_id) & (op.result_id == result.identity)
        missing = await session.scalar(
            select(result.identity)
            .where(~exists().where(operation, target, op.result_kind == "source_ingestion"))
            .limit(1)
        )
        if missing is None:
            missing = await session.scalar(
                select(op.result_id)
                .where(
                    operation,
                    op.result_id.is_not(None),
                    (op.result_kind != "source_ingestion") | ~exists().where(target),
                )
                .limit(1)
            )
        if missing is not None:
            raise StoredRecords.mismatch(expected=IngestedSource, identifier=missing)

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
        copies = await session.stream_scalars(select(_CopyIntentRow))
        async for row in copies.yield_per(8):
            intent = StoredRecords.decode(content=row.data, expected=OriginalWriteIntent)
            identity = intent.audit_id.value
            destination = hashlib.sha256(RecordCodec.encode(value=intent.artifact)).digest()
            if destinations.get(identity) != destination:
                raise StoredRecords.mismatch(
                    expected=OriginalWriteIntent, identifier=row.identity, content=row.data
                )
            linked.add(identity)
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
            if outcome is None or inspected is None or request.result_kind != "decision":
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
