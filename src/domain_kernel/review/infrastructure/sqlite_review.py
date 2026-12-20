"""Append-only model definition and review snapshots over a shared SQLite transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from sqlalchemy import (
    delete,
    select,
    update,
)

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.errors.definition_already_exists_error import (
    DefinitionAlreadyExistsError,
)
from domain_kernel.modeling.domain.errors.definition_not_found_error import DefinitionNotFoundError
from domain_kernel.review.application.ports import DefinitionRepository, ReviewRepository
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.models import DecisionRecord, ReviewCase, ReviewReceipt
from domain_kernel.review.infrastructure.decision_links import DecisionLinks
from domain_kernel.review.infrastructure.mappers.decision_record_mapper import DecisionRecordMapper
from domain_kernel.review.infrastructure.mappers.definition_revision_mapper import (
    DefinitionRevisionMapper,
)
from domain_kernel.review.infrastructure.mappers.review_case_mapper import ReviewCaseMapper
from domain_kernel.review.infrastructure.review_heads import ReviewHeads
from domain_kernel.review.infrastructure.review_pagination import ReviewPagination
from domain_kernel.review.infrastructure.rows.case_discovery import _CaseDiscovery
from domain_kernel.review.infrastructure.rows.case_head import _CaseHead
from domain_kernel.review.infrastructure.rows.case_version import _CaseVersion
from domain_kernel.review.infrastructure.rows.decision import _Decision
from domain_kernel.review.infrastructure.rows.definition_identity import _DefinitionIdentity
from domain_kernel.review.infrastructure.rows.definition_revision import _DefinitionRevision
from domain_kernel.review.infrastructure.rows.scoped import _Scoped
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.sql_insert import SqlInsert
from domain_kernel.shared.infrastructure.persistence.stored_records import (
    StoredRecords,
)

if TYPE_CHECKING:
    from sqlalchemy import Select
    from sqlalchemy.ext.asyncio import AsyncSession, AsyncSessionTransaction

    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
    from domain_kernel.review.domain.enums.case_kind import CaseKind
    from domain_kernel.review.domain.enums.case_status import CaseStatus
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
    from domain_kernel.shared.application.results.page import Page
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class SQLiteDefinitions(DefinitionRepository):
    """Reserve names and maintain the current pointer over immutable revisions."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the operation's session."""
        self._session = session

    @override
    async def reserve(self, *, definition: Definition) -> None:
        created = await self._session.scalar(
            SqlInsert.for_session(session=self._session, row=_DefinitionIdentity)
            .values(**DefinitionRevisionMapper.reservation_values(definition=definition))
            .on_conflict_do_nothing(
                index_elements=(
                    _DefinitionIdentity.project_id,
                    _DefinitionIdentity.model_id,
                    _DefinitionIdentity.name,
                ),
            )
            .returning(_DefinitionIdentity.id),
        )
        if created is None:
            raise DefinitionAlreadyExistsError

    @override
    async def release(self, *, definition: Definition) -> None:
        _ = await self._session.execute(
            delete(_DefinitionIdentity).where(
                *_Scoped.predicates(row=_DefinitionIdentity, scope=definition.scope),
                _DefinitionIdentity.id == definition.id.value,
                _DefinitionIdentity.current_revision == 0,
            )
        )

    @override
    async def append(self, *, definition: Definition) -> None:
        updated = await self._session.scalar(
            update(_DefinitionIdentity)
            .where(
                *_Scoped.predicates(row=_DefinitionIdentity, scope=definition.scope),
                _DefinitionIdentity.id == definition.id.value,
                _DefinitionIdentity.name == definition.name,
                _DefinitionIdentity.current_revision == definition.revision - 1,
            )
            .values(
                current_revision=definition.revision,
                status=definition.status.value,
            )
            .returning(_DefinitionIdentity.id)
        )
        if updated is None:
            raise StaleStateError
        self._session.add(DefinitionRevisionMapper.to_row(definition=definition))
        await self._session.flush()

    @override
    async def get(
        self,
        *,
        scope: ModelScope,
        name: str | None,
        definition_id: DefinitionId | None,
        revision: int | None,
    ) -> Definition:
        selector = (
            _DefinitionIdentity.name == name
            if definition_id is None
            else _DefinitionIdentity.id == definition_id.value
        )
        pair = (
            await self._session.execute(
                ReviewHeads.definitions().where(
                    *_Scoped.predicates(row=_DefinitionIdentity, scope=scope), selector
                )
            )
        ).one_or_none()
        if pair is None:
            raise DefinitionNotFoundError
        identity, latest = pair
        current = ReviewHeads.definition(identity, latest)
        if current is None:
            raise DefinitionNotFoundError
        if revision is None or revision == current.revision:
            return current
        content = await self._session.scalar(
            select(_DefinitionRevision.content).where(
                *_Scoped.predicates(row=_DefinitionRevision, scope=scope),
                _DefinitionRevision.identity == identity.id,
                _DefinitionRevision.revision == revision,
            )
        )
        if content is None:
            raise DefinitionNotFoundError
        return SQLiteDefinitions._definition(scope=scope, row=(identity.id, revision, content))

    @override
    async def list(
        self,
        *,
        scope: ModelScope,
        status: DefinitionStatus | None,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[Definition]:
        key = ReviewPagination.key(
            scope=scope, query=["definitions", status.value if status else None]
        )
        after = ReviewPagination.after(cursor=cursor, key=key, limit=limit)
        query = (
            self._current(scope=scope, status=status)
            .where(
                _DefinitionIdentity.name > after,
            )
            .order_by(_DefinitionIdentity.name)
            .limit(limit + 1)
        )
        rows = await self._session.execute(query)
        return ReviewPagination.page(
            rows=tuple((head.name, (head, row)) for head, row in rows),
            key=key,
            limit=limit,
            restore=SQLiteDefinitions._current_definition,
        )

    @override
    async def active(self, *, scope: ModelScope) -> tuple[Definition, ...]:
        rows = await self._session.execute(
            self._current(scope=scope, status=DefinitionStatus.APPROVED)
        )
        return tuple(self._current_definition((head, row)) for head, row in rows)

    @staticmethod
    def _current_definition(
        pair: tuple[_DefinitionIdentity, _DefinitionRevision | None], /
    ) -> Definition:
        value = ReviewHeads.definition(*pair)
        if value is None:
            raise DefinitionNotFoundError
        return value

    @staticmethod
    def _current(
        *, scope: ModelScope, status: DefinitionStatus | None
    ) -> Select[_DefinitionIdentity, _DefinitionRevision | None]:
        query = ReviewHeads.definitions().where(
            *_Scoped.predicates(row=_DefinitionIdentity, scope=scope),
            (_DefinitionIdentity.current_revision != 0) | _DefinitionRevision.identity.is_not(None),
        )
        if status is not None:
            query = query.where(_DefinitionIdentity.status == status.value)
        return query

    @override
    async def history(
        self,
        *,
        scope: ModelScope,
        definition_id: DefinitionId,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[Definition]:
        key = ReviewPagination.key(scope=scope, query=["definition-history", definition_id.value])
        after = int(ReviewPagination.after(cursor=cursor, key=key, limit=limit) or 0)
        result = await self._session.execute(
            select(_DefinitionRevision.revision, _DefinitionRevision.content)
            .where(
                *_Scoped.predicates(row=_DefinitionRevision, scope=scope),
                _DefinitionRevision.identity == definition_id.value,
                _DefinitionRevision.revision > after,
            )
            .order_by(_DefinitionRevision.revision)
            .limit(limit + 1)
        )
        return ReviewPagination.page(
            rows=tuple(
                (str(revision), (definition_id.value, revision, content))
                for revision, content in result
            ),
            key=key,
            limit=limit,
            restore=lambda row: SQLiteDefinitions._definition(scope=scope, row=row),
        )

    @staticmethod
    def _definition(*, scope: ModelScope, row: tuple[str, int, bytes]) -> Definition:
        """Restore the detached definition from a stored revision."""
        identity, version, content = row
        return StoredRecords.decode(
            content=content,
            expected=Definition,
            key=RecordKey(
                project_id=scope.project_id.value,
                model_id=scope.model_id.value,
                identifier=identity,
                version=version,
            ),
        )


@final
class SQLiteReviews(ReviewRepository):
    """Store immutable review case and decision versions inside the owning transaction."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the operation's session."""
        self._session = session
        self._audit: DecisionLinks | None = None
        self._audit_scope: tuple[AsyncSessionTransaction | None, ModelScope] | None = None

    @override
    async def add(self, *, case: ReviewCase) -> None:
        self._session.add(ReviewCaseMapper.head_row(case=case))
        await self._session.flush()
        if case.run_id is not None or case.reconciliation_id is not None:
            self._session.add(ReviewCaseMapper.discovery_row(case=case))
        await self._append(case=case)

    async def _append(self, *, case: ReviewCase) -> None:
        self._session.add(ReviewCaseMapper.version_row(case=case))
        await self._session.flush()

    @override
    async def save(self, *, case: ReviewCase, expected_version: int) -> None:
        updated = await self._session.scalar(
            update(_CaseHead)
            .where(
                *_Scoped.predicates(row=_CaseHead, scope=case.scope),
                _CaseHead.id == case.id.value,
                _CaseHead.version == expected_version,
            )
            .values(version=case.version, status=case.status.value)
            .returning(_CaseHead.id)
        )
        if updated is None:
            raise StaleStateError
        if case.run_id is not None and case.reconciliation_id is not None:
            _ = await self._session.execute(
                update(_CaseDiscovery)
                .where(
                    *_Scoped.predicates(row=_CaseDiscovery, scope=case.scope),
                    _CaseDiscovery.case_id == case.id.value,
                    _CaseDiscovery.run_id == case.run_id.value,
                )
                .values(alignment_id=case.reconciliation_id.value)
            )
        await self._append(case=case)

    @override
    async def get(
        self,
        *,
        scope: ModelScope,
        case_id: ReviewCaseId,
        version: int | None,
    ) -> ReviewCase:
        if version is None:
            pair = (
                await self._session.execute(
                    ReviewHeads.cases().where(
                        *_Scoped.predicates(row=_CaseHead, scope=scope),
                        _CaseHead.id == case_id.value,
                    )
                )
            ).one_or_none()
            if pair is None:
                raise InvalidDecisionError(message="Open an existing review case from this model")
            current = ReviewHeads.case(pair[0], pair[1], pair[2])
            if current.version > 1:
                await self._verify(scope=scope, case=current.id.value)
            return current
        content = await self._session.scalar(
            select(_CaseVersion).where(
                *_Scoped.predicates(row=_CaseVersion, scope=scope),
                _CaseVersion.identity == case_id.value,
                _CaseVersion.version == version,
            )
        )
        if content is None:
            raise InvalidDecisionError(message="Open an existing review case from this model")
        await self._verify(scope=scope, case=case_id.value)
        return SQLiteReviews._case(content)

    @override
    async def list(
        self,
        *,
        scope: ModelScope,
        kind: CaseKind | None,
        status: CaseStatus | None,
        limit: int,
        cursor: PageCursor | None,
        run_id: DiscoveryRunId | None = None,
        reconciliation_id: AlignmentId | None = None,
    ) -> Page[ReviewCase]:
        key = ReviewPagination.key(
            scope=scope,
            query=[
                "cases",
                kind.value if kind else None,
                status.value if status else None,
                run_id.value if run_id else None,
                reconciliation_id.value if reconciliation_id else None,
            ],
        )
        after = ReviewPagination.after(cursor=cursor, key=key, limit=limit)
        query = ReviewHeads.cases().where(
            *_Scoped.predicates(row=_CaseHead, scope=scope), _CaseHead.id > after
        )
        if kind is not None:
            query = query.where(_CaseHead.kind == kind.value)
        if status is not None:
            query = query.where(_CaseHead.status == status.value)
        if run_id is not None:
            query = query.where(_CaseDiscovery.run_id == run_id.value)
        if reconciliation_id is not None:
            query = query.where(_CaseDiscovery.alignment_id == reconciliation_id.value)
        rows = await self._session.execute(query.order_by(_CaseHead.id).limit(limit + 1))
        page = ReviewPagination.page(
            rows=tuple((head.id, (head, row, discovery)) for head, row, discovery in rows),
            key=key,
            limit=limit,
            restore=lambda pair: ReviewHeads.case(*pair),
        )
        for item in page.items:
            if item.version > 1:
                await self._verify(scope=scope, case=item.id.value)
        return page

    @override
    async def record(self, *, decision: DecisionRecord, receipt: ReviewReceipt) -> None:
        self._audit = None
        self._session.add(DecisionRecordMapper.to_row(decision=decision, receipt=receipt))
        await self._session.flush()

    @override
    async def receipt(self, *, scope: ModelScope, decision_id: DecisionId) -> ReviewReceipt:
        content = await self._session.scalar(
            select(_Decision).where(
                *_Scoped.predicates(row=_Decision, scope=scope),
                _Decision.id == decision_id.value,
            )
        )
        if content is None:
            raise InvalidDecisionError(
                message="The committed decision is unavailable in this model"
            )
        await self._verify(scope=scope, case=content.case_id)
        return StoredRecords.decode(
            content=content.receipt, expected=ReviewReceipt, key=SQLiteReviews._key(content)
        )

    @override
    async def history(
        self,
        *,
        scope: ModelScope,
        case_id: ReviewCaseId,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[DecisionRecord]:
        key = ReviewPagination.key(scope=scope, query=["review-history", case_id.value])
        after = int(ReviewPagination.after(cursor=cursor, key=key, limit=limit) or 0)
        rows = await self._session.execute(
            select(_Decision)
            .where(
                *_Scoped.predicates(row=_Decision, scope=scope),
                _Decision.case_id == case_id.value,
                _Decision.version > after,
            )
            .order_by(_Decision.version)
            .limit(limit + 1)
        )
        await self._verify(scope=scope, case=case_id.value)
        return ReviewPagination.page(
            rows=tuple((str(row.version), row) for row in rows.scalars()),
            key=key,
            limit=limit,
            restore=SQLiteReviews._decision,
        )

    async def _verify(self, *, scope: ModelScope, case: str) -> None:
        # Compilation reads many cases in one transaction. Never reuse a previous snapshot.
        binding = self._session.get_transaction(), scope
        if self._audit is None or self._audit_scope != binding:
            self._audit = await DecisionLinks.load(
                session=self._session, project=scope.project_id.value, model=scope.model_id.value
            )
            self._audit_scope = binding
        self._audit.verify(case=case)

    @staticmethod
    def _case(row: _CaseVersion, /) -> ReviewCase:
        """Restore the detached case from its exact version."""
        return StoredRecords.decode(
            content=row.content,
            expected=ReviewCase,
            key=RecordKey(
                project_id=row.project_id,
                model_id=row.model_id,
                identifier=row.identity,
                version=row.version,
            ),
        )

    @staticmethod
    def _key(row: _Decision, /) -> RecordKey:
        return RecordKey(
            project_id=row.project_id,
            model_id=row.model_id,
            identifier=row.id,
            version=row.version,
            related_id=row.case_id,
            peer=row.content,
        )

    @staticmethod
    def _decision(row: _Decision, /) -> DecisionRecord:
        """Restore the decision inspected at this exact case version."""
        return StoredRecords.decode(
            content=row.content, expected=DecisionRecord, key=SQLiteReviews._key(row)
        )
