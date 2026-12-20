"""Determine the impact of recorded observations on the proposed retained revisions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from domain_kernel.review.domain.decisions import (
    AcceptChanges,
    ApproveLocalExtension,
    ConfirmStatement,
    EditDefinition,
    MapToDefinition,
    MapToReference,
)
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.models import corrected_case
from domain_kernel.review.domain.scope import ReviewGap, ScopeDisposition
from domain_kernel.shared.domain.value_objects.definition_support import QualificationKind

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.value_objects.schema_observation import SchemaObservation
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.models import ReviewCase
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.definition_support import (
        ProposedSupport,
        WitnessGroup,
    )
    from domain_kernel.shared.identifiers.content_hash import ContentHash
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewSubject:
    """An occurrence or authored revision with its own applicable support."""

    case: ReviewCase
    action: ReviewAction
    definition: Definition | None
    support: ProposedSupport | None

    @classmethod
    def from_decision(cls, *, case: ReviewCase, action: ReviewAction) -> ReviewSubject:
        """Map support to the selected target, including an edited proposal."""
        effective = corrected_case(case=case, decision=action)
        target = effective.definitions[0] if effective.definitions else None
        support = effective.proposed_support
        if isinstance(action, MapToDefinition):
            target = action.definition
            support = target.support
        elif isinstance(action, MapToReference):
            target = action.local_definition
            support = target.support
        elif isinstance(action, ApproveLocalExtension) and target is not None:
            support = target.support
        return cls(case=case, action=action, definition=target, support=support)

    @property
    def retains(self) -> bool:
        """Only positive actions introduce new authority into a reviewed subset."""
        return isinstance(
            self.action,
            (
                AcceptChanges,
                EditDefinition,
                MapToDefinition,
                MapToReference,
                ConfirmStatement,
                ApproveLocalExtension,
            ),
        )

    @property
    def unresolved(self) -> bool:
        """An explicit conflict or unknown limit needs a new, supported interpretation."""
        support = self.support
        return support is not None and any(
            limit.kind in (QualificationKind.UNKNOWN, QualificationKind.CONTESTED)
            for item in (support, *support.exceptions)
            for limit in item.qualifications
        )

    def supports(self, disposition: ScopeDisposition) -> bool:
        """A different member's evidence or an unrelated edit cannot discharge this gap."""
        support = self.support
        if (
            support is None
            or self.unresolved
            or not any(group.selected for group in support.evidence)
        ):
            return False
        if disposition is ScopeDisposition.QUALIFIED:
            return bool(support.qualifications)
        if disposition is not ScopeDisposition.CORRECTED or not isinstance(
            self.action, EditDefinition
        ):
            return False
        original = self.case.proposed_support
        before = (
            {
                witness.id
                for group in original.evidence
                if group.selected
                for witness in group.witnesses
            }
            if original is not None
            else {item.id for item in self.case.evidence}
        )
        return self.has_new_witness(groups=support.evidence, before=before)

    @staticmethod
    def has_new_witness(
        *, groups: tuple[WitnessGroup, ...], before: Collection[EvidenceId]
    ) -> bool:
        """Only newly selected evidence can substantiate a correction."""
        return any(
            witness.id not in before
            for group in groups
            if group.selected
            for witness in group.witnesses
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservationPolicy:
    """Keep automatic observations distinct from the chosen human disposition."""

    judgment: ContentHash
    members: tuple[ReviewSubject, ...]

    def _gap(self, *, code: str, detail: str, affected: Sequence[ReviewSubject] = ()) -> ReviewGap:
        subjects = affected or self.members
        eligible = tuple(
            choice
            for choice in (ScopeDisposition.QUALIFIED, ScopeDisposition.CORRECTED)
            if all(member.supports(choice) for member in subjects)
        )
        return ReviewGap(
            judgment=self.judgment,
            code=code,
            detail=detail,
            material=bool(affected),
            subjects=self._ids(subjects),
            supported=eligible,
        )

    @staticmethod
    def _ids(subjects: Sequence[ReviewSubject]) -> tuple[DefinitionId, ...]:
        return tuple(
            dict.fromkeys(
                member.definition.id for member in subjects if member.definition is not None
            )
        )

    def questions(self, *, cases: Sequence[ReviewCase]) -> tuple[ReviewGap, ...]:
        """Retain unresolved questions and their exact evidence correspondence."""
        gaps: list[ReviewGap] = []
        for case in cases:
            question = case.question
            if question is None or case.status not in (CaseStatus.PENDING, CaseStatus.DEFERRED):
                continue
            witnesses = {item.id for item in question.evidence}
            affected = tuple(
                member
                for member in self.members
                if member.case.id == case.id
                or (
                    question.required
                    and any(
                        item.id in witnesses
                        for item in (
                            *member.case.evidence,
                            *(member.definition.evidence if member.definition else ()),
                        )
                    )
                )
            )
            gap = self._gap(
                code=f"question.{question.id.value}", detail=question.text, affected=affected
            )
            gaps.append(replace(gap, question_id=question.id))
        return tuple(gaps)

    def draft_gaps(self, *, draft: DiscoveryDraft) -> tuple[ReviewGap, ...]:
        """Preserve held comparisons, omitted coverage and observed limits on each subject."""
        gaps = [
            self._gap(code=f"held.{item.claim_id}", detail=item.reason)
            for item in draft.held_relationships
        ]
        gaps.extend(
            self._gap(
                code=f"coverage.{window.evidence.id.value}.{window.start}",
                detail=window.reason or "Incomplete coverage.",
            )
            for coverage in draft.coverage
            for window in coverage.windows
            if not window.completed
        )
        for member in self.members:
            if member.case.discovery_id != draft.id:
                continue
            gaps.extend(
                self._gap(
                    code=f"condition.{observation.id}",
                    detail=" · ".join(
                        (observation.modality, observation.applicability, *observation.qualifiers)
                    ),
                    affected=(member,),
                )
                for observation in self._observations(draft=draft, subject=member)
                if observation.qualifiers
                or observation.modality in ("suspected", "negated", "assumed")
            )
        return tuple(gaps)

    @staticmethod
    def _observations(
        *, draft: DiscoveryDraft, subject: ReviewSubject
    ) -> tuple[SchemaObservation, ...]:
        if subject.case.schema_review is not None:
            return subject.case.schema_review.observations
        if subject.definition is None:
            return ()
        witnesses = {item.id for item in subject.definition.evidence}
        return tuple(
            item
            for proposal in draft.proposals
            if proposal.schema_review is not None
            and any(e.id in witnesses for e in proposal.evidence)
            for item in proposal.schema_review.observations
        )

    def incomplete(self, *, code: str, detail: str) -> ReviewGap:
        """Require an explicit assessment when the impact of a failed check is unknown."""
        return self._gap(code=code, detail=detail)
