"""Discovery sql alchemy discovery runs."""

from __future__ import annotations

from base64 import urlsafe_b64decode, urlsafe_b64encode
from typing import TYPE_CHECKING, final, override

from sqlalchemy import select, update

from domain_kernel.discovery.application.protocols.discovery_runs import DiscoveryRuns
from domain_kernel.discovery.infrastructure.persistence.mappers.discovery_run_mapper import (
    DiscoveryRunMapper,
)
from domain_kernel.discovery.infrastructure.persistence.rows.discovery_row import _DiscoveryRow
from domain_kernel.discovery.infrastructure.persistence.run_links import DiscoveryRunLinks
from domain_kernel.shared.application.results.page import Page
from domain_kernel.shared.application.results.page_cursor import PageCursor
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.sql.elements import ColumnElement

    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
    from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


_MAX_PAGE_SIZE = 100


@final
class SqlAlchemyDiscoveryRuns(DiscoveryRuns):
    """Persist captured run state with an exact workspace boundary."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Use the session owned by the caller's operation."""
        self._session = session

    @override
    async def add(self, *, run: DiscoveryRun) -> None:
        """Persist the initial discovery run snapshot in the caller's transaction."""
        self._session.add(DiscoveryRunMapper.to_row(run=run))
        await self._session.flush()

    @override
    async def get(self, *, scope: ModelScope, run_id: DiscoveryRunId) -> DiscoveryRun:
        """Load the exact run identified by its model scope and run ID."""
        row = await self._session.get(
            _DiscoveryRow, (scope.project_id.value, scope.model_id.value, run_id.value)
        )
        if row is None:
            raise StaleStateError(message="Open a discovery run from this model.")

        return await DiscoveryRunLinks.checked(session=self._session, row=row)

    @override
    async def guard(self, *, scope: ModelScope, run_id: DiscoveryRunId, version: int) -> None:
        """Lock the head on PostgreSQL. SQLite already holds the writer reservation."""
        stored = await self._session.scalar(
            select(_DiscoveryRow.version)
            .where(*SqlAlchemyDiscoveryRuns._scope(scope=scope), _DiscoveryRow.id == run_id.value)
            .with_for_update()
        )
        if stored != version:
            raise StaleStateError(message="Inspect the latest discovery outcome.")

    @override
    async def aligned(self, *, scope: ModelScope, key: str) -> bool:
        """Check an interrupted consolidation before retrying unfinished sources."""
        return (
            await DiscoveryRunLinks.aligned(session=self._session, scope=scope, key=key) is not None
        )

    @override
    async def save(self, *, run: DiscoveryRun, expected_version: int) -> None:
        """Save one run version with a compare-and-swap guard."""
        state = run.snapshot
        if state.version != expected_version + 1:
            raise StaleStateError(message="Advance the current discovery checkpoint once.")

        updated = await self._session.scalar(
            update(_DiscoveryRow)
            .where(
                *SqlAlchemyDiscoveryRuns._scope(scope=state.scope),
                _DiscoveryRow.id == state.id.value,
                _DiscoveryRow.version == expected_version,
            )
            .values(version=state.version, content=RecordCodec.encode(value=run))
            .returning(_DiscoveryRow.id)
        )
        if updated is None:
            raise StaleStateError(message="Reload the current discovery checkpoint.")

    @override
    async def list(
        self,
        *,
        scope: ModelScope,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[DiscoveryResult]:
        """Return a bounded page of detached discovery run results."""
        RuntimeTypeValidation.require_exact(value=limit, expected=int, field="Discovery page limit")
        if not 1 <= limit <= _MAX_PAGE_SIZE:
            raise ValueError("Use a discovery page size between 1 and 100.")

        key = Hashing.hash_json(
            value=("discovery", scope.project_id.value, scope.model_id.value)
        ).value
        after = SqlAlchemyDiscoveryRuns._continuation(cursor=cursor, key=key)
        rows = tuple(
            await self._session.scalars(
                select(_DiscoveryRow)
                .where(*SqlAlchemyDiscoveryRuns._scope(scope=scope), _DiscoveryRow.id > after)
                .order_by(_DiscoveryRow.id)
                .limit(limit + 1)
            )
        )
        selected = rows[:limit]

        return Page(
            items=tuple(
                [
                    (await DiscoveryRunLinks.checked(session=self._session, row=row)).snapshot
                    for row in selected
                ]
            ),
            next_cursor=None
            if len(rows) <= limit
            else PageCursor(value=urlsafe_b64encode(f"{key},{selected[-1].id}".encode()).decode()),
        )

    @staticmethod
    def _scope(*, scope: ModelScope) -> tuple[ColumnElement[bool], ...]:
        """Select rows belonging to the exact project and model."""
        return (
            _DiscoveryRow.project_id == scope.project_id.value,
            _DiscoveryRow.model_id == scope.model_id.value,
        )

    @staticmethod
    def _continuation(*, cursor: PageCursor | None, key: str) -> str:
        """Validate the page cursor and recover its last run ID."""
        if cursor is None:
            return ""

        RuntimeTypeValidation.require_exact(
            value=cursor, expected=PageCursor, field="Discovery cursor"
        )

        try:
            previous, after = urlsafe_b64decode(cursor.value).decode().split(",", maxsplit=1)
            if previous == key and after:
                return after
        except ValueError:
            pass
        raise ValueError("Use a cursor returned by this model's discovery query.")
