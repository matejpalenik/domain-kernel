"""Persist scoped publication and release records in SQLite."""

from __future__ import annotations

from base64 import urlsafe_b64decode, urlsafe_b64encode
from typing import TYPE_CHECKING, final, override

from sqlalchemy import select

from domain_kernel.modeling.application.publication_ports import PublicationRepository
from domain_kernel.modeling.domain.publications import PreparedPublication
from domain_kernel.modeling.infrastructure.mappers.publication_mapper import PublicationMapper
from domain_kernel.modeling.infrastructure.mappers.published_bundle_mapper import (
    PublishedBundleMapper,
)
from domain_kernel.modeling.infrastructure.rows.bundle_row import _BundleRow
from domain_kernel.modeling.infrastructure.rows.publication_row import _PublicationRow
from domain_kernel.publication.domain.errors.publication_not_found_error import (
    PublicationNotFoundError,
)
from domain_kernel.publication.domain.errors.version_exists_error import VersionExistsError
from domain_kernel.shared.application.results.page import Page
from domain_kernel.shared.application.results.page_cursor import PageCursor
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.model_row import ModelRow
from domain_kernel.shared.infrastructure.persistence.sql_insert import SqlInsert
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import InstrumentedAttribute
    from sqlalchemy.sql import Select
    from sqlalchemy.sql.elements import ColumnElement

    from domain_kernel.bundles import DomainModelBundle
    from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


def _bundle_scope(*, scope: ModelScope) -> tuple[ColumnElement[bool], ...]:
    return (
        _BundleRow.project_id == scope.project_id.value,
        _BundleRow.model_id == scope.model_id.value,
    )


def _offset(*, cursor: PageCursor | None, key: str) -> int:
    if cursor is None:
        return 0
    try:
        query, position = urlsafe_b64decode(cursor.value).decode("ascii").split(",")
        if query == key and int(position) > 0:
            return int(position)
    except ValueError:
        pass
    raise ValueError("Use a cursor returned by this version query")


def _publication(row: _PublicationRow, /) -> PreparedPublication:
    return StoredRecords.decode(
        content=row.data,
        expected=PreparedPublication,
        key=RecordKey(
            project_id=row.project_id,
            model_id=row.model_id,
            identifier=row.id,
            related_id=row.candidate_id,
        ),
    )


@final
class SQLitePublications(PublicationRepository):
    """Retain preparations and versions in the caller's transaction."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the session shared with audit and idempotency."""
        self._session = session

    @override
    async def add_preparation(self, *, publication: PreparedPublication) -> None:
        self._session.add(PublicationMapper.to_row(publication=publication))
        await self._session.flush()

    @override
    async def preparation(
        self, *, scope: ModelScope, publication_id: PublicationId
    ) -> PreparedPublication:
        data = await self._session.scalar(
            select(_PublicationRow).where(
                _PublicationRow.project_id == scope.project_id.value,
                _PublicationRow.model_id == scope.model_id.value,
                _PublicationRow.id == publication_id.value,
            )
        )
        if data is None:
            raise PublicationNotFoundError
        return _publication(data)

    @override
    async def list_preparations(
        self,
        *,
        scope: ModelScope,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[PreparedPublication]:
        key = Hashing.hash_json(
            value=["preparations", scope.project_id.value, scope.model_id.value]
        ).value
        query = select(_PublicationRow.position, _PublicationRow).where(
            _PublicationRow.project_id == scope.project_id.value,
            _PublicationRow.model_id == scope.model_id.value,
        )
        return await self._list(
            query=query,
            position=_PublicationRow.position,
            limit=limit,
            cursor=cursor,
            key=key,
            restore=_publication,
        )

    @override
    async def add_bundle(self, *, bundle: DomainModelBundle) -> None:
        position = await self._session.scalar(
            SqlInsert.for_session(session=self._session, row=_BundleRow)
            .values(**PublishedBundleMapper.to_values(bundle=bundle))
            .on_conflict_do_nothing(
                index_elements=(_BundleRow.project_id, _BundleRow.model_id, _BundleRow.version),
            )
            .returning(_BundleRow.position),
        )
        if position is None:
            raise VersionExistsError

    @override
    async def bundle(self, *, scope: ModelScope, version: str) -> DomainModelBundle:
        data = await self._session.scalar(
            select(_BundleRow).where(
                *_bundle_scope(scope=scope),
                _BundleRow.version == version,
            )
        )
        if data is None:
            raise PublicationNotFoundError
        return PublishedBundleMapper.from_row(data)

    @override
    async def lock_model(self, *, scope: ModelScope, version: str | None = None) -> None:
        # Even the first publication has a parent. SQLite already holds BEGIN IMMEDIATE.
        parent = await self._session.scalar(
            select(ModelRow.revision)
            .where(
                ModelRow.project_id == scope.project_id.value, ModelRow.id == scope.model_id.value
            )
            .with_for_update(key_share=True)
        )
        if parent is None:
            raise StaleStateError(message="Reopen the inspected model before publication")
        if (
            version is not None
            and await self._session.scalar(
                select(_BundleRow.id).where(
                    *_bundle_scope(scope=scope), _BundleRow.version == version
                )
            )
            is not None
        ):
            raise VersionExistsError

    @override
    async def latest(self, *, scope: ModelScope) -> DomainModelBundle | None:
        data = await self._session.scalar(
            select(_BundleRow)
            .where(
                *_bundle_scope(scope=scope),
            )
            .order_by(_BundleRow.position.desc())
            .limit(1)
        )
        return None if data is None else PublishedBundleMapper.from_row(data)

    @override
    async def list_versions(
        self,
        *,
        scope: ModelScope,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[ModelVersion]:
        if type(limit) is not int or limit < 1:
            raise ValueError("Page limit must be a positive integer")
        key = Hashing.hash_json(
            value=["versions", scope.project_id.value, scope.model_id.value]
        ).value
        offset = _offset(cursor=cursor, key=key)
        result = await self._session.execute(
            select(_BundleRow.position, _BundleRow.version, _BundleRow.content_hash)
            .where(*_bundle_scope(scope=scope), _BundleRow.position > offset)
            .order_by(_BundleRow.position)
            .limit(limit + 1)
        )
        rows = result.all()
        following = None
        if len(rows) > limit:
            following = PageCursor(
                value=urlsafe_b64encode(f"{key},{rows[limit - 1][0]}".encode()).decode("ascii")
            )
        return Page(
            items=tuple(
                ModelVersion(scope=scope, version=label, content_hash=ContentHash(value=digest))
                for _, label, digest in rows[:limit]
            ),
            next_cursor=following,
        )

    async def _list[T, R](  # noqa: PLR0913 - Both tables share the same scoped pagination contract.
        self,
        *,
        query: Select[int, R],
        position: InstrumentedAttribute[int],
        limit: int,
        cursor: PageCursor | None,
        key: str,
        restore: Callable[[R], T],
    ) -> Page[T]:
        if type(limit) is not int or limit < 1:
            raise ValueError("Page limit must be a positive integer")
        start = _offset(cursor=cursor, key=key)
        result = await self._session.execute(
            query.where(position > start).order_by(position).limit(limit + 1),
        )
        rows = result.all()
        selected = rows[:limit]
        continuation = None
        if len(rows) > limit:
            value = urlsafe_b64encode(f"{key},{selected[-1][0]}".encode()).decode("ascii")
            continuation = PageCursor(value=value)
        return Page(items=tuple(restore(row) for _, row in selected), next_cursor=continuation)
