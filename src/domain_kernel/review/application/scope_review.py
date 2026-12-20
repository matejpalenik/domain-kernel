"""Load exact review inputs inside the existing model transaction."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.protocols.discovery_transaction import DiscoveryTransaction
from domain_kernel.discovery.application.protocols.extraction_transaction import (
    ExtractionTransaction,
)
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.modeling.application.dependencies import DependencyTransaction
from domain_kernel.review.application.source_review import source_decisions
from domain_kernel.review.domain.decisions import (
    ApproveLocalExtension,
    Defer,
    EditDefinition,
    Exclude,
    MapToDefinition,
    MapToReference,
)
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.occurrences import effective_occurrences
from domain_kernel.review.domain.scope import (
    DependencyClosure,
    DiscoveryScope,
    ReviewClosure,
    ScopeDisposition,
    ScopedReview,
)
from domain_kernel.review.domain.scope_policy import ObservationPolicy, ReviewSubject
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.value_objects.attribution_selector import digest
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.stale_state_error import StaleStateError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
    from domain_kernel.discovery.domain.value_objects.discovery_outcome import DiscoveryOutcome
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.review.application.ports import DefinitionRepository, ReviewRepository
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.models import DecisionRecord, ReviewCase, ReviewImpact
    from domain_kernel.review.domain.scope import ImpactAssessment, ReviewGap
    from domain_kernel.shared.application.protocols.transaction_manager import TransactionManager
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class ScopeReview:
    """Calculate the same prospective scope for leaf and coordinated review."""

    transaction: TransactionManager
    reviews: ReviewRepository
    definitions: DefinitionRepository

    async def _questions(self, case: ReviewCase) -> tuple[ReviewCase, ...]:
        cursor = None
        found: list[ReviewCase] = []
        while True:
            page = await self.reviews.list(
                scope=case.scope,
                run_id=case.run_id,
                kind=CaseKind.QUESTION,
                status=None,
                limit=100,
                cursor=cursor,
            )
            found.extend(
                item
                for item in page.items
                if item.reconciliation_id == case.reconciliation_id and item.question is not None
            )
            cursor = page.next_cursor
            if cursor is None:
                return tuple(sorted(found, key=lambda item: item.id.value))

    async def _run(self, case: ReviewCase) -> DiscoveryRun:
        if case.run_id is None or not isinstance(self.transaction, DiscoveryTransaction):
            raise MissingCapabilityError(message="Configure discovery checkpoint persistence.")
        return await self.transaction.discovery_runs.get(scope=case.scope, run_id=case.run_id)

    async def inspect(
        self, case: ReviewCase, *, members: Sequence[ReviewCase] | None = None
    ) -> ReviewCase:
        """Capture initial guards for submission and recompute them on detached reads."""
        if case.status not in (CaseStatus.PENDING, CaseStatus.DEFERRED):
            return case
        subjects: Sequence[ReviewCase] = (case,) if members is None else members
        if case.members and members is None:
            subjects = tuple(
                [
                    await self.reviews.get(scope=case.scope, case_id=item.case_id, version=None)
                    for item in case.members
                ]
            )
        facts: list[object] = []
        for subject in subjects:
            if subject.discovery_id is not None:
                run = await self._run(subject)
                facts.append(
                    (
                        run.snapshot.version,
                        run.snapshot.status,
                        run.snapshot.failures,
                        await self._questions(subject),
                    )
                )
        if not case.members and case.definitions:
            facts.extend(await self._dependencies(case))
        if not facts:
            return case if case.inspection is None else replace(case, inspection=None)
        return replace(case, inspection=digest((case.scope, case.id, case.version, tuple(facts))))

    async def _dependencies(self, case: ReviewCase) -> tuple[object, ...]:
        """Guard the selected dependency revisions and relevant unresolved cases."""
        if not ShapeTraversalPolicy.shape_references(body=case.definitions[0].body):
            return ()
        active = await self.definitions.active(scope=case.scope)
        required = DependencyClosure.reachable(roots=case.definitions[:1], active=active)
        missing, pins = DependencyClosure.references(required)
        open_cases = await self._unresolved(case, missing)
        facts: list[object] = list(required[1:])
        facts.extend((item.id, item.version, item.status, item.question) for item in open_cases)
        if pins and isinstance(self.transaction, DependencyTransaction):
            selected = await self.transaction.dependencies.selected(scope=case.scope)
            facts.append(tuple(pin for pin in pins if pin.model in selected))
        return tuple(facts)

    async def _unresolved(
        self, case: ReviewCase, missing: tuple[DefinitionId, ...]
    ) -> tuple[ReviewCase, ...]:
        """Keep private cases out of the selected inventory unless a required endpoint is absent."""
        if not missing:
            return ()
        found: list[ReviewCase] = []
        cursor = None
        while True:
            page = await self.reviews.list(
                scope=case.scope, kind=None, status=None, limit=100, cursor=cursor
            )
            found.extend(
                item
                for item in page.items
                if item.status in (CaseStatus.PENDING, CaseStatus.DEFERRED)
                and item.definitions
                and item.definitions[0].id in missing
            )
            cursor = page.next_cursor
            if cursor is None:
                return tuple(sorted(found, key=lambda item: item.id.value))

    async def current(self, inspected: ReviewCase) -> ReviewCase:
        """Compare against fresh heads, even when the case version did not advance."""
        stored = await self.reviews.get(scope=inspected.scope, case_id=inspected.id, version=None)
        if await self.inspect(stored) != inspected:
            if stored.relationship_endpoint_definitions:
                stored.require_current_endpoints(
                    active=await self.definitions.active(scope=stored.scope),
                    proposed=stored.definitions,
                )
            raise StaleStateError(
                message="Reload and inspect the current review case and dependencies."
            )
        return stored

    async def evaluate(
        self,
        *,
        case: ReviewCase,
        decision: ReviewAction,
        impact: ReviewImpact,
        subjects: Sequence[tuple[ReviewCase, ReviewAction]],
        proofs: tuple[DecisionRecord, ...] = (),
    ) -> ReviewImpact:
        """Combine shape checks with only the runs that contribute to the proposal."""
        roots = [item for change in impact.definition_changes for item in change.after]
        by_run: dict[DiscoveryRunId, list[ReviewSubject]] = {}
        selected = tuple(
            ReviewSubject.from_decision(case=item, action=action) for item, action in subjects
        )
        for subject in selected:
            if (
                isinstance(subject.action, (MapToDefinition, MapToReference, ApproveLocalExtension))
                and subject.definition is not None
            ):
                roots.append(subject.definition)
            item = subject.case
            if item.discovery_id is not None and item.run_id is not None:
                by_run.setdefault(item.run_id, []).append(subject)
        active = await self.definitions.active(scope=case.scope) if roots else ()
        retained = DependencyClosure.reachable(roots=roots, active=active)
        support = tuple(
            subject.support
            for subject in selected
            if subject.retains and subject.support is not None
        )
        blockers = list(impact.blockers)
        blockers.extend(
            Issue(
                code="unresolved_support",
                path=("review", subject.case.id.value),
                message="Resolve unknown or contested limits before retaining the assertion.",
            )
            for subject in selected
            if subject.retains and subject.unresolved
        )
        judgment = (
            digest(
                (
                    case,
                    decision,
                    retained,
                    support,
                    impact.changes,
                    tuple(proof.id for proof in proofs),
                )
            )
            if by_run
            else None
        )
        runs: list[DiscoveryScope] = []
        for members in by_run.values():
            positive = tuple(member for member in members if member.retains)
            scope = await self._scope(
                members=positive or members,
                retained=retained,
                judgment=judgment,
            )
            if scope is None:
                if positive:
                    blockers.append(
                        Issue(
                            code="discovery_not_ready",
                            path=("discovery",),
                            message="Inspect the terminal outcome matching the aligned draft.",
                        )
                    )
                continue
            runs.append(scope)
            if positive:
                blockers.extend(
                    Issue(
                        code="impact_assessment_required",
                        path=self._assessment_path(scope, gap),
                        message="Assess this unresolved matter against the retained scope.",
                    )
                    for gap in scope.gaps
                )
        prior = await self._applicable_history(case=case, retained=retained, active=active)
        missing, pins = DependencyClosure.references(retained)
        unresolved = await self._unresolved(case, missing)
        relevant = [
            item.id for item in (case, *(subject.case for subject in selected), *prior, *unresolved)
        ]
        relevant.extend(proof.case_id for proof in proofs)
        previous = tuple(item.review for item in prior if item.review is not None)
        contributing = (*runs, *(run for review in previous for run in review.runs))
        questions = [
            gap.question_id
            for run in contributing
            for gap in run.gaps
            if gap.question_id is not None
        ]
        questions.extend(item.question.id for item in unresolved if item.question is not None)
        closure = ReviewClosure(
            definitions=retained,
            missing_definition_ids=missing,
            pins=pins,
            support=support,
            case_ids=tuple(dict.fromkeys(relevant)),
            decision_ids=self._authority(retained=retained, active=active, proofs=proofs),
            scope_decision_ids=tuple(review.decision_id for review in previous),
            question_ids=tuple(dict.fromkeys(questions)),
            run_ids=tuple(dict.fromkeys(run.outcome.run_id for run in contributing)),
        )
        inspected = replace(
            impact,
            case=case,
            decision=decision,
            closure=closure,
            runs=tuple(runs),
            blockers=blockers,
        )
        return replace(inspected, binding=digest(inspected))

    @staticmethod
    def _authority(
        *,
        retained: Sequence[Definition],
        active: Sequence[Definition],
        proofs: Sequence[DecisionRecord],
    ) -> tuple[DecisionId, ...]:
        """A proposed revision cannot borrow its predecessor's approval."""
        current = {item.id: item for item in active}
        authority = [proof.id for proof in proofs]
        for item in retained:
            if current.get(item.id) != item:
                continue
            if item.support is None:
                authority.extend(item.decision_ids[-1:])
            else:
                authority.extend(d.id for d in item.support.decisions)
        return tuple(dict.fromkeys(authority))

    @staticmethod
    def verify_preview(preview: ReviewImpact) -> None:
        """Reject a modified detached judgment before attempting even a keyed retry."""
        if preview.binding != digest(replace(preview, binding=None)):
            raise InvalidDecisionError(message="Use the original inspected preview.")

    async def _applicable_history(
        self, *, case: ReviewCase, retained: Sequence[Definition], active: Sequence[Definition]
    ) -> tuple[ReviewCase, ...]:
        """Select only current approvals or mappings needed by the exact revisions."""
        current = {item.id: item for item in active}
        selected = {(item.id, item.revision) for item in retained if current.get(item.id) == item}
        if not selected:
            return ()
        prior = await self._candidates(case=case, selected=selected)
        if not prior:
            return ()
        authorities = {identity for item in retained for identity in item.decision_ids[-1:]}
        if any(item.proposal_ids or item.members for item in prior):
            effective = effective_occurrences(
                decisions=await source_decisions(repository=self.reviews, scope=case.scope)
            )
            authorities.update(
                item.decision_id
                for item in effective.values()
                if item.decision_id is not None
                and (item.definition_id, item.definition_revision) in selected
            )
        applicable: list[ReviewCase] = []
        for item in prior:
            if item.review is None:
                continue
            if item.review.decision_id in authorities:
                applicable.append(item)
            elif item.members:
                receipt = await self.reviews.receipt(
                    scope=case.scope, decision_id=item.review.decision_id
                )
                if authorities.intersection(receipt.member_decision_ids):
                    applicable.append(item)
        return tuple(sorted(applicable, key=lambda item: item.id.value))

    async def _candidates(
        self, *, case: ReviewCase, selected: set[tuple[DefinitionId, int]]
    ) -> tuple[ReviewCase, ...]:
        """Collect potential scoped decisions without selecting unrelated explanations."""
        prior: list[ReviewCase] = []
        cursor = None
        while True:
            page = await self.reviews.list(
                scope=case.scope, kind=None, status=CaseStatus.RESOLVED, limit=100, cursor=cursor
            )
            for item in page.items:
                if item.review is None or item.superseded_by_decision_id is not None:
                    continue
                if any(selected.intersection(run.retained) for run in item.review.runs):
                    prior.append(item)
            cursor = page.next_cursor
            if cursor is None:
                return tuple(prior)

    @staticmethod
    def _outcome(run: DiscoveryRun, members: Sequence[ReviewSubject]) -> DiscoveryOutcome | None:
        """Only corrections can use the exact earlier attempt that produced their occurrences."""
        current = run.outcome()
        if current is None or any(item.case.reconciliation_id is None for item in members):
            return None
        required = {(item.case.discovery_id, item.case.reconciliation_id) for item in members}
        pairs = {(current.discovery_id, current.reconciliation_id)}
        if run.schema_version is None:
            pairs.update((task.draft_id, task.alignment_id) for task in run.tasks)
        if required <= pairs:
            return current
        if all(item.case.correction_of_decision_id is not None for item in members):
            for prior in reversed(run.previous_outcomes):
                if required == {(prior.discovery_id, prior.reconciliation_id)}:
                    return prior
        return None

    async def _scope(
        self,
        *,
        members: Sequence[ReviewSubject],
        retained: tuple[Definition, ...],
        judgment: ContentHash | None,
    ) -> DiscoveryScope | None:
        case = members[0].case
        run = await self._run(case)
        outcome = self._outcome(run, members)
        if outcome is None or outcome.status not in (
            RunStatus.PARTIALLY_FAILED,
            RunStatus.READY_TO_PREPARE,
            RunStatus.NEEDS_REVIEW,
        ):
            return None
        if not isinstance(self.transaction, ExtractionTransaction):
            raise MissingCapabilityError(message="Configure discovery draft persistence.")
        policy = ObservationPolicy(judgment=digest((judgment, outcome)), members=tuple(members))
        gaps = [
            policy.incomplete(code=f"failure.{i}.{failure.code}", detail=failure.message)
            for i, failure in enumerate(outcome.failures)
        ]
        if outcome.status is RunStatus.PARTIALLY_FAILED and not gaps:
            gaps.append(policy.incomplete(code="incomplete", detail="Discovery was incomplete."))
        for draft_id in dict.fromkeys(item.case.discovery_id for item in members):
            if draft_id is None:
                return None
            draft = await self.transaction.extraction.draft(identifier=draft_id, scope=case.scope)
            if draft.run_id != case.run_id or draft.scope != case.scope:
                raise StaleStateError(message="Inspect the exact contributing draft.")
            gaps.extend(policy.draft_gaps(draft=draft))
        alignments = {item.case.reconciliation_id: item.case for item in members}
        for aligned in alignments.values():
            gaps.extend(policy.questions(cases=await self._questions(aligned)))
        gaps.extend(
            policy.questions(
                cases=tuple(
                    member.case for member in members if member.case.status is CaseStatus.DEFERRED
                )
            )
        )
        retained_ids = {item.definition.id for item in members if item.definition is not None}
        return DiscoveryScope(
            outcome=outcome,
            previous=tuple(
                item for item in run.previous_outcomes if item.version < outcome.version
            ),
            proposals=tuple(dict.fromkeys(p for item in members for p in item.case.proposal_ids)),
            retained=tuple(
                (item.id, item.revision) for item in retained if item.id in retained_ids
            ),
            gaps=tuple(dict.fromkeys(gaps)),
        )

    async def authorize(
        self,
        *,
        impact: ReviewImpact,
        preview: ReviewImpact | None,
        assessments: tuple[ImpactAssessment, ...],
        identity: DecisionId,
        actor: str,
    ) -> ScopedReview | None:
        """Check exact inspected facts before making any authoritative change."""
        if (
            preview is not None
            and replace(
                impact, workspace_revision=preview.workspace_revision, binding=preview.binding
            )
            != preview
        ):
            raise StaleStateError(message="Inspect the current decision effects again.")
        if impact.case is None or impact.closure is None:
            raise InvalidDecisionError(message="Require an inspected case.")
        if preview is None and isinstance(impact.decision, (EditDefinition, MapToDefinition)):
            self._check_dependencies(impact.case, impact.decision)
        closure = impact.closure
        if isinstance(self.transaction, DiscoveryTransaction):
            for run in sorted(impact.runs, key=lambda item: item.outcome.run_id.value):
                # A correction assesses a historical attempt, but inspection guards the live head.
                head = await self.transaction.discovery_runs.get(
                    scope=impact.case.scope, run_id=run.outcome.run_id
                )
                await self.transaction.discovery_runs.guard(
                    scope=impact.case.scope,
                    run_id=run.outcome.run_id,
                    version=head.snapshot.version,
                )
        stored = await self.current(impact.case)
        # Replay needs the inspected value even when the last dependency disappeared.
        if not (
            impact.runs
            or assessments
            or stored.inspection
            or impact.case.inspection
            or closure.scope_decision_ids
        ):
            return None
        review = ScopedReview(
            decision_id=identity,
            actor=actor,
            runs=impact.runs,
            assessments=assessments,
            inspection=impact.case.inspection,
            revisions=tuple((item.id, item.revision) for item in closure.definitions),
            case_ids=closure.case_ids,
            required_decision_ids=closure.decision_ids,
            scope_decision_ids=closure.scope_decision_ids,
            question_ids=closure.question_ids,
            pins=closure.pins,
        )
        self._check_assessments(impact=impact, assessments=assessments)
        await self._check_evidence(impact=impact, assessments=assessments)
        return review

    async def _check_evidence(
        self, *, impact: ReviewImpact, assessments: tuple[ImpactAssessment, ...]
    ) -> None:
        if impact.case is None or impact.closure is None:
            raise InvalidDecisionError(message="Require an inspected case.")
        closure = impact.closure
        for assessment in assessments:
            if assessment.qualification is not None and assessment.qualification not in {
                digest(q) for support in closure.support for q in support.qualifications
            }:
                raise InvalidDecisionError(
                    message="Select a qualification from the inspected support."
                )
            if assessment.excluded_proposal is None:
                continue
            for selected in impact.runs:
                if assessment.gap not in selected.gaps:
                    continue
                draft_id = selected.outcome.discovery_id
                if draft_id is None or not isinstance(self.transaction, ExtractionTransaction):
                    raise InvalidDecisionError(message="Inspect the contributing discovery draft.")
                draft = await self.transaction.extraction.draft(
                    identifier=draft_id, scope=impact.case.scope
                )
                if (
                    assessment.excluded_proposal not in {p.id for p in draft.proposals}
                    or assessment.excluded_proposal in selected.proposals
                ):
                    raise InvalidDecisionError(
                        message="Exclude a distinct proposal from this exact draft."
                    )

    @staticmethod
    def _check_dependencies(case: ReviewCase, decision: EditDefinition | MapToDefinition) -> None:
        """Direct decisions can reuse only references guarded by the original proposal."""
        body = decision.definition.body if isinstance(decision, MapToDefinition) else decision.body
        if body is None:
            return
        inspected = {
            edge.target
            for edge in ShapeTraversalPolicy.shape_references(body=case.definitions[0].body)
        }
        if any(
            edge.target not in inspected
            for edge in ShapeTraversalPolicy.shape_references(body=body)
        ):
            raise InvalidDecisionError(
                message="Use a current preview to inspect the new dependencies."
            )

    @staticmethod
    def _assessment_path(run: DiscoveryScope, gap: ReviewGap) -> tuple[str, ...]:
        """Identify a gap within the specific run selected for assessment."""
        return ("discovery", run.outcome.run_id.value, gap.code)

    @staticmethod
    def _check_assessments(
        *, impact: ReviewImpact, assessments: tuple[ImpactAssessment, ...]
    ) -> None:
        """Validate all required choices and forbid dispositions on unrelated actions."""
        required = {
            issue.path for issue in impact.blockers if issue.code == "impact_assessment_required"
        }
        if required:
            if {item.gap for item in assessments} != {
                gap
                for run in impact.runs
                for gap in run.gaps
                if ScopeReview._assessment_path(run, gap) in required
            }:
                raise InvalidDecisionError(
                    message="Assess all applicable unresolved matters.", issues=impact.blockers
                )
            for assessment in assessments:
                if not ScopeReview._resolved(assessment=assessment):
                    raise InvalidDecisionError(
                        message="Resolve material gaps with current supported meaning.",
                        issues=impact.blockers,
                    )
        elif assessments:
            allowed = None
            if isinstance(impact.decision, Defer):
                allowed = ScopeDisposition.DEFERRED
            elif isinstance(impact.decision, Exclude):
                allowed = ScopeDisposition.EXCLUDED
            if any(item.disposition is not allowed for item in assessments):
                raise InvalidDecisionError(
                    message="Use dispositions consistent with this decision."
                )

    @staticmethod
    def _resolved(*, assessment: ImpactAssessment) -> bool:
        if assessment.disposition is ScopeDisposition.DEFERRED:
            return False
        if assessment.disposition is ScopeDisposition.EXCLUDED:
            return not assessment.gap.material
        return assessment.disposition in assessment.gap.supported
