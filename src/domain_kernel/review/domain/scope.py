"""Scoped review facts, private judgments and prospective dependency closure."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique
from typing import TYPE_CHECKING, Final

from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.value_objects.discovery_outcome import DiscoveryOutcome
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.identifiers.decision_id import DecisionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.value_objects.attribution_selector import digest
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
    from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.definition_support import ProposedSupport


REVIEWABLE_RUN_STATUSES: Final = frozenset(
    (RunStatus.NEEDS_REVIEW, RunStatus.READY_TO_PREPARE, RunStatus.PARTIALLY_FAILED)
)


@unique
class ScopeDisposition(StrEnum):
    """How a reviewer handled one matter against the inspected retained subset."""

    CORRECTED = "corrected"
    QUALIFIED = "qualified"
    EXCLUDED = "excluded"
    DEFERRED = "deferred"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewGap:
    """One unresolved observation bound to the exact proposed judgment."""

    judgment: ContentHash
    code: str
    detail: str
    material: bool
    subjects: tuple[DefinitionId, ...]
    supported: tuple[ScopeDisposition, ...]
    question_id: QuestionId | None = None

    def __post_init__(self) -> None:
        """Require a stable observation identity."""
        RuntimeTypeValidation.require_exact(
            value=self.judgment, expected=ContentHash, field="Judgment"
        )
        TextValidation.require_text(value=self.code, field="Observation code")
        TextValidation.require_text(value=self.detail, field="Observation")
        RuntimeTypeValidation.require_exact(
            value=self.material, expected=bool, field="Material impact"
        )
        object.__setattr__(
            self,
            "subjects",
            SequenceValidation.snapshot_sequence(
                items=self.subjects, item_type=DefinitionId, field="Affected subjects"
            ),
        )
        object.__setattr__(
            self,
            "supported",
            SequenceValidation.snapshot_sequence(
                items=self.supported, item_type=ScopeDisposition, field="Supported dispositions"
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ImpactAssessment:
    """A reasoned choice about an exact inspected matter."""

    gap: ReviewGap
    disposition: ScopeDisposition
    reason: str
    excluded_proposal: ProposalId | None = None
    qualification: ContentHash | None = None

    def __post_init__(self) -> None:
        """Reject ambiguous choices before attempting to write."""
        RuntimeTypeValidation.require_exact(
            value=self.gap, expected=ReviewGap, field="Inspected gap"
        )
        RuntimeTypeValidation.require_exact(
            value=self.disposition, expected=ScopeDisposition, field="Disposition"
        )
        TextValidation.require_text(value=self.reason, field="Assessment reason")
        if self.excluded_proposal is not None and (
            self.disposition is not ScopeDisposition.EXCLUDED
            or type(self.excluded_proposal) is not ProposalId
        ):
            raise InvalidDecisionError(
                message="Only an exclusion can identify an excluded proposal."
            )
        if self.qualification is not None and (
            self.disposition is not ScopeDisposition.QUALIFIED
            or type(self.qualification) is not ContentHash
        ):
            raise InvalidDecisionError(message="Identify the inspected qualification.")


class GapResolution:
    """Apply the same exclusion boundary during review and detached verification."""

    @staticmethod
    def permits_exclusion(
        *, code: str, proposal: ProposalId | None, retained: Collection[ProposalId]
    ) -> bool:
        """A condition on the retained assertion cannot be assigned to another proposal."""
        return (
            proposal is not None and proposal not in retained and not code.startswith("condition.")
        )

    @staticmethod
    def supported(*, assessment: ImpactAssessment, retained: Collection[ProposalId]) -> bool:
        """Check a positive decision against the inspected impact on its subjects."""
        if assessment.disposition is ScopeDisposition.EXCLUDED:
            return not assessment.gap.material and GapResolution.permits_exclusion(
                code=assessment.gap.code, proposal=assessment.excluded_proposal, retained=retained
            )
        return (
            assessment.disposition is not ScopeDisposition.DEFERRED
            and assessment.disposition in assessment.gap.supported
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryScope:
    """One version of a contributing run's scope, shared by all retained subjects."""

    outcome: DiscoveryOutcome
    retained: tuple[tuple[DefinitionId, int], ...]
    proposals: tuple[ProposalId, ...]
    gaps: tuple[ReviewGap, ...]
    previous: tuple[DiscoveryOutcome, ...] = ()

    def __post_init__(self) -> None:
        """Reject foreign history and duplicate subject identities."""
        RuntimeTypeValidation.require_exact(
            value=self.outcome, expected=DiscoveryOutcome, field="Inspected outcome"
        )
        if (
            len(set(self.retained)) != len(self.retained)
            or any(
                item.run_id != self.outcome.run_id or item.version >= self.outcome.version
                for item in self.previous
            )
            or any(
                type(sequence) is not tuple
                for sequence in (self.retained, self.proposals, self.gaps, self.previous)
            )
        ):
            raise ValueError("Use one immutable scope for the inspected discovery outcome.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ScopedReview:
    """Private supporting history on the resulting case version."""

    decision_id: DecisionId
    actor: str
    runs: tuple[DiscoveryScope, ...]
    assessments: tuple[ImpactAssessment, ...]
    inspection: ContentHash | None = None
    revisions: tuple[tuple[DefinitionId, int], ...] = ()
    case_ids: tuple[ReviewCaseId, ...] = ()
    required_decision_ids: tuple[DecisionId, ...] = ()
    scope_decision_ids: tuple[DecisionId, ...] = ()
    question_ids: tuple[QuestionId, ...] = ()
    pins: tuple[PinnedDefinitionReference, ...] = ()

    def __post_init__(self) -> None:
        """Preserve exactly one reason per assessed gap."""
        RuntimeTypeValidation.require_exact(
            value=self.decision_id, expected=DecisionId, field="Decision identity"
        )
        TextValidation.require_text(value=self.actor, field="Reviewer")
        if any(
            type(items) is not tuple or len(items) != len(set(items))
            for items in (
                self.revisions,
                self.case_ids,
                self.required_decision_ids,
                self.scope_decision_ids,
                self.question_ids,
                self.pins,
            )
        ):
            raise ValueError("Keep one immutable reference to each reviewed identity.")
        object.__setattr__(
            self,
            "runs",
            SequenceValidation.snapshot_sequence(
                items=self.runs, item_type=DiscoveryScope, field="Discovery scopes"
            ),
        )
        object.__setattr__(
            self,
            "assessments",
            SequenceValidation.snapshot_sequence(
                items=self.assessments, item_type=ImpactAssessment, field="Assessments"
            ),
        )
        if len({item.outcome.run_id for item in self.runs}) != len(self.runs):
            raise ValueError("Record each contributing discovery run once.")
        gaps = {gap for item in self.runs for gap in item.gaps}
        if len({item.gap for item in self.assessments}) != len(self.assessments) or any(
            item.gap not in gaps for item in self.assessments
        ):
            raise InvalidDecisionError(message="Assess only the exact inspected gaps once.")


def scope_digest(review: ScopedReview | None) -> ContentHash | None:
    """Reference private dispositions without copying their content into decisions."""
    if review is None or not any(run.gaps for run in review.runs):
        return None
    return digest(review)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewClosure:
    """Only reachable revisions and current authority, without private explanations."""

    definitions: tuple[Definition, ...]
    decision_ids: tuple[DecisionId, ...]
    question_ids: tuple[QuestionId, ...]
    support: tuple[ProposedSupport, ...]
    scope_decision_ids: tuple[DecisionId, ...] = ()
    case_ids: tuple[ReviewCaseId, ...] = ()
    run_ids: tuple[DiscoveryRunId, ...] = ()
    missing_definition_ids: tuple[DefinitionId, ...] = ()
    pins: tuple[PinnedDefinitionReference, ...] = ()


class DependencyClosure:
    """Traverse local shape references without involving the publication compiler."""

    @staticmethod
    def references(
        definitions: Sequence[Definition],
    ) -> tuple[tuple[DefinitionId, ...], tuple[PinnedDefinitionReference, ...]]:
        """Report exact unresolved local references and immutable external targets."""
        known = {definition.id for definition in definitions}
        missing: dict[DefinitionId, None] = {}
        pins: dict[PinnedDefinitionReference, None] = {}
        for definition in definitions:
            for edge in ShapeTraversalPolicy.shape_references(body=definition.body):
                target = edge.target
                if isinstance(target, DefinitionId) and target not in known:
                    missing[target] = None
                elif isinstance(target, PinnedDefinitionReference):
                    pins[target] = None
        return tuple(missing), tuple(pins)

    @staticmethod
    def reachable(
        *, roots: Sequence[Definition], active: Sequence[Definition]
    ) -> tuple[Definition, ...]:
        """Follow local required references once, including cycles and edited endpoints."""
        available = {item.id: item for item in (*active, *roots)}
        found: dict[DefinitionId, Definition] = {}
        remaining = list(reversed(roots))
        while remaining:
            item = remaining.pop()
            if item.id in found:
                continue
            found[item.id] = item
            remaining.extend(
                available[edge.target]
                for edge in ShapeTraversalPolicy.shape_references(body=item.body)
                if isinstance(edge.target, DefinitionId) and edge.target in available
            )
        return tuple(found.values())
