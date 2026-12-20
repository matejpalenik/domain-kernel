"""Co-locate host-observable publication authority with the release transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from sqlalchemy import Boolean, CheckConstraint, Integer, String, insert, select, update
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.publication.domain.authority import AUTHORIZED, AuthorizationError
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.sql_insert import SqlInsert
from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

    from domain_kernel.publication.domain.authority import PublicationAuthorization


@final
class MinimumRow(SqlAlchemyBase):
    """The only workspace-wide publication policy revision."""

    __tablename__ = "dk_authorization"
    __table_args__: tuple[CheckConstraint, ...] = (
        CheckConstraint(
            "id = 1 AND revision >= 1 AND level BETWEEN 0 AND 2", name="dk_valid_minimum"
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)


@final
class GrantRow(SqlAlchemyBase):
    """Retain the latest grant or withdrawal without storing credentials."""

    __tablename__ = "dk_publication_grant"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String)
    withdrawn: Mapped[bool] = mapped_column(Boolean)


async def initialize_authority(*, connection: AsyncConnection, level: int) -> None:
    """Initialize exactly once in the workspace creation transaction."""
    _ = await connection.execute(insert(MinimumRow).values(id=1, level=level, revision=1))


def _digest(grant: PublicationAuthorization) -> str:
    return Hashing.hash_json(value=RecordCodec.to_value(value=grant)).value


@final
class LocalAuthority:
    """Order administrative changes against every protected operation."""

    def __init__(self, *, session: AsyncSession, level: int) -> None:
        """Bind the effective client policy to the active transaction."""
        self._session = session
        self.level = level
        self.revision = 0

    async def guard(self, *, read_only: bool) -> None:
        """Serialize policy updates without serializing unrelated model writers."""
        query = select(MinimumRow.level, MinimumRow.revision).where(MinimumRow.id == 1)
        if not read_only:
            query = query.with_for_update(read=True)
        minimum = (await self._session.execute(query)).one_or_none()
        if minimum is None or minimum[0] > self.level or minimum[1] < 1 or minimum[0] < 0:
            raise AuthorizationError(message="Meet the current workspace authorization minimum.")
        self.revision = minimum[1]

    async def strengthen(self, *, level: int, expected_revision: int) -> None:
        """Advance the floor only through an explicit host operation."""
        changed = await self._session.scalar(
            update(MinimumRow)
            .where(
                MinimumRow.id == 1,
                MinimumRow.revision == expected_revision,
                MinimumRow.level <= level,
            )
            .values(level=level, revision=expected_revision + 1)
            .returning(MinimumRow.id)
        )
        if changed is None:
            raise StaleStateError

    async def register(self, *, grant: PublicationAuthorization) -> None:
        """Only an increasing revision may replace a registered grant."""
        if self.level != AUTHORIZED or grant.policy_revision != self.revision:
            raise AuthorizationError
        values = {"revision": grant.revision, "fingerprint": _digest(grant), "withdrawn": False}
        changed = await self._session.scalar(
            SqlInsert.for_session(session=self._session, row=GrantRow)
            .values(id=grant.id, **values)
            .on_conflict_do_update(
                index_elements=(GrantRow.id,), set_=values, where=GrantRow.revision < grant.revision
            )
            .returning(GrantRow.id)
        )
        if changed is None:
            raise StaleStateError

    async def withdraw(self, *, grant: PublicationAuthorization) -> None:
        """Withdraw a specific grant without affecting any later revision."""
        changed = await self._session.scalar(
            update(GrantRow)
            .where(
                GrantRow.id == grant.id,
                GrantRow.revision == grant.revision,
                GrantRow.fingerprint == _digest(grant),
            )
            .values(withdrawn=True)
            .returning(GrantRow.id)
        )
        if changed is None:
            raise StaleStateError

    async def require(self, *, grant: PublicationAuthorization) -> None:
        """Keep the inspected approval current through commit."""
        found = await self._session.scalar(
            select(GrantRow.id)
            .where(
                GrantRow.id == grant.id,
                GrantRow.revision == grant.revision,
                GrantRow.fingerprint == _digest(grant),
                GrantRow.withdrawn.is_(False),
            )
            .with_for_update(read=True)
        )
        if found is None:
            raise AuthorizationError
