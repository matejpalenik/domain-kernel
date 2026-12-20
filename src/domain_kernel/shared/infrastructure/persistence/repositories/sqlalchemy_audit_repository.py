from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, final, override

from sqlalchemy import func, select

from domain_kernel.review.infrastructure.decision_links import DecisionLinks
from domain_kernel.shared.application.protocols.artifact_audit import ArtifactAudit
from domain_kernel.shared.application.protocols.audit_repository import AuditRepository
from domain_kernel.shared.application.results.page import Page
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.mappers.audit_record_mapper import (
    AuditRecordMapper,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.modeling.domain.identifiers.model_id import ModelId
    from domain_kernel.projects.domain.identifiers.project_id import ProjectId
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.shared.domain.entities.audit_record import AuditRecord
    from domain_kernel.shared.identifiers.audit_id import AuditId

from domain_kernel.shared.infrastructure.persistence.audit_window import AuditWindow
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow


@final
class SqlAlchemyAuditRepository(AuditRepository, ArtifactAudit):
    """Record and page append-only audit events from the current operation."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the operation's shared session."""
        self._session = session

    @override
    async def append(self, *, record: AuditRecord) -> None:
        """Persist the attributed event and its effects in the caller's transaction."""
        if record.parent_id is not None:
            parent = await self._session.scalar(
                select(AuditRow).where(AuditRow.id == record.parent_id.value),
            )
            if (
                parent is None
                or parent.project_id != record.project_id.value
                or (
                    parent.model_id is not None
                    and parent.model_id
                    != (record.model_id.value if record.model_id is not None else None)
                )
            ):
                raise ValueError("Audit parent must exist in the same scope or its project")

        row = AuditRecordMapper.to_row(record=record)
        self._session.add(row)
        await self._session.flush()

        self._session.add_all(
            AuditRecordMapper.effect_rows(event=row.number, group="before", effects=record.before)
        )
        self._session.add_all(
            AuditRecordMapper.effect_rows(event=row.number, group="after", effects=record.after)
        )
        if record.requested_artifact is not None:
            self._session.add_all(
                AuditRecordMapper.effect_rows(
                    event=row.number,
                    group="intent",
                    effects=(record.requested_artifact,),
                )
            )

        await self._session.flush()

    @override
    async def get(self, *, audit_id: AuditId) -> AuditRecord | None:
        """Read one exact journal event with its immutable effects."""
        row = await self._session.scalar(select(AuditRow).where(AuditRow.id == audit_id.value))
        if row is None:
            return None

        effects = await self._session.scalars(
            select(EffectRow)
            .where(EffectRow.event == row.number)
            .order_by(EffectRow.group, EffectRow.position)
        )

        return AuditRecordMapper.from_row(row=row, effects=effects.all())

    @override
    async def list(
        self,
        *,
        project_id: ProjectId,
        model_id: ModelId | None,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[AuditRecord]:
        """Read one scoped page of committed history within its stable sequence window."""
        if type(limit) is not int or limit < 1:
            raise ValueError("Audit page limit must be a positive integer")

        scope = [AuditRow.project_id == project_id.value]
        if model_id is not None:
            scope.append(AuditRow.model_id == model_id.value)

        key = Hashing.hash_json(
            value=["audit", project_id.value, model_id.value if model_id else None]
        ).value

        if cursor is None:
            ceiling = await self._session.scalar(select(func.max(AuditRow.number)).where(*scope))
            if ceiling is None:
                return Page(items=())
            window = AuditWindow(last=0, ceiling=ceiling)
        else:
            window = AuditWindow.decode(cursor=cursor, key=key)

        rows = (
            await self._session.scalars(
                select(AuditRow)
                .where(
                    *scope,
                    AuditRow.number > window.last,
                    AuditRow.number <= window.ceiling,
                )
                .order_by(AuditRow.number)
                .limit(limit + 1),
            )
        ).all()

        selected = rows[:limit]
        groups: dict[int, list[EffectRow]] = defaultdict(list)
        if selected:
            effects = await self._session.scalars(
                select(EffectRow)
                .where(
                    EffectRow.event.in_(tuple(row.number for row in selected)),
                )
                .order_by(EffectRow.event, EffectRow.group, EffectRow.position),
            )

            for effect in effects:
                groups[effect.event].append(effect)

        if any(row.action == AuditAction.DECIDE_REVIEW.value for row in selected) or any(
            item.kind == "DecisionId" for group in groups.values() for item in group
        ):
            links = await DecisionLinks.load(
                session=self._session,
                project=project_id.value,
                model=model_id.value if model_id is not None else None,
            )
            links.verify()

        next_cursor = (
            AuditWindow(last=selected[-1].number, ceiling=window.ceiling).encode(key=key)
            if len(rows) > limit
            else None
        )

        return Page(
            items=tuple(
                AuditRecordMapper.from_row(row=row, effects=groups[row.number]) for row in selected
            ),
            next_cursor=next_cursor,
        )
