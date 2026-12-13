"""Translate a review decision and its receipt into the stored record."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.review.infrastructure.rows.decision import _Decision
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.review.domain.models import DecisionRecord, ReviewReceipt


@final
class DecisionRecordMapper:
    """Translate a review decision and its receipt into the stored record."""

    @staticmethod
    def to_row(*, decision: DecisionRecord, receipt: ReviewReceipt) -> _Decision:
        """Build the attributed decision row with its exact receipt."""
        return _Decision(
            project_id=decision.scope.project_id.value,
            model_id=decision.scope.model_id.value,
            id=decision.id.value,
            case_id=decision.case_id.value,
            version=decision.case_version,
            content=RecordCodec.encode(value=decision),
            receipt=RecordCodec.encode(value=receipt),
        )
