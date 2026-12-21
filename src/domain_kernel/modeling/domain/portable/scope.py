"""Cross-check retained proposal, witness, question and terminal attempt inventories."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.modeling.domain.bundle_shapes import wire_shape
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.portable.integrity import invalid
from domain_kernel.modeling.domain.portable.records import TerminalAttempt
from domain_kernel.review.domain.scope import (
    REVIEWABLE_RUN_STATUSES,
    GapResolution,
    ScopeDisposition,
)
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.value_objects.attribution_selector import digest
from domain_kernel.shared.domain.value_objects.definition_support import (
    SourcedOrigin,
    has_new_witness,
)
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
    from domain_kernel.modeling.domain.portable.decisions import Index
    from domain_kernel.modeling.domain.portable.records import (
        AttemptBinding,
        ContributingScope,
        DecisionSummary,
        Disposition,
        RetainedContent,
        RetainedRevision,
    )
    from domain_kernel.modeling.domain.release_values import VisibleQuestion
    from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.source_alignment import SourceAlignment
    from domain_kernel.shared.identifiers.content_hash import ContentHash


class ContributionPolicy:
    """Derive exact occurrence bindings for both publication and detached verification."""

    @staticmethod
    def outcome_hash(*, run_id: DiscoveryRunId, attempt: TerminalAttempt) -> ContentHash:
        """Bind the entire observed terminal attempt to its run."""
        return Hashing.hash_json(
            value=("attempt-v2", run_id.value, wire_shape(hint=TerminalAttempt).render(attempt))
        )

    @staticmethod
    def gap_id(
        *, link: AttemptBinding, row: DecisionSummary, code: str, question_id: QuestionId | None
    ) -> ContentHash:
        """Identify one observation on the reviewed proposal and revision."""
        return Hashing.hash_json(
            value=(
                "gap-v2",
                link.run_id.value,
                link.version,
                link.outcome_hash.value,
                link.proposal_id.value,
                row.definition_id.value,
                row.revision,
                code,
                None if question_id is None else question_id.value,
            )
        )

    @staticmethod
    def required_proposals(
        *, item: Definition | RetainedRevision, by_subject: dict[DefinitionId, set[ProposalId]]
    ) -> set[ProposalId]:
        """Resolve local dependencies to their distinct retained occurrences."""
        return {
            proposal
            for edge in ShapeTraversalPolicy.shape_references(body=item.body)
            if isinstance(edge.target, DefinitionId) and edge.target != item.id
            for proposal in by_subject.get(edge.target, ())
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class _Judgment:
    item: RetainedRevision
    row: DecisionSummary
    link: AttemptBinding
    alignment: SourceAlignment | None
    requires_correction: bool

    def inspect(self, observation: TerminalAttempt) -> None:
        link = self.link
        outcome = ContributionPolicy.outcome_hash(run_id=link.run_id, attempt=observation)
        if (
            link.outcome_hash != outcome
            or observation.version < 1
            or observation.status not in REVIEWABLE_RUN_STATUSES
            or not observation.strategy.strip()
            or (observation.profile is not None and not observation.profile.strip())
            or len(set(observation.sources)) != len(observation.sources)
            or any(not code.strip() for code in observation.failure_codes)
        ):
            raise invalid(
                "scope_binding",
                "attempts",
                "Restore the terminal attempt inspected by this reviewer.",
            )
        if self.alignment is not None and (
            not self.alignment.evidence
            or any(
                e.source.project_id != self.item.scope.project_id
                or (e.source.source_id, e.source.revision_id) not in observation.sources
                for e in self.alignment.evidence
            )
        ):
            raise invalid("scope_binding", "sources", "Cite the reviewed occurrence sources.")
        citations = {e.id: (e.source.source_id, e.source.revision_id) for e in self.item.evidence}
        for claim in (self.item.support, *self.item.support.exceptions):
            if (
                isinstance(claim.origin, SourcedOrigin)
                and claim.origin.run_id == link.run_id
                and any(
                    citations[w.id] not in observation.sources
                    for g in claim.evidence
                    for w in g.witnesses
                )
            ):
                raise invalid(
                    "scope_binding", "sources", "Use the exact inspected source revisions."
                )

    def supports(self, gap: Disposition, *, retained: set[ProposalId]) -> bool:
        if (
            not gap.reason.strip()
            or gap.decision_id != (self.row.group_decision_id or self.row.id)
            or gap.id
            != ContributionPolicy.gap_id(
                link=self.link, row=self.row, code=gap.code, question_id=gap.question_id
            )
        ):
            return False
        if gap.question_id is not None:
            if gap.code != "question." + gap.question_id.value:
                return False
        elif not (
            gap.code == "incomplete"
            or gap.code.startswith(("failure.", "held.", "coverage.", "condition."))
        ):
            return False
        return self._resolution(gap, retained)

    def _resolution(self, gap: Disposition, retained: set[ProposalId]) -> bool:
        if gap.disposition is ScopeDisposition.EXCLUDED:
            return (
                GapResolution.permits_exclusion(
                    code=gap.code, proposal=gap.excluded_proposal, retained=retained
                )
                and gap.qualification is None
                and not gap.prior_witnesses
            )
        support = self.item.support
        if gap.excluded_proposal is not None or not support.evidence:
            return False
        if gap.disposition is ScopeDisposition.QUALIFIED:
            return not gap.prior_witnesses and gap.qualification in {
                digest(q) for q in support.qualifications
            }
        if gap.disposition is ScopeDisposition.CORRECTED:
            prior = frozenset(gap.prior_witnesses)
            return (
                self.row.action == "accept"
                and gap.qualification is None
                and bool(prior)
                and len(prior) == len(gap.prior_witnesses)
                and has_new_witness(groups=support.evidence, before=prior)
            )
        return False


def _attempts(scope: ContributingScope, judgments: list[_Judgment]) -> None:
    attempts = {a.version: a for a in scope.attempts}
    subjects = {(j.item.id, j.row.revision) for j in judgments}
    proposals = {j.link.proposal_id for j in judgments}
    if (
        len(attempts) != len(scope.attempts)
        or attempts.keys() != {j.link.version for j in judgments}
        or subjects != set(scope.retained)
        or len(scope.retained) != len(subjects)
        or proposals != set(scope.proposals)
        or len(scope.proposals) != len(proposals)
    ):
        raise invalid(
            "scope_binding",
            "retained",
            "Retain the exact subjects, proposals and terminal attempts.",
        )
    for judgment in judgments:
        judgment.inspect(attempts[judgment.link.version])


def _requirements(judgment: _Judgment, by_subject: dict[DefinitionId, set[ProposalId]]) -> None:
    required = judgment.link.required_proposals
    expected = ContributionPolicy.required_proposals(item=judgment.item, by_subject=by_subject)
    if len(required) != len(expected) or set(required) != expected:
        raise invalid(
            "required_proposal",
            "required_proposals",
            "Resolve every required proposal to a retained endpoint.",
        )


def _gaps(
    scope: ContributingScope, judgments: list[_Judgment], retained: set[ProposalId]
) -> dict[QuestionId, _Judgment]:
    gaps = {g.id: g for g in scope.gaps}
    expected = [key for j in judgments for key in j.link.gap_ids]
    if len(gaps) != len(scope.gaps) or gaps.keys() != set(expected) or len(expected) != len(gaps):
        raise invalid("gap_closure", "gaps", "Include each applicable observation exactly once.")
    attempts = {a.version: a for a in scope.attempts}
    questions: dict[QuestionId, _Judgment] = {}
    for judgment in judgments:
        observation = attempts[judgment.link.version]
        required = {f"failure.{i}.{code}" for i, code in enumerate(observation.failure_codes)}
        if not required and observation.status is RunStatus.PARTIALLY_FAILED:
            required.add("incomplete")
        seen = set[str]()
        for key in judgment.link.gap_ids:
            gap = gaps[key]
            if (
                not judgment.supports(gap, retained=retained)
                or gap.code in seen
                or (
                    (gap.code.startswith("failure.") or gap.code == "incomplete")
                    and gap.code not in required
                )
            ):
                raise invalid(
                    "gap_disposition",
                    "gaps",
                    "Resolve each gap against this revision and its witnesses.",
                )
            seen.add(gap.code)
            if gap.question_id is not None:
                if gap.question_id in questions:
                    raise invalid(
                        "question_closure", "question_id", "Use one exact reviewed question."
                    )
                questions[gap.question_id] = judgment
        if required - seen:
            raise invalid(
                "gap_closure", "gaps", "Account for every failure of the original attempt."
            )
        if judgment.requires_correction and not any(
            gaps[key].disposition is ScopeDisposition.CORRECTED for key in judgment.link.gap_ids
        ):
            raise invalid(
                "scope_closure", "attempts", "Bind an uncited attempt to its reviewed correction."
            )
    return questions


def _judgments(content: RetainedContent, index: Index) -> dict[DiscoveryRunId, list[_Judgment]]:
    grouped: dict[DiscoveryRunId, list[_Judgment]] = {}
    items = {d.id: d for d in (*content.definitions, *content.retired_definitions)}
    alignments = {a.proposal_id: a for a in content.source_alignments}
    for row in index.values():
        if row.action not in ("accept", "mapped", "local_extension"):
            continue
        item = items[row.definition_id]
        requires_correction = False
        if row.action == "accept":
            runs = {
                claim.origin.run_id
                for claim in (item.support, *item.support.exceptions)
                if isinstance(claim.origin, SourcedOrigin) and claim.origin.run_id is not None
            }
            attempted = {a.run_id for a in row.attempts}
            if len(attempted) > 1 or not runs.issubset(attempted):
                raise invalid(
                    "scope_closure",
                    "attempts",
                    "Resolve the contributing run for this review case.",
                )
            # A fresh amendment can replace every witness from the inspected run.
            requires_correction = not runs
        for link in row.attempts:
            alignment = alignments.get(link.proposal_id)
            if row.action != "accept" and (alignment is None or alignment.decision_id != row.id):
                raise invalid("mapping_binding", "attempts", "Keep only mapped source proposals.")
            grouped.setdefault(link.run_id, []).append(
                _Judgment(
                    item=item,
                    row=row,
                    link=link,
                    alignment=alignment,
                    requires_correction=requires_correction,
                )
            )
    return grouped


def check_scopes(
    *,
    content: RetainedContent,
    index: Index,
    scopes: tuple[ContributingScope, ...],
    questions: tuple[VisibleQuestion, ...],
) -> None:
    """Check that no disconnected run, private question or excluded endpoint is included."""
    grouped = _judgments(content, index)
    if len(grouped) != len(scopes) or grouped.keys() != {s.run_id for s in scopes}:
        raise invalid(
            "scope_closure", "discovery_scopes", "Include only contributing discovery runs."
        )
    proposals = {j.link.proposal_id: j.item.id for rows in grouped.values() for j in rows}
    if len(proposals) != sum(map(len, grouped.values())):
        raise invalid("scope_binding", "proposals", "Bind each proposal to one retained subject.")
    by_subject: dict[DefinitionId, set[ProposalId]] = {}
    for proposal, subject in proposals.items():
        by_subject.setdefault(subject, set()).add(proposal)
    expected: dict[QuestionId, _Judgment] = {}
    for scope in scopes:
        rows = grouped[scope.run_id]
        _attempts(scope, rows)
        for judgment in rows:
            _requirements(judgment, by_subject)
        linked = _gaps(scope, rows, set(proposals))
        if linked.keys() & expected.keys():
            raise invalid("question_closure", "question_id", "Use each question once.")
        expected.update(linked)
    if len(expected) != len(questions) or expected.keys() != {q.id for q in questions}:
        raise invalid(
            "question_closure", "nonblocking_questions", "Include only relevant reviewed questions."
        )
    for question in questions:
        row = index[question.decision_id]
        judgment = expected[question.id]
        if (
            row.definition_id != judgment.item.id
            or row.revision != judgment.row.revision
            or row.after != judgment.item.support.content_digest
        ):
            raise invalid(
                "question_closure", "decision_id", "Bind the question to its retained revision."
            )
