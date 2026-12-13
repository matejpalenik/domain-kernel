"""Translate a review case into its head, version, and discovery link rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.review.infrastructure.rows.case_discovery import _CaseDiscovery
from domain_kernel.review.infrastructure.rows.case_head import _CaseHead
from domain_kernel.review.infrastructure.rows.case_version import _CaseVersion
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.review.domain.models import ReviewCase


@final
class ReviewCaseMapper:
    """Translate a review case into its head, version, and discovery link rows."""

    @staticmethod
    def head_row(*, case: ReviewCase) -> _CaseHead:
        """Build the head that points to the current case version."""
        return _CaseHead(
            project_id=case.scope.project_id.value,
            model_id=case.scope.model_id.value,
            id=case.id.value,
            version=case.version,
            kind=case.kind.value,
            status=case.status.value,
        )

    @staticmethod
    def discovery_row(*, case: ReviewCase) -> _CaseDiscovery:
        """Build the link from the case to its discovery run and alignment."""
        return _CaseDiscovery(
            project_id=case.scope.project_id.value,
            model_id=case.scope.model_id.value,
            case_id=case.id.value,
            run_id=None if case.run_id is None else case.run_id.value,
            alignment_id=None if case.reconciliation_id is None else case.reconciliation_id.value,
        )

    @staticmethod
    def version_row(*, case: ReviewCase) -> _CaseVersion:
        """Build the canonical immutable case version."""
        return _CaseVersion(
            project_id=case.scope.project_id.value,
            model_id=case.scope.model_id.value,
            identity=case.id.value,
            version=case.version,
            content=RecordCodec.encode(value=case),
        )
