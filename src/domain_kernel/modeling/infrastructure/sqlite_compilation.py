"""Persist candidate and validation snapshots in the active SQLite transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from sqlalchemy import select

from domain_kernel.modeling.application.compilation_ports import (
    CompilationRepository,
    CompiledSnapshot,
)
from domain_kernel.modeling.infrastructure.mappers.compiled_snapshot_mapper import (
    CompiledSnapshotMapper,
)
from domain_kernel.modeling.infrastructure.mappers.validation_report_mapper import (
    ValidationReportMapper,
)
from domain_kernel.modeling.infrastructure.rows.candidate_row import _CandidateRow
from domain_kernel.shared.errors.stale_state_error import StaleStateError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.domain.identifiers.candidate_id import CandidateId
    from domain_kernel.modeling.domain.snapshots import ValidationReport
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class SQLiteCompilation(CompilationRepository):
    """Retain immutable candidates and reports scoped to an exact model."""

    def __init__(self, *, session: AsyncSession) -> None:
        """Bind the operation's session."""
        self._session = session

    @override
    async def add_candidate(self, *, snapshot: CompiledSnapshot) -> None:
        self._session.add(CompiledSnapshotMapper.to_row(snapshot=snapshot))
        await self._session.flush()

    @override
    async def get_candidate(
        self, *, scope: ModelScope, candidate_id: CandidateId
    ) -> CompiledSnapshot:
        row = await self._session.scalar(
            select(_CandidateRow).where(
                _CandidateRow.project_id == scope.project_id.value,
                _CandidateRow.model_id == scope.model_id.value,
                _CandidateRow.id == candidate_id.value,
            )
        )
        if row is None:
            raise StaleStateError(message="Load a candidate saved in this exact model")
        return CompiledSnapshotMapper.from_row(row=row)

    @override
    async def add_report(self, *, report: ValidationReport) -> None:
        self._session.add(ValidationReportMapper.to_row(report=report))
        await self._session.flush()
