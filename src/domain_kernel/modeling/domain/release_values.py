"""Immutable model values shared by inspected snapshots and detached releases."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.identifiers.candidate_id import CandidateId
from domain_kernel.discovery.domain.identifiers.validation_report_id import ValidationReportId
from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
from domain_kernel.review.domain.identifiers.approval_id import ApprovalId
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.reference_disposition import ReferenceDisposition
from domain_kernel.shared.domain.value_objects.source_alignment import SourceAlignment
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId


@dataclass(frozen=True, kw_only=True)
class VisibleQuestion:
    """An attributed question explicitly reviewed as optional."""

    id: QuestionId
    text: str
    scope_text: str
    rationale: str
    reviewer: str
    decision_id: DecisionId


@dataclass(frozen=True, kw_only=True)
class ModelContent:
    """Materialized current definitions, tombstones and dispositions."""

    definitions: Sequence[Definition]
    retired_definitions: Sequence[Definition] = ()
    source_alignments: Sequence[SourceAlignment] = ()
    reference_dispositions: Sequence[ReferenceDisposition] = ()

    def __post_init__(self) -> None:
        """Detach each part of the candidate graph."""
        object.__setattr__(
            self,
            "definitions",
            SequenceValidation.snapshot_sequence(
                items=self.definitions, item_type=Definition, field="Definitions"
            ),
        )
        object.__setattr__(
            self,
            "retired_definitions",
            SequenceValidation.snapshot_sequence(
                items=self.retired_definitions, item_type=Definition, field="Retired definitions"
            ),
        )
        object.__setattr__(
            self,
            "source_alignments",
            SequenceValidation.snapshot_sequence(
                items=self.source_alignments, item_type=SourceAlignment, field="Source alignments"
            ),
        )
        object.__setattr__(
            self,
            "reference_dispositions",
            SequenceValidation.snapshot_sequence(
                items=self.reference_dispositions,
                item_type=ReferenceDisposition,
                field="Reference dispositions",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ReadinessCheck:
    """One explicit diagnostic in a release eligibility evaluation."""

    code: str
    passed: bool
    required: bool
    resource_labels: Sequence[str]
    message: str

    def __post_init__(self) -> None:
        """Freeze exact diagnostic labels."""
        object.__setattr__(
            self,
            "resource_labels",
            SequenceValidation.snapshot_sequence(
                items=self.resource_labels,
                item_type=str,
                field="Resource labels",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class Approval:
    """Host attribution of authorization for one ready publication."""

    id: ApprovalId
    scope: ModelScope
    publication_id: PublicationId
    candidate_id: CandidateId
    candidate_hash: ContentHash
    validation_id: ValidationReportId
    workspace_revision: int
    review_snapshot_version: int
    policy_fingerprint: str
    actor: str
    reason: str
    approved_at: datetime

    def __post_init__(self) -> None:
        """Require strict captured identities, attribution and versions."""
        RuntimeTypeValidation.require_exact(value=self.id, expected=ApprovalId, field="Approval ID")
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Approval scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.publication_id, expected=PublicationId, field="Publication ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.candidate_id, expected=CandidateId, field="Candidate ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.candidate_hash, expected=ContentHash, field="Candidate hash"
        )
        RuntimeTypeValidation.require_exact(
            value=self.validation_id, expected=ValidationReportId, field="Validation ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.workspace_revision, expected=int, field="Workspace revision"
        )
        RuntimeTypeValidation.require_exact(
            value=self.review_snapshot_version, expected=int, field="Review version"
        )
        TextValidation.require_text(value=self.actor, field="Actor")
        TextValidation.require_text(value=self.reason, field="Approval reason")
        TextValidation.require_text(value=self.policy_fingerprint, field="Policy fingerprint")
        RuntimeTypeValidation.require_exact(
            value=self.approved_at, expected=datetime, field="Approval time"
        )
        if self.workspace_revision < 0 or self.review_snapshot_version < 0:
            raise ValueError("Approval snapshot versions must be nonnegative")
        if self.approved_at.utcoffset() is None:
            raise ValueError("Approval time must include a time zone")
