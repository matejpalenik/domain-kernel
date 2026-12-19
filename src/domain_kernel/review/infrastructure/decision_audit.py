"""Verify decision payloads against the exact effects recorded at commit."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from sqlalchemy import select

from domain_kernel.modeling.domain.snapshots import DecisionRecord
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.review.infrastructure.rows.decision import _Decision
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class DecisionAudit:
    """Index the decision effects of one transaction, including coordinated members."""

    def __init__(self) -> None:
        """Retain only scoped decision identifiers and their digests."""
        self._digests: dict[tuple[str, str, str], str | None] = {}

    @classmethod
    async def load(cls, *, session: AsyncSession, scope: ModelScope | None = None) -> DecisionAudit:
        """Read each successful decision effect once, regardless of its position."""
        query = (
            select(
                AuditRow.project_id, AuditRow.model_id, EffectRow.identity, EffectRow.content_hash
            )
            .join(EffectRow, EffectRow.event == AuditRow.number)
            .where(
                AuditRow.action == AuditAction.DECIDE_REVIEW.value,
                AuditRow.outcome == AuditOutcome.SUCCEEDED.value,
                EffectRow.group == "after",
                EffectRow.kind == "DecisionId",
                EffectRow.revision.is_(None),
            )
        )
        if scope is not None:
            query = query.where(
                AuditRow.project_id == scope.project_id.value,
                AuditRow.model_id == scope.model_id.value,
            )
        audit = cls()
        effects = await session.stream(query)
        async for project, model, identity, digest in effects.yield_per(64):
            if model is not None:
                key = project, model, identity
                # Ambiguous effects cannot attest a decision. Refuse only the affected reads.
                audit._digests[key] = None if key in audit._digests else digest
        return audit

    def check(self, *, row: _Decision) -> None:
        """Require exactly one matching digest for this scoped decision."""
        expected = self._digests.get((row.project_id, row.model_id, row.id))
        if expected != Hashing.hash_bytes(content=row.content).value:
            raise StoredRecords.mismatch(
                expected=DecisionRecord, identifier=row.id, content=row.content
            )
