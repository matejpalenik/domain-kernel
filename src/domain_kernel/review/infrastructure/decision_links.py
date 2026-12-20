"""Check review operations, cases, audit and receipts in one transaction snapshot."""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import batched
from typing import TYPE_CHECKING, final

from sqlalchemy import Nullable, select, tuple_
from sqlalchemy.orm import aliased

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.modeling.domain.snapshots import DecisionRecord
from domain_kernel.review.domain.decisions import RejectChanges
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.models import ReviewCase, ReviewReceipt
from domain_kernel.review.domain.scope import scope_digest
from domain_kernel.review.infrastructure.decision_audit import DecisionAudit
from domain_kernel.review.infrastructure.rows.case_version import _CaseVersion
from domain_kernel.review.infrastructure.rows.decision import _Decision
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values
from domain_kernel.shared.infrastructure.persistence.mappers.operation_mapper import OperationMapper
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.operation_row import OperationRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.review.infrastructure.decision_audit import DecisionEvent, DecisionKey


@dataclass(frozen=True, slots=True, kw_only=True)
class _Member:
    """A reserved case that acquired a decision under one parent operation."""

    parent: str
    parent_case: str
    event: str
    case: str
    version: int
    actor: str
    time: str
    revision: int


@final
class DecisionLinks:
    """Keep failures local to a case family on reads. Check every family before writes."""

    def __init__(self) -> None:
        """Accumulate the evidence for one model or a complete workspace."""
        self._errors: dict[DecisionKey, DatabaseCompatibilityError] = {}
        self._case_errors: dict[DecisionKey, DatabaseCompatibilityError] = {}
        self._expected: dict[DecisionKey, _Member] = {}
        self._members: dict[DecisionKey, _Member] = {}
        self._cases: dict[DecisionKey, str] = {}
        self._legacy: dict[DecisionKey, tuple[int, int]] = {}
        self._releases: dict[tuple[str, str, str, int], DecisionKey] = {}

    @classmethod
    async def load(
        cls, *, session: AsyncSession, project: str | None = None, model: str | None = None
    ) -> DecisionLinks:
        """Read each operation and decision once, including missing targets on either side."""
        audit = await DecisionAudit.load(session=session, project=project, model=model)
        links = cls()
        op = OperationRow
        commands = select(op).where(op.operation == "decide_review", op.result_id.is_not(None))
        before, after = _CaseVersion, aliased(_CaseVersion)
        rows = (
            select(_Decision, Nullable(before.content), Nullable(after.content))
            .outerjoin(
                before,
                (before.project_id == _Decision.project_id)
                & (before.model_id == _Decision.model_id)
                & (before.identity == _Decision.case_id)
                & (before.version == _Decision.version),
            )
            .outerjoin(
                after,
                (after.project_id == _Decision.project_id)
                & (after.model_id == _Decision.model_id)
                & (after.identity == _Decision.case_id)
                & (after.version == _Decision.version + 1),
            )
        )
        if project is not None:
            rows = rows.where(_Decision.project_id == project)
            commands = commands.where(op.project_id == project)
        if model is not None:
            rows = rows.where(_Decision.model_id == model)
            commands = commands.where(op.model_key == model)
        owners: dict[DecisionKey, OperationRow] = {}
        requests = await session.stream_scalars(commands)
        async for request in requests.yield_per(64):
            if request.result_id is None:
                continue
            key = request.project_id, request.model_key, request.result_id
            if key in owners:
                links._errors[key] = StoredRecords.mismatch(
                    expected=DecisionRecord, identifier=key[2]
                )
            owners[key] = request
        decisions = await session.stream(rows)
        async for row, inspected, successor in decisions.yield_per(8):
            key = row.project_id, row.model_id, row.id
            links._cases[key] = row.case_id
            try:
                with catalog_values():
                    links._check(
                        row=row,
                        before=inspected,
                        after=successor,
                        audit=audit,
                        owner=owners.pop(key, None),
                    )
            except DatabaseCompatibilityError as error:
                # The validation index must not retain traceback frames or row payloads.
                links._errors[key] = DatabaseCompatibilityError(inspection=error.inspection)
        await links._finish(
            session=session, audit=audit, owners=owners, project=project, model=model
        )
        return links

    async def _finish(
        self,
        *,
        session: AsyncSession,
        audit: DecisionAudit,
        owners: dict[DecisionKey, OperationRow],
        project: str | None,
        model: str | None,
    ) -> None:
        for key in owners.keys() | (audit.events.keys() - self._cases.keys()):
            self._errors[key] = StoredRecords.mismatch(expected=DecisionRecord, identifier=key[2])
        for key in audit.unbound:
            self._errors[key] = StoredRecords.mismatch(expected=DecisionRecord, identifier=key[2])
        if self._legacy:
            revisions = await audit.legacy_revisions(session=session, project=project, model=model)
            # If a decision has no event we cannot place it in the journal at all.
            unplaced = {(key[0], key[1]): key for key in self._errors if key not in audit.events}
            for key, (number, revision) in self._legacy.items():
                expected = unplaced.get((key[0], key[1]), revisions[number])
                if isinstance(expected, tuple):
                    self._errors[key] = self._errors[expected]
                elif expected != revision:
                    self._errors[key] = StoredRecords.mismatch(
                        expected=ReviewReceipt, identifier=key[2]
                    )
        await self._check_releases(session=session, audit=audit)
        self._check_members()
        self._expected.clear()
        self._members.clear()
        self._index_failures(audit=audit)

    def _index_failures(self, *, audit: DecisionAudit) -> None:
        """Find the affected case from either side of a reservation and release."""
        for key, error in self._errors.items():
            # A duplicate decision ID can connect two events to one surviving row.
            # Either primary effect may be the only trace of the other case.
            cases = set(audit.unbound.get(key, ()))
            if (identity := self._cases.get(key)) is not None:
                cases.add(identity)
            if (event := audit.events.get(key)) is not None:
                cases.update(
                    effect[0] for effect in (event.before, event.after) if effect is not None
                )
            for identity in cases:
                _ = self._case_errors.setdefault((key[0], key[1], identity), error)
        for (project, model, case, _), decision in self._releases.items():
            if (error := self._errors.get(decision)) is not None:
                _ = self._case_errors.setdefault((project, model, case), error)
        # A release has no child decision. The reservation still identifies its
        # parent even if the parent's decision row or receipt cannot be decoded.
        for (project, model, member, _), (parent, _) in audit.reservations.items():
            if (failure := self._case_errors.get((project, model, parent))) is not None:
                _ = self._case_errors.setdefault((project, model, member), failure)

    def _check(
        self,
        *,
        row: _Decision,
        before: bytes | None,
        after: bytes | None,
        audit: DecisionAudit,
        owner: OperationRow | None,
    ) -> None:
        key = row.project_id, row.model_id, row.id
        binding = RecordKey(
            project_id=row.project_id,
            model_id=row.model_id,
            identifier=row.id,
            version=row.version,
            related_id=row.case_id,
            peer=row.content,
        )
        decision = StoredRecords.decode(content=row.content, expected=DecisionRecord, key=binding)
        event = audit.events.get(key)
        if key in audit.unbound or event is None or not event.matches(decision=decision, row=row):
            raise StoredRecords.mismatch(
                expected=DecisionRecord, identifier=row.id, content=row.content
            )
        # The independently bound decision determines the revision step, even
        # when this case's own history or receipt must be refused.
        audit.decision_advance(event=event, decision=decision)
        receipt = StoredRecords.decode(content=row.receipt, expected=ReviewReceipt, key=binding)
        if before is None or after is None:
            raise StoredRecords.mismatch(
                expected=DecisionRecord, identifier=row.id, content=row.content
            )
        case = StoredRecords.decode(
            content=before,
            expected=ReviewCase,
            key=RecordKey(
                project_id=row.project_id,
                model_id=row.model_id,
                identifier=row.case_id,
                version=row.version,
            ),
        )
        parent = decision.group_decision_id
        if parent is not None:
            if owner is not None or case.grouped_by_case_id is None or event.row.parent_id is None:
                raise StoredRecords.mismatch(expected=DecisionRecord, identifier=row.id)
            reservation = audit.reservations.get(
                (row.project_id, row.model_id, row.case_id, row.version)
            )
            resolved = replace(
                case, grouped_by_case_id=None, status=CaseStatus.RESOLVED, version=case.version + 1
            )
            if (
                reservation
                != (case.grouped_by_case_id.value, Hashing.hash_bytes(content=before).value)
                or RecordCodec.encode(value=resolved) != after
            ):
                raise StoredRecords.mismatch(expected=DecisionRecord, identifier=row.id)
            self._members[key] = _Member(
                parent=parent.value,
                parent_case=case.grouped_by_case_id.value,
                event=event.row.parent_id,
                case=row.case_id,
                version=row.version,
                actor=decision.actor,
                time=event.row.recorded_at,
                revision=receipt.workspace_revision,
            )
            return
        self._expect_members(case=case, decision=decision, receipt=receipt, event=event)
        if (
            owner is None
            or case.grouped_by_case_id is not None
            or event.before != (row.case_id, row.version, Hashing.hash_bytes(content=before).value)
            or event.after
            != (row.case_id, row.version + 1, Hashing.hash_bytes(content=after).value)
            or tuple(audit.children.get(event.row.id, ()))
            != tuple(i.value for i in decision.member_decision_ids)
        ):
            raise StoredRecords.mismatch(
                expected=DecisionRecord, identifier=row.id, content=row.content
            )
        invocation = self._invocation(
            row=row, case=case, after=after, decision=decision, owner=owner
        )
        result = OperationMapper.outcome(row=owner)
        if (
            result.resource_kind != "decision"
            or invocation.request_hash.value != owner.request_hash
        ):
            raise StoredRecords.mismatch(
                expected=DecisionRecord, identifier=row.id, content=row.content
            )
        if result.resource_version is None:
            self._legacy[key] = event.row.number, receipt.workspace_revision
        elif result.resource_version != Hashing.hash_bytes(content=row.receipt).value:
            raise StoredRecords.mismatch(
                expected=ReviewReceipt, identifier=row.id, content=row.receipt
            )

    @staticmethod
    def _invocation(
        *,
        row: _Decision,
        case: ReviewCase,
        after: bytes,
        decision: DecisionRecord,
        owner: OperationRow,
    ) -> Invocation:
        """Recover the issued intent from its independently owned before and after rows."""
        successor = StoredRecords.decode(
            content=after,
            expected=ReviewCase,
            key=RecordKey(
                project_id=row.project_id,
                model_id=row.model_id,
                identifier=row.case_id,
                version=row.version + 1,
            ),
        )
        review = successor.review
        if decision.scope_digest != scope_digest(review):
            raise StoredRecords.mismatch(expected=DecisionRecord, identifier=row.id)
        if review is not None:
            if review.actor != decision.actor or review.decision_id != decision.id:
                raise StoredRecords.mismatch(expected=DecisionRecord, identifier=row.id)
            case = replace(case, inspection=review.inspection)
        return Invocation.resolve(
            project_id=decision.scope.project_id,
            model_id=decision.scope.model_id,
            actor=decision.actor,
            operation=owner.operation,
            key=owner.request_key,
            intent=RecordCodec.to_value(
                value=(case, decision.action, *(review.assessments if review else ()))
            ),
        )

    def _expect_members(
        self,
        *,
        case: ReviewCase,
        decision: DecisionRecord,
        receipt: ReviewReceipt,
        event: DecisionEvent,
    ) -> None:
        released = tuple(
            item.case_id
            for item in case.members
            if isinstance(decision.action, RejectChanges)
            and item.case_id not in case.generated_member_case_ids
        )
        selected = tuple(item for item in case.members if item.case_id not in released)
        if (
            decision.released_case_ids != released
            or decision.generated_member_case_ids != tuple(case.generated_member_case_ids)
            or len(decision.member_decision_ids) != len(selected)
        ):
            raise StoredRecords.mismatch(expected=DecisionRecord, identifier=decision.id.value)
        for item in case.members:
            if item.case_id in released:
                scope = case.scope.project_id.value, case.scope.model_id.value
                self._releases[(*scope, item.case_id.value, item.expected_version)] = (
                    *scope,
                    decision.id.value,
                )
        for identity, member in zip(decision.member_decision_ids, selected, strict=True):
            key = case.scope.project_id.value, case.scope.model_id.value, identity.value
            if key in self._expected:
                raise StoredRecords.mismatch(expected=DecisionRecord, identifier=identity.value)
            self._expected[key] = _Member(
                parent=decision.id.value,
                parent_case=case.id.value,
                event=event.row.id,
                case=member.case_id.value,
                version=member.expected_version,
                actor=decision.actor,
                time=event.row.recorded_at,
                revision=receipt.workspace_revision,
            )

    async def _check_releases(self, *, session: AsyncSession, audit: DecisionAudit) -> None:
        """Released cases have no decision of their own at the reserved version."""
        case = _CaseVersion
        for batch in batched(self._releases, 32, strict=False):
            versions = tuple(
                (project, model, identity, version + step)
                for project, model, identity, version in batch
                for step in (0, 1)
            )
            rows = await session.scalars(
                select(case).where(
                    tuple_(case.project_id, case.model_id, case.identity, case.version).in_(
                        versions
                    )
                )
            )
            data = {
                (row.project_id, row.model_id, row.identity, row.version): row.content
                for row in rows
            }
            for subject in batch:
                owner = self._releases[subject]
                project, model, identity, version = subject
                before = data.get(subject)
                after = data.get((project, model, identity, version + 1))
                if before is None or after is None:
                    self._errors[owner] = StoredRecords.mismatch(
                        expected=DecisionRecord, identifier=owner[2]
                    )
                    continue
                try:
                    reserved = StoredRecords.decode(
                        content=before,
                        expected=ReviewCase,
                        key=RecordKey(
                            project_id=project, model_id=model, identifier=identity, version=version
                        ),
                    )
                    released = replace(reserved, grouped_by_case_id=None, version=version + 1)
                    parent = self._cases[owner]
                    if (
                        reserved.grouped_by_case_id is None
                        or reserved.grouped_by_case_id.value != parent
                        or reserved.status is not CaseStatus.PENDING
                        or audit.reservations.get(subject)
                        != (parent, Hashing.hash_bytes(content=before).value)
                        or RecordCodec.encode(value=released) != after
                    ):
                        self._errors[owner] = StoredRecords.mismatch(
                            expected=DecisionRecord, identifier=owner[2]
                        )
                except (DatabaseCompatibilityError, TypeError, ValueError):
                    self._errors[owner] = StoredRecords.mismatch(
                        expected=DecisionRecord, identifier=owner[2]
                    )

    def _check_members(self) -> None:
        """Reject dangling links in either direction and propagate the failure to the family."""
        for key, expected in self._expected.items():
            parent = key[0], key[1], expected.parent
            _ = self._cases.setdefault(key, expected.case)
            actual = self._members.pop(key, None)
            if actual != expected:
                if actual is not None and actual.revision != expected.revision:
                    error = StoredRecords.mismatch(expected=ReviewReceipt, identifier=key[2])
                else:
                    error = StoredRecords.mismatch(expected=DecisionRecord, identifier=key[2])
                _ = self._errors.setdefault(key, error)
            if key in self._errors:
                _ = self._errors.setdefault(parent, self._errors[key])
        for key, member in self._members.items():
            error = StoredRecords.mismatch(expected=DecisionRecord, identifier=key[2])
            _ = self._errors.setdefault(key, error)
            _ = self._errors.setdefault((key[0], key[1], member.parent), error)
        for key, member in self._expected.items():
            if (error := self._errors.get((key[0], key[1], member.parent))) is not None:
                self._errors[key] = error

    def verify(self, *, case: str | None = None) -> None:
        """Refuse a broken selected history even if its query would return no rows."""
        if case is None:
            if self._errors:
                raise next(iter(self._errors.values()))
            return
        for (_, _, identity), error in self._case_errors.items():
            if identity == case:
                raise error
