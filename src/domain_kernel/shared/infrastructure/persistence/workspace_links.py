"""Validate relational selectors using the same readers as ordinary operations."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, final

from sqlalchemy import Nullable, select
from sqlalchemy.ext.asyncio import AsyncSession

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.modeling.infrastructure.registered_pins import registered_pin, selected_releases
from domain_kernel.modeling.infrastructure.rows.baseline_row import _BaselineRow
from domain_kernel.modeling.infrastructure.rows.dependency_row import _DependencyRow
from domain_kernel.review.infrastructure.review_heads import ReviewHeads
from domain_kernel.shared.infrastructure.persistence.mappers.audit_record_mapper import (
    AuditRecordMapper,
)
from domain_kernel.shared.infrastructure.persistence.mappers.model_info_mapper import (
    ModelInfoMapper,
)
from domain_kernel.shared.infrastructure.persistence.mappers.project_info_mapper import (
    ProjectInfoMapper,
)
from domain_kernel.shared.infrastructure.persistence.outcome_links import OutcomeLinks
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.rows.model_row import ModelRow
from domain_kernel.shared.infrastructure.persistence.rows.project_row import ProjectRow
from domain_kernel.shared.infrastructure.persistence.workspace_format import (
    GENERATION,
    RECORD_VERSIONS,
    SQLITE_SCHEMA,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection


@final
class WorkspaceLinks:
    """Check links in the caller's existing SQLite snapshot after closed decoding."""

    @staticmethod
    async def verify(*, connection: AsyncConnection) -> None:
        """Borrow the transaction for streamed ORM reads without owning its completion."""
        try:
            async with AsyncSession(
                bind=connection, autoflush=False, join_transaction_mode="rollback_only"
            ) as session:
                await WorkspaceLinks._catalog(session)
                await WorkspaceLinks._heads(session)
                await OutcomeLinks.verify(session=session)
        except DatabaseCompatibilityError as error:
            report = error.inspection
            if report.record_family is None:
                raise
            raise DatabaseCompatibilityError(
                inspection=replace(
                    report,
                    schema_version=SQLITE_SCHEMA,
                    generation=GENERATION,
                    record_version=dict(RECORD_VERSIONS).get(report.record_family),
                    record_versions=RECORD_VERSIONS,
                )
            ) from None

    @staticmethod
    async def _catalog(session: AsyncSession, /) -> None:
        projects = await session.stream_scalars(select(ProjectRow))
        async for project in projects.yield_per(64):
            _ = ProjectInfoMapper.from_row(row=project)
        models = await session.stream_scalars(select(ModelRow))
        async for model in models.yield_per(64):
            _ = ModelInfoMapper.from_row(row=model, pack=None, dependencies=(), baseline=None)
        baselines = await session.stream(selected_releases(_BaselineRow))
        async for baseline, release in baselines.yield_per(8):
            _ = registered_pin(baseline, release)
        dependencies = await session.stream(selected_releases(_DependencyRow))
        async for dependency, release in dependencies.yield_per(8):
            _ = registered_pin(dependency, release)
        events = await session.stream(
            select(AuditRow, Nullable(EffectRow)).outerjoin(
                EffectRow, EffectRow.event == AuditRow.number
            )
        )
        # All effect checks are per entry, including outcome and event scope. The
        # primary key and intent position check constrain each event to one intent.
        async for event, effect in events.yield_per(64):
            _ = AuditRecordMapper.from_row(row=event, effects=() if effect is None else (effect,))

    @staticmethod
    async def _heads(session: AsyncSession, /) -> None:
        definitions = await session.stream(ReviewHeads.definitions())
        async for identity, revision in definitions.yield_per(8):
            _ = ReviewHeads.definition(identity, revision)
        cases = await session.stream(ReviewHeads.cases())
        async for head, version, discovery in cases.yield_per(8):
            _ = ReviewHeads.case(head, version, discovery)
