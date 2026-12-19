"""Read the latest immutable revisions independently of mutable lookup pointers."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from sqlalchemy import Nullable, func, select

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.review.domain.models import ReviewCase
from domain_kernel.review.infrastructure.rows.case_discovery import _CaseDiscovery
from domain_kernel.review.infrastructure.rows.case_head import _CaseHead
from domain_kernel.review.infrastructure.rows.case_version import _CaseVersion
from domain_kernel.review.infrastructure.rows.definition_identity import _DefinitionIdentity
from domain_kernel.review.infrastructure.rows.definition_revision import _DefinitionRevision
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy import Select


@final
class ReviewHeads:
    """Check the same name, status and version selectors on reads and preflight."""

    @staticmethod
    def definitions() -> Select[_DefinitionIdentity, _DefinitionRevision | None]:
        """Retain empty reservations so the caller can distinguish a damaged pointer."""
        head, row = _DefinitionIdentity, _DefinitionRevision
        link = (
            (row.project_id == head.project_id)
            & (row.model_id == head.model_id)
            & (row.identity == head.id)
        )
        latest = select(func.max(row.revision)).where(link).correlate(head).scalar_subquery()
        return select(head, Nullable(row)).outerjoin(row, link & (row.revision == latest))

    @staticmethod
    def definition(
        head: _DefinitionIdentity, row: _DefinitionRevision | None, /
    ) -> Definition | None:
        """Only an unused proposal reservation can lack a revision."""
        if row is None:
            if head.current_revision == 0 and head.status == DefinitionStatus.PROPOSED.value:
                return None
            raise StoredRecords.mismatch(expected=Definition, identifier=head.id)
        value = StoredRecords.decode(
            content=row.content,
            expected=Definition,
            key=RecordKey(
                project_id=head.project_id,
                model_id=head.model_id,
                identifier=head.id,
                version=row.revision,
            ),
        )
        if (head.name, head.status, head.current_revision) != (
            value.name,
            value.status.value,
            value.revision,
        ):
            raise StoredRecords.mismatch(
                expected=Definition, identifier=head.id, content=row.content
            )
        return value

    @staticmethod
    def cases() -> Select[_CaseHead, _CaseVersion | None, _CaseDiscovery | None]:
        """Resolve the latest revision even if the current pointer was moved backwards."""
        head, row = _CaseHead, _CaseVersion
        link = (
            (row.project_id == head.project_id)
            & (row.model_id == head.model_id)
            & (row.identity == head.id)
        )
        latest = select(func.max(row.version)).where(link).correlate(head).scalar_subquery()
        return (
            select(head, Nullable(row), Nullable(_CaseDiscovery))
            .outerjoin(row, link & (row.version == latest))
            .outerjoin(
                _CaseDiscovery,
                (_CaseDiscovery.project_id == head.project_id)
                & (_CaseDiscovery.model_id == head.model_id)
                & (_CaseDiscovery.case_id == head.id),
            )
        )

    @staticmethod
    def case(
        head: _CaseHead, row: _CaseVersion | None, discovery: _CaseDiscovery | None, /
    ) -> ReviewCase:
        """A missing or stale head cannot supply a pending case."""
        if row is None:
            raise StoredRecords.mismatch(expected=ReviewCase, identifier=head.id)
        value = StoredRecords.decode(
            content=row.content,
            expected=ReviewCase,
            key=RecordKey(
                project_id=head.project_id,
                model_id=head.model_id,
                identifier=head.id,
                version=row.version,
            ),
        )
        selected = None if discovery is None else (discovery.run_id, discovery.alignment_id)
        expected = None
        if value.run_id is not None or value.reconciliation_id is not None:
            expected = (
                None if value.run_id is None else value.run_id.value,
                None if value.reconciliation_id is None else value.reconciliation_id.value,
            )
        if (head.kind, head.status, head.version, selected) != (
            value.kind.value,
            value.status.value,
            value.version,
            expected,
        ):
            raise StoredRecords.mismatch(
                expected=ReviewCase, identifier=head.id, content=row.content
            )
        return value
