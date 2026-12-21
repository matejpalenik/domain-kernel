"""Bind completed preparation and publication requests to their recorded authority."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Nullable, exists, select

from domain_kernel.modeling.application.publication_intent import preparation_intent, release_intent
from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
from domain_kernel.modeling.domain.snapshot_integrity import prepared_release
from domain_kernel.modeling.domain.snapshots import PreparedPublication
from domain_kernel.modeling.infrastructure.rows.bundle_row import _BundleRow
from domain_kernel.modeling.infrastructure.rows.publication_row import _PublicationRow
from domain_kernel.publication.domain.authority import PublicationAuthorization
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.mappers.operation_mapper import OperationMapper
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def verify_preparations(*, session: AsyncSession) -> None:
    """Recover the original actor from the audit of the exact ready or blocked result."""
    events = await session.stream(
        select(
            AuditRow.project_id,
            AuditRow.model_id,
            EffectRow.identity,
            AuditRow.actor,
            AuditRow.outcome,
            EffectRow.content_hash,
        )
        .join(EffectRow, EffectRow.event == AuditRow.number)
        .where(
            AuditRow.action == AuditAction.PREPARE_PUBLICATION.value,
            EffectRow.group == "after",
            EffectRow.kind == "PublicationId",
            EffectRow.position == 0,
            EffectRow.revision.is_(None),
        )
    )
    authors = {
        (project, model, identity): (actor, outcome, digest)
        async for project, model, identity, actor, outcome, digest in events
    }
    op, row = OperationRow, _PublicationRow
    links = await session.stream(
        select(op, Nullable(row))
        .outerjoin(
            row,
            (row.project_id == op.project_id)
            & (row.model_id == op.model_key)
            & (row.id == op.result_id),
        )
        .where(op.operation == "prepare_publication", op.result_id.is_not(None))
    )
    async for request, stored in links.yield_per(8):
        completion = OperationMapper.outcome(row=request)
        if (
            stored is None
            or completion.resource_kind != "publication"
            or completion.resource_version is not None
        ):
            raise StoredRecords.mismatch(expected=PreparedPublication, identifier=request.result_id)
        event = authors.pop((stored.project_id, stored.model_id, stored.id), None)
        if event is None:
            raise StoredRecords.mismatch(expected=PreparedPublication, identifier=stored.id)
        actor, outcome, digest = event
        prepared = StoredRecords.decode(content=stored.data, expected=PreparedPublication)
        invocation = Invocation.resolve(
            project_id=prepared.scope.project_id,
            model_id=prepared.scope.model_id,
            actor=actor,
            operation=request.operation,
            key=request.request_key,
            intent=preparation_intent(
                scope=prepared.scope, validator=prepared.validation.validator_fingerprint
            ),
        )
        expected = AuditOutcome.SUCCEEDED if prepared.ready else AuditOutcome.BLOCKED
        if (
            invocation.request_hash.value != request.request_hash
            or outcome != expected.value
            or Hashing.hash_bytes(content=stored.data).value != digest
        ):
            raise StoredRecords.mismatch(
                expected=PreparedPublication, identifier=stored.id, content=stored.data
            )
    if authors:
        raise StoredRecords.mismatch(
            expected=PreparedPublication, identifier=next(iter(authors))[2]
        )


async def verify_releases(*, session: AsyncSession) -> None:
    """A committed release identifies its approved publication and caller."""
    op, row = OperationRow, _BundleRow
    target = (
        (row.project_id == op.project_id)
        & (row.model_id == op.model_key)
        & (row.id == op.result_id)
    )
    missing = await session.scalar(
        select(row.id).where(~exists().where(op.operation == "publish", target)).limit(1)
    )
    if missing is not None:
        raise StoredRecords.mismatch(expected=DomainModelBundle, identifier=missing)
    links = await session.stream(
        select(op, Nullable(row))
        .outerjoin(row, target)
        .where(op.operation == "publish", op.result_id.is_not(None))
    )
    async for request, stored in links.yield_per(8):
        completion = OperationMapper.outcome(row=request)
        if (
            stored is None
            or completion.resource_kind != "bundle"
            or completion.resource_version != stored.version
        ):
            raise StoredRecords.mismatch(expected=DomainModelBundle, identifier=request.result_id)
        bundle = StoredRecords.decode(content=stored.data, expected=DomainModelBundle)
        data = await session.scalar(
            select(_PublicationRow.data).where(
                _PublicationRow.project_id == stored.project_id,
                _PublicationRow.model_id == stored.model_id,
                _PublicationRow.id == stored.publication_id,
            )
        )
        if data is None:
            raise StoredRecords.mismatch(
                expected=PreparedPublication, identifier=stored.publication_id
            )
        inspected = StoredRecords.decode(content=data, expected=PreparedPublication)
        if not inspected.ready or prepared_release(inspected) != bundle.publication:
            raise StoredRecords.mismatch(expected=DomainModelBundle, identifier=stored.id)
        assertion = bundle.approval.host_assertion
        grant = (
            None
            if assertion is None
            else PublicationAuthorization(
                actor=bundle.approval.actor,
                scope=bundle.scope,
                version=bundle.version,
                id=assertion.id,
                revision=assertion.revision,
                expires_at=assertion.expires_at,
                policy_revision=inspected.policy_revision,
                preparation_hash=bundle.preparation_hash,
            )
        )
        invocation = Invocation.resolve(
            project_id=bundle.scope.project_id,
            model_id=bundle.scope.model_id,
            actor=bundle.approval.actor,
            operation=request.operation,
            key=request.request_key,
            intent=release_intent(
                publication=inspected,
                approval=grant,
                version=bundle.version,
                reason=bundle.approval.reason,
            ),
        )
        if invocation.request_hash.value != request.request_hash:
            raise StoredRecords.mismatch(
                expected=DomainModelBundle, identifier=stored.id, content=stored.data
            )
