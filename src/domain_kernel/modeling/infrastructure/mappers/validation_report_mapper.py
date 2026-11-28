"""Translate a validation report into its scoped persistence row."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.infrastructure.rows.validation_row import _ValidationRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.snapshots import ValidationReport


@final
class ValidationReportMapper:
    """Translate a validation report into its scoped persistence row."""

    @staticmethod
    def to_row(*, report: ValidationReport) -> _ValidationRow:
        """Build the report row with its exact candidate identity."""
        return _ValidationRow(
            project_id=report.scope.project_id.value,
            model_id=report.scope.model_id.value,
            id=report.id.value,
            candidate_id=report.candidate_id.value,
            report=RecordCodec.encode(value=report),
        )
