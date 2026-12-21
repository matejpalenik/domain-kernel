"""Immutable compilation, validation and readiness records."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from importlib import import_module
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from domain_kernel.discovery.domain.identifiers.candidate_id import CandidateId
from domain_kernel.discovery.domain.identifiers.validation_report_id import ValidationReportId
from domain_kernel.modeling.domain.enums.model_kind import ModelKind
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
from domain_kernel.modeling.domain.release_values import (
    Approval,
    ModelContent,
    ReadinessCheck,
    VisibleQuestion,
)
from domain_kernel.modeling.domain.semantics import ReasoningResult
from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
from domain_kernel.reference_packs.domain.changes import ReferencePackChange
from domain_kernel.reference_packs.domain.packs import ReferencePack
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.value_objects.acceptance_check_result import AcceptanceCheckResult
from domain_kernel.shared.domain.value_objects.candidate_pin import CandidatePin
from domain_kernel.shared.domain.value_objects.change_set import ChangeSet
from domain_kernel.shared.domain.value_objects.dependency_change_intent import (
    DependencyChangeIntent,
)
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.models import ReferencePackPin
    from domain_kernel.modeling.domain.portable.records import (
        ContributingScope,
        DecisionSummary,
        GroupSummary,
    )
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
    from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
    from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan


__all__ = [
    "Approval",
    "Candidate",
    "DecisionRecord",
    "DependencyChange",
    "ModelContent",
    "PreparedPublication",
    "PublicationRules",
    "Readiness",
    "ReadinessCheck",
    "ReviewSnapshot",
    "ValidationReport",
    "VisibleQuestion",
]


@runtime_checkable
class _Projection(Protocol):
    """Late-bound release operations whose input types are defined in this module."""

    def prepared_digest(self, publication: PreparedPublication) -> ContentHash: ...


def _projection() -> _Projection:
    module = import_module("domain_kernel.modeling.domain.snapshot_integrity")
    if not isinstance(module, _Projection):
        raise TypeError("The built-in release projection is unavailable")
    return module


@dataclass(frozen=True, kw_only=True)
class ReviewSnapshot:
    """Capture resolved decisions and remaining required review gaps."""

    scope: ModelScope
    version: int
    content_hash: ContentHash
    decisions: Sequence[DecisionRecord]
    pending_required: int
    questions: Sequence[VisibleQuestion] = ()

    def __post_init__(self) -> None:
        """Freeze review inputs independently of later workspace changes."""
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Review scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.version, expected=int, field="Review version"
        )
        RuntimeTypeValidation.require_exact(
            value=self.content_hash, expected=ContentHash, field="Review hash"
        )
        RuntimeTypeValidation.require_exact(
            value=self.pending_required, expected=int, field="Required review gaps"
        )
        if self.version < 0 or self.pending_required < 0:
            raise ValueError("Review versions and pending counts are nonnegative")
        object.__setattr__(
            self,
            "decisions",
            SequenceValidation.snapshot_sequence(
                items=self.decisions, item_type=DecisionRecord, field="Decisions"
            ),
        )
        object.__setattr__(
            self,
            "questions",
            SequenceValidation.snapshot_sequence(
                items=self.questions, item_type=VisibleQuestion, field="Questions"
            ),
        )


@dataclass(frozen=True, kw_only=True)
class Candidate:
    """An inspected, immutable model graph with exact review and dependency pins."""

    id: CandidateId
    scope: ModelScope
    kind: ModelKind
    description: str
    workspace_revision: int
    review_snapshot_version: int
    review_snapshot_hash: ContentHash
    content_hash: ContentHash
    content: ModelContent
    reference_pack: ReferencePackPin | None = None
    baseline: ModelVersion | None = None
    dependencies: Sequence[ModelVersion] = ()
    dependency_bundles: Sequence[DomainModelBundle] = field(
        default=(),
        metadata={"wire_omit_empty": True},
    )
    decisions: Sequence[DecisionRecord] = ()
    nonblocking_questions: Sequence[VisibleQuestion] = ()
    decision_summaries: tuple[DecisionSummary | GroupSummary, ...] = ()
    discovery_scopes: tuple[ContributingScope, ...] = ()
    publication_issues: tuple[Issue, ...] = ()

    def __post_init__(self) -> None:
        """Require exact identities and freeze captured versions and decisions."""
        RuntimeTypeValidation.require_exact(
            value=self.id, expected=CandidateId, field="Candidate ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Candidate scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.kind, expected=ModelKind, field="Candidate kind"
        )
        TextValidation.require_text(value=self.description, field="Model description")
        RuntimeTypeValidation.require_exact(
            value=self.workspace_revision, expected=int, field="Workspace revision"
        )
        RuntimeTypeValidation.require_exact(
            value=self.review_snapshot_version, expected=int, field="Review version"
        )
        RuntimeTypeValidation.require_exact(
            value=self.review_snapshot_hash, expected=ContentHash, field="Review hash"
        )
        RuntimeTypeValidation.require_exact(
            value=self.content_hash, expected=ContentHash, field="Candidate hash"
        )
        RuntimeTypeValidation.require_exact(
            value=self.content, expected=ModelContent, field="Model content"
        )
        if self.baseline is not None:
            RuntimeTypeValidation.require_exact(
                value=self.baseline, expected=ModelVersion, field="Direct baseline"
            )
        if self.workspace_revision < 0 or self.review_snapshot_version < 0:
            raise ValueError("Snapshot versions are nonnegative")
        object.__setattr__(
            self,
            "dependencies",
            SequenceValidation.snapshot_sequence(
                items=self.dependencies, item_type=ModelVersion, field="Dependencies"
            ),
        )
        bundles = SequenceValidation.snapshot_sequence(
            items=self.dependency_bundles,
            item_type=DomainModelBundle,
            field="Dependency bundles",
        )
        if tuple(bundle.model_version for bundle in bundles) != self.dependencies:
            raise ValueError("Supply one exact published bundle for every direct dependency pin")
        object.__setattr__(self, "dependency_bundles", bundles)
        object.__setattr__(
            self,
            "decisions",
            SequenceValidation.snapshot_sequence(
                items=self.decisions, item_type=DecisionRecord, field="Decisions"
            ),
        )
        object.__setattr__(
            self,
            "nonblocking_questions",
            SequenceValidation.snapshot_sequence(
                items=self.nonblocking_questions,
                item_type=VisibleQuestion,
                field="Optional questions",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ValidationReport:
    """Validation findings captured for one exact candidate."""

    id: ValidationReportId
    scope: ModelScope
    candidate_id: CandidateId
    candidate_hash: ContentHash
    validator_fingerprint: str
    reference_pack: ReferencePackPin | None
    issues: Sequence[Issue]
    acceptance: Sequence[AcceptanceCheckResult] = ()
    semantic_fingerprints: Sequence[str] = field(
        default=(),
        metadata={"wire_omit_empty": True},
    )

    reasoning: Sequence[ReasoningResult] = field(default=(), metadata={"wire_omit_empty": True})

    def __post_init__(self) -> None:
        """Detach findings and acceptance results from evaluator inputs."""
        RuntimeTypeValidation.require_exact(
            value=self.id, expected=ValidationReportId, field="Validation report ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Validation scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.candidate_id, expected=CandidateId, field="Validated candidate ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.candidate_hash, expected=ContentHash, field="Validated candidate hash"
        )
        TextValidation.require_text(value=self.validator_fingerprint, field="Validator fingerprint")

        engines = SequenceValidation.snapshot_sequence(
            items=self.semantic_fingerprints,
            item_type=str,
            field="Semantic validator identities",
        )
        for engine in engines:
            TextValidation.require_text(value=engine, field="Semantic validator fingerprint")
        if len(set(engines)) != len(engines):
            raise ValueError("Capture one fingerprint per semantic validator")
        object.__setattr__(
            self,
            "reasoning",
            SequenceValidation.snapshot_sequence(
                items=self.reasoning, item_type=ReasoningResult, field="Reasoning evidence"
            ),
        )
        object.__setattr__(self, "semantic_fingerprints", engines)
        object.__setattr__(
            self,
            "issues",
            SequenceValidation.snapshot_sequence(
                items=self.issues, item_type=Issue, field="Validation issues"
            ),
        )
        object.__setattr__(
            self,
            "acceptance",
            SequenceValidation.snapshot_sequence(
                items=self.acceptance,
                item_type=AcceptanceCheckResult,
                field="Acceptance results",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class Readiness:
    """Release readiness explained by independently captured requirements."""

    scope: ModelScope
    candidate_id: CandidateId
    candidate_hash: ContentHash
    ready: bool
    checks: Sequence[ReadinessCheck]
    blockers: Sequence[Issue]
    nonblocking_questions: Sequence[VisibleQuestion]

    def __post_init__(self) -> None:
        """Hold immutable diagnostics and reviewed optional questions."""
        object.__setattr__(
            self,
            "checks",
            SequenceValidation.snapshot_sequence(
                items=self.checks, item_type=ReadinessCheck, field="Checks"
            ),
        )
        object.__setattr__(
            self,
            "blockers",
            SequenceValidation.snapshot_sequence(
                items=self.blockers, item_type=Issue, field="Blockers"
            ),
        )
        object.__setattr__(
            self,
            "nonblocking_questions",
            SequenceValidation.snapshot_sequence(
                items=self.nonblocking_questions,
                item_type=VisibleQuestion,
                field="Optional questions",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class PublicationRules:
    """Captured publication policy for reviewed optional questions."""

    allow_reviewed_nonblocking_questions: bool = True

    def __post_init__(self) -> None:
        """Require a strict Boolean policy."""
        RuntimeTypeValidation.require_exact(
            value=self.allow_reviewed_nonblocking_questions,
            expected=bool,
            field="Optional questions policy",
        )


@dataclass(frozen=True, kw_only=True)
class PreparedPublication:
    """The exact captured candidate, validation and release diagnostics."""

    id: PublicationId
    scope: ModelScope
    candidate: Candidate
    reference_pack: ReferencePack | None
    validation: ValidationReport
    readiness: Readiness
    changes: ChangeSet
    policy_fingerprint: str
    prepared_at: datetime
    allow_reviewed_nonblocking_questions: bool = True
    requires_host_assertion: bool = False
    requires_explicit_actor: bool = False
    policy_revision: int = 1

    @property
    def comparison_base(self) -> ModelVersion | None:
        """The exact prior release, registered source baseline or explicit absence."""
        before = self.changes.before
        if before is not None and not isinstance(before, ModelVersion):
            raise ValueError("Compare the candidate to an immutable model version")
        return before

    @property
    def preparation_hash(self) -> ContentHash | None:
        """Return the digest for an eligible preparation only."""
        return _projection().prepared_digest(self) if self.ready else None

    def __post_init__(self) -> None:
        """Require all parts of the preparation to bind the same candidate."""
        RuntimeTypeValidation.require_exact(
            value=self.id, expected=PublicationId, field="Publication ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Publication scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.candidate, expected=Candidate, field="Publication candidate"
        )
        RuntimeTypeValidation.require_exact(
            value=self.validation, expected=ValidationReport, field="Publication validation"
        )
        RuntimeTypeValidation.require_exact(
            value=self.readiness, expected=Readiness, field="Publication readiness"
        )
        RuntimeTypeValidation.require_exact(
            value=self.changes, expected=ChangeSet, field="Publication changes"
        )
        if self.reference_pack is not None:
            RuntimeTypeValidation.require_exact(
                value=self.reference_pack, expected=ReferencePack, field="Reference pack"
            )
        captured_pin = None if self.reference_pack is None else self.reference_pack.pin
        TextValidation.require_text(value=self.policy_fingerprint, field="Policy fingerprint")
        RuntimeTypeValidation.require_exact(
            value=self.prepared_at, expected=datetime, field="Preparation time"
        )
        if self.prepared_at.utcoffset() is None:
            raise ValueError("Publication preparation requires an attributed time zone")
        if (
            self.scope != self.candidate.scope
            or self.scope != self.validation.scope
            or self.scope != self.readiness.scope
            or self.scope != self.changes.scope
            or self.candidate.id != self.validation.candidate_id
            or self.candidate.id != self.readiness.candidate_id
            or self.candidate.content_hash != self.validation.candidate_hash
            or self.candidate.content_hash != self.readiness.candidate_hash
            or self.candidate.reference_pack != self.validation.reference_pack
            or self.candidate.reference_pack != captured_pin
            or self.changes.after
            != CandidatePin(
                scope=self.scope,
                candidate_id=self.candidate.id,
                content_hash=self.candidate.content_hash,
            )
            or self.readiness.ready == bool(self.readiness.blockers)
        ):
            raise ValueError(
                "Publication snapshots must bind the same candidate, scope and outcomes"
            )

    @property
    def ready(self) -> bool:
        """Return readiness captured when the publication was prepared."""
        return self.readiness.ready

    @property
    def checks(self) -> tuple[ReadinessCheck, ...]:
        """Return the directly captured readiness checks."""
        return tuple(self.readiness.checks)

    @property
    def blockers(self) -> tuple[Issue, ...]:
        """Return the stored blockers for this exact preparation."""
        return tuple(self.readiness.blockers)

    @property
    def nonblocking_questions(self) -> tuple[VisibleQuestion, ...]:
        """Return the reviewed optional questions captured at preparation."""
        return tuple(self.readiness.nonblocking_questions)


@dataclass(frozen=True, kw_only=True)
class DependencyChange:
    """Complete old and target bundles captured under their own exact contexts."""

    request: DependencyChangeIntent
    before_bundles: Sequence[DomainModelBundle]
    after_bundles: Sequence[DomainModelBundle]
    affected_definition_ids: Sequence[DefinitionId]

    def __post_init__(self) -> None:
        """Freeze exact pins and affected local identities."""
        RuntimeTypeValidation.require_exact(
            value=self.request, expected=DependencyChangeIntent, field="Change request"
        )
        for name, pins, bundles in (
            ("before_bundles", self.request.before, self.before_bundles),
            ("after_bundles", self.request.after, self.after_bundles),
        ):
            captured = SequenceValidation.snapshot_sequence(
                items=bundles, item_type=DomainModelBundle, field=name
            )
            if tuple(item.model_version for item in captured) != pins:
                raise ValueError("Retain both exact materialized dependency selections")
            object.__setattr__(self, name, captured)
        affected = SequenceValidation.snapshot_sequence(
            items=self.affected_definition_ids,
            item_type=DefinitionId,
            field="Affected identities",
        )
        if len(set(affected)) != len(affected):
            raise ValueError("Use distinct affected definition identities")
        object.__setattr__(self, "affected_definition_ids", affected)


@dataclass(frozen=True, kw_only=True)
class DecisionRecord:
    """Exact actor, inspected case version and committed effects for one decision."""

    id: DecisionId
    scope: ModelScope
    case_id: ReviewCaseId
    case_version: int
    action: ReviewAction
    actor: str
    recorded_at: datetime
    applied_changes: ChangeSet
    proposal_ids: tuple[ProposalId, ...] = ()
    supersedes_decision_id: DecisionId | None = None
    reference_pack_change: ReferencePackChange | None = field(
        default=None,
        metadata={"wire_omit_empty": True},
    )
    dependency_change: DependencyChange | None = field(
        default=None,
        metadata={"wire_omit_empty": True},
    )
    change_plan: ModelChangePlan | None = None
    group_decision_id: DecisionId | None = None
    member_decision_ids: tuple[DecisionId, ...] = ()
    generated_member_case_ids: tuple[ReviewCaseId, ...] = ()
    released_case_ids: tuple[ReviewCaseId, ...] = ()
    scope_digest: ContentHash | None = field(default=None, metadata={"workspace_only": True})

    def __post_init__(self) -> None:
        """Require attribution and retain the reference context inspected by the reviewer."""
        TextValidation.require_text(value=self.actor, field="Decision actor")
        if self.reference_pack_change is not None:
            RuntimeTypeValidation.require_exact(
                value=self.reference_pack_change,
                expected=ReferencePackChange,
                field="Inspected reference-pack change",
            )
