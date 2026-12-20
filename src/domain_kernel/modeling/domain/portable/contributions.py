"""Project the retained subjects of each inspected discovery attempt."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.bundle_shapes import wire_shape
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.portable.integrity import invalid
from domain_kernel.modeling.domain.portable.records import (
    AttemptBinding,
    ContributingScope,
    DecisionSummary,
    Disposition,
    TerminalAttempt,
)
from domain_kernel.review.domain.scope import ScopeDisposition, scope_digest
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.value_objects.attribution_selector import digest
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
    from domain_kernel.modeling.domain.snapshots import DecisionRecord
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
    from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
    from domain_kernel.review.domain.models import ReviewCase
    from domain_kernel.review.domain.scope import DiscoveryScope, ImpactAssessment
    from domain_kernel.shared.domain.entities.definition import Definition


def _attempt(run: DiscoveryScope) -> TerminalAttempt:
    observed = run.outcome
    if observed.discovery_id is None:
        raise invalid("scope_binding", "discovery_id", "Inspect a complete terminal draft.")
    return TerminalAttempt(
        version=observed.version,
        status=observed.status,
        discovery_id=observed.discovery_id,
        reconciliation_id=observed.reconciliation_id,
        profile=observed.profile,
        strategy=observed.strategy,
        instructions=observed.instructions,
        sources=tuple(
            sorted(
                ((s.source_id, s.revision_id) for s in observed.sources),
                key=lambda p: (p[0].value, p[1].value),
            )
        ),
        failure_codes=tuple(f.code for f in observed.failures),
    )


@dataclass(slots=True, kw_only=True)
class _Run:
    attempts: dict[int, TerminalAttempt] = field(default_factory=dict)
    retained: set[tuple[DefinitionId, int]] = field(default_factory=set)
    proposals: set[ProposalId] = field(default_factory=set)
    gaps: list[Disposition] = field(default_factory=list)


@dataclass(slots=True, kw_only=True)
class Contributions:
    """Collect a release-local union of the observed attempts, occurrences and gaps."""

    cases: dict[ReviewCaseId, ReviewCase]
    records: dict[DecisionId, DecisionRecord]
    questions: dict[QuestionId, DefinitionId] = field(default_factory=dict)
    _runs: dict[DiscoveryRunId, _Run] = field(default_factory=dict)

    def _gap(
        self,
        assessment: ImpactAssessment,
        row: DecisionSummary,
        item: Definition,
        link: AttemptBinding,
    ) -> Disposition:
        gap = assessment.gap
        qualification = assessment.qualification
        if gap.question_id is not None:
            self.questions[gap.question_id] = item.id
        prior = ()
        if assessment.disposition is ScopeDisposition.QUALIFIED and item.support is not None:
            values = tuple(digest(q) for q in item.support.qualifications)
            if qualification is None and len(values) == 1:
                qualification = values[0]
        if assessment.disposition is ScopeDisposition.CORRECTED:
            case = self.cases[row.case_id]
            original = case.proposed_support
            prior = (
                tuple(e.id for e in case.evidence)
                if original is None
                else tuple(w.id for g in original.evidence if g.selected for w in g.witnesses)
            )
        identity = Hashing.hash_json(
            value=(
                "gap-v2",
                link.run_id.value,
                link.version,
                link.outcome_hash.value,
                link.proposal_id.value,
                item.id.value,
                row.revision,
                gap.code,
                None if gap.question_id is None else gap.question_id.value,
            )
        )
        return Disposition(
            id=identity,
            decision_id=row.group_decision_id or row.id,
            code=gap.code,
            disposition=assessment.disposition,
            reason=assessment.reason,
            excluded_proposal=assessment.excluded_proposal,
            qualification=qualification,
            question_id=gap.question_id,
            prior_witnesses=prior,
        )

    def bind(self, row: DecisionSummary, item: Definition) -> DecisionSummary:
        """Attach only the occurrences committed by this leaf of a coordinated decision."""
        if row.action not in ("accept", "mapped", "local_extension"):
            return row
        record = self.records[row.id]
        owner = self.records.get(row.group_decision_id or row.id)
        if owner is None:
            raise invalid("group_binding", "decision_id", "Resolve the coordinated review.")
        review = self.cases[owner.case_id].review
        if scope_digest(review) != owner.scope_digest or (
            review is not None and review.decision_id != owner.id
        ):
            raise invalid("scope_binding", "review", "Restore the original reviewed scope.")
        if review is None:
            return row
        links: list[AttemptBinding] = []
        for run in review.runs:
            if (item.id, row.revision) not in run.retained:
                continue
            observed = _attempt(run)
            run_id = run.outcome.run_id
            outcome_hash = Hashing.hash_json(
                value=(
                    "attempt-v2",
                    run_id.value,
                    wire_shape(hint=TerminalAttempt).render(observed),
                )
            )
            for key in record.proposal_ids:
                if key not in run.proposals:
                    continue
                capture = self._runs.setdefault(run_id, _Run())
                if capture.attempts.setdefault(observed.version, observed) != observed:
                    raise invalid(
                        "scope_binding", "attempts", "Resolve conflicting discovery outcomes."
                    )
                capture.retained.add((item.id, row.revision))
                capture.proposals.add(key)
                link = AttemptBinding(
                    run_id=run_id,
                    version=observed.version,
                    outcome_hash=outcome_hash,
                    proposal_id=key,
                    required_proposals=(),
                    gap_ids=(),
                )
                gaps = tuple(
                    self._gap(a, row, item, link)
                    for a in review.assessments
                    if a.gap in run.gaps and (not a.gap.subjects or item.id in a.gap.subjects)
                )
                capture.gaps.extend(gaps)
                links.append(replace(link, gap_ids=tuple(g.id for g in gaps)))
        return replace(row, attempts=tuple(links))

    @staticmethod
    def dependencies(
        rows: list[DecisionSummary], items: dict[DefinitionId, Definition]
    ) -> list[DecisionSummary]:
        """Resolve local references to the exact retained source occurrences."""
        subjects: dict[DefinitionId, set[ProposalId]] = {}
        for row in rows:
            subjects.setdefault(row.definition_id, set()).update(
                a.proposal_id for a in row.attempts
            )
        result: list[DecisionSummary] = []
        for row in rows:
            required = {
                p
                for edge in ShapeTraversalPolicy.shape_references(
                    body=items[row.definition_id].body
                )
                if isinstance(edge.target, DefinitionId) and edge.target != row.definition_id
                for p in subjects.get(edge.target, ())
            }
            result.append(
                replace(
                    row,
                    attempts=tuple(
                        replace(a, required_proposals=tuple(required)) for a in row.attempts
                    ),
                )
            )
        return result

    def scopes(self) -> tuple[ContributingScope, ...]:
        """Finalize the inventory before canonical ordering."""
        return tuple(
            ContributingScope(
                run_id=key,
                attempts=tuple(run.attempts.values()),
                retained=tuple(run.retained),
                proposals=tuple(run.proposals),
                gaps=tuple(run.gaps),
            )
            for key, run in self._runs.items()
        )
