"""Translate compiled snapshots and their stored candidate and review records."""

from __future__ import annotations

from typing import final

from domain_kernel.modeling.application.compilation_ports import (
    CompiledSnapshot,
)
from domain_kernel.modeling.domain.snapshots import Candidate, ReviewSnapshot
from domain_kernel.modeling.infrastructure.rows.candidate_row import _CandidateRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords


@final
class CompiledSnapshotMapper:
    """Translate compiled snapshots and their stored candidate and review records."""

    @staticmethod
    def to_row(*, snapshot: CompiledSnapshot) -> _CandidateRow:
        """Build the stored candidate row and its compatible review payload."""
        candidate = snapshot.candidate
        return _CandidateRow(
            project_id=candidate.scope.project_id.value,
            model_id=candidate.scope.model_id.value,
            id=candidate.id.value,
            candidate=RecordCodec.encode(value=candidate),
            review=RecordCodec.encode(value=snapshot.review)
            if snapshot.reference_pack is None
            else RecordCodec.encode(value=snapshot, root_type=CompiledSnapshot),
        )

    @staticmethod
    def from_row(*, row: _CandidateRow) -> CompiledSnapshot:
        """Restore the exact candidate, review snapshot, and captured pack."""
        candidate = StoredRecords.decode(content=row.candidate, expected=Candidate)
        if candidate.reference_pack is None:
            return CompiledSnapshot(
                candidate=candidate,
                review=StoredRecords.decode(content=row.review, expected=ReviewSnapshot),
            )
        snapshot = StoredRecords.decode(content=row.review, expected=CompiledSnapshot)
        if (
            snapshot.candidate != candidate
            or snapshot.reference_pack is None
            or snapshot.reference_pack.pin != candidate.reference_pack
        ):
            raise StaleStateError(message="Reload the candidate's exact captured pack")
        return snapshot
