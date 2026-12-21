"""Select the judgments that authorize the retained revisions and their occurrences."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.errors.invalid_bundle_error import InvalidBundleError
from domain_kernel.modeling.domain.portable.bundle import review_digest
from domain_kernel.modeling.domain.portable.contributions import Contributions
from domain_kernel.modeling.domain.portable.decisions import check_decisions, decision_index
from domain_kernel.modeling.domain.portable.integrity import invalid
from domain_kernel.modeling.domain.portable.records import DecisionSummary, GroupSummary
from domain_kernel.modeling.domain.portable.scope import check_scopes
from domain_kernel.modeling.domain.snapshot_integrity import candidate_digest, portable_candidate
from domain_kernel.modeling.domain.snapshots import Candidate, DecisionRecord, VisibleQuestion
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.enums.reference_disposition_kind import ReferenceDispositionKind

if TYPE_CHECKING:
    from datetime import datetime

    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.reference_packs.domain.packs import ReferencePack
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
    from domain_kernel.review.domain.models import ReviewCase
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.definition_support import SupportDecision
    from domain_kernel.shared.identifiers.content_hash import ContentHash


def _missing() -> InvalidBundleError:
    return invalid("decision_binding", "review", "Restore the inspected review for this revision.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewSelection:
    """Resolve receipts through the exact stored histories without exporting private cases."""

    cases: dict[ReviewCaseId, ReviewCase]
    decisions: dict[DecisionId, DecisionRecord]

    def pending_required(self, *, candidate: Candidate) -> int:
        """Count open requirements on current subjects, excluding superseded approvals."""
        subjects = {
            row.case_id for row in candidate.decision_summaries if row.action != "prior_accept"
        }
        return sum(
            case.confirmation_subject_id in subjects
            and case.status in (CaseStatus.PENDING, CaseStatus.DEFERRED)
            and any(
                requirement.required and requirement.applies_to(pack=candidate.reference_pack)
                for requirement in case.requirements
            )
            for case in self.cases.values()
        )

    def _record(self, key: DecisionId) -> DecisionRecord:
        result = self.decisions.get(key)
        if result is None or result.case_id not in self.cases:
            raise _missing()
        return result

    def _summary(
        self,
        record: DecisionRecord,
        item: Definition,
        *,
        action: str,
        after: ContentHash | None,
        before: ContentHash | None = None,
    ) -> DecisionSummary:
        if action not in ("retire", "mapped", "local_extension", "keep_nonblocking_question"):
            raise _missing()
        return DecisionSummary(
            id=record.id,
            case_id=record.case_id,
            case_version=record.case_version,
            definition_id=item.id,
            revision=item.revision,
            actor=record.actor,
            at=record.recorded_at,
            action=action,
            before=before,
            after=after,
            reason=record.action.reason,
            supersedes=None,
            confirmation_evidence=(),
            attempts=(),
            group_decision_id=record.group_decision_id,
        )

    def _receipt(
        self, item: Definition, receipt: SupportDecision, *, prior: bool
    ) -> DecisionSummary:
        record = self._record(receipt.id)
        if (
            record.case_id != receipt.case_id
            or record.case_version != receipt.case_version
            or record.actor != receipt.actor
            or record.recorded_at != receipt.at
            or record.action.reason != receipt.reason
            or item.support is None
            or receipt.action not in ("accept", "confirm_statement")
        ):
            raise _missing()
        return DecisionSummary(
            id=receipt.id,
            case_id=receipt.case_id,
            case_version=receipt.case_version,
            definition_id=item.id,
            revision=item.support.revision,
            actor=receipt.actor,
            at=receipt.at,
            action="prior_accept" if prior else receipt.action,
            before=receipt.before,
            after=receipt.after,
            reason=None if prior else receipt.reason,
            supersedes=receipt.supersedes,
            confirmation_evidence=receipt.confirmation_evidence,
            attempts=(),
            group_decision_id=None if prior else record.group_decision_id,
        )

    def _lineage(self, item: Definition) -> list[DecisionSummary]:
        support = item.support
        if support is None:
            raise _missing()
        current = {d.id: self._receipt(item, d, prior=False) for d in support.decisions}
        history = reversed(item.decision_ids)
        rows: list[DecisionSummary] = []
        for key in history:
            if key in current:
                rows.append(current[key])
                continue
            record = self._record(key)
            historical = next(
                (
                    d
                    for change in record.applied_changes.changes
                    for d in change.after
                    if d.id == item.id
                ),
                None,
            )
            if historical is None or historical.support is None:
                raise _missing()
            if historical.status is DefinitionStatus.RETIRED:
                rows.append(
                    self._summary(
                        record,
                        historical,
                        action="retire",
                        before=historical.support.content_digest,
                        after=None,
                    )
                )
            else:
                # Previous confirmations belong to the superseded meaning. Consume
                # their exact IDs with that approval and keep the evidence private.
                *proofs, prior = historical.support.decisions
                if key != prior.id or any(next(history, None) != d.id for d in reversed(proofs)):
                    raise _missing()
                rows.append(self._receipt(historical, prior, prior=True))
        rows.reverse()
        return rows

    def _groups(self, rows: list[DecisionSummary]) -> tuple[GroupSummary, ...]:
        groups: dict[DecisionId, list[DecisionId]] = {}
        for row in rows:
            if row.group_decision_id is not None:
                groups.setdefault(row.group_decision_id, []).append(row.id)
        parents: list[GroupSummary] = []
        for key, members in groups.items():
            parent = self._record(key)
            if not set(members).issubset(parent.member_decision_ids):
                raise _missing()
            parents.append(
                GroupSummary(
                    id=key,
                    case_id=parent.case_id,
                    case_version=parent.case_version,
                    actor=parent.actor,
                    at=parent.recorded_at,
                    action="accept_changes",
                    member_decision_ids=tuple(members),
                )
            )
        return tuple(parents)

    def _select(
        self, candidate: Candidate, *, pack: ReferencePack | None, captured_at: datetime
    ) -> Candidate:
        content = candidate.content
        items: dict[DefinitionId, Definition] = {}
        rows: list[DecisionSummary] = []
        for item in (*content.definitions, *content.retired_definitions):
            lineage = self._lineage(item)
            rows.extend(lineage)
            ids = tuple(row.id for row in lineage)
            items[item.id] = item if ids == item.decision_ids else replace(item, decision_ids=ids)
        reached = {r.id for r in rows}
        for link in (*content.source_alignments, *content.reference_dispositions):
            if link.decision_id in reached:
                continue
            if (
                link.definition_id is None
                or link.decision_id is None
                or link.definition_id not in items
            ):
                raise _missing()
            item = items[link.definition_id]
            if item.support is None:
                raise _missing()
            rows.append(
                self._summary(
                    self._record(link.decision_id),
                    item,
                    action="local_extension"
                    if link.disposition is ReferenceDispositionKind.LOCAL_EXTENSION
                    else "mapped",
                    after=item.support.content_digest,
                )
            )
            reached.add(link.decision_id)
        contributions = Contributions(cases=self.cases, records=self.decisions)
        rows = [contributions.bind(row, items[row.definition_id]) for row in rows]
        rows = Contributions.dependencies(rows, items)
        questions: list[VisibleQuestion] = []
        for case in self.cases.values():
            q = case.question
            if (
                q is None
                or case.status is not CaseStatus.REVIEWED_NONBLOCKING
                or q.id not in contributions.questions
            ):
                continue
            target = items[contributions.questions[q.id]]
            if (
                q.rationale is None
                or q.reviewer is None
                or q.decision_id is None
                or target.support is None
            ):
                raise _missing()
            questions.append(
                VisibleQuestion(
                    id=q.id,
                    text=q.text,
                    scope_text=q.scope_text,
                    rationale=q.rationale,
                    reviewer=q.reviewer,
                    decision_id=q.decision_id,
                )
            )
            rows.append(
                self._summary(
                    self._record(q.decision_id),
                    target,
                    action="keep_nonblocking_question",
                    after=target.support.content_digest,
                )
            )
        summaries = (*rows, *self._groups(rows))
        selected = replace(
            candidate,
            content=replace(
                content,
                definitions=tuple(items[d.id] for d in content.definitions),
                retired_definitions=tuple(items[d.id] for d in content.retired_definitions),
            ),
            decision_summaries=summaries,
            discovery_scopes=contributions.scopes(),
            nonblocking_questions=tuple(questions),
            review_snapshot_version=sum(row.case_version for row in summaries),
        )
        portable = portable_candidate(selected)
        index = decision_index(rows=portable.decision_summaries, prepared_at=captured_at)
        check_decisions(
            content=portable.content,
            index=index,
            pack=pack,
            questions=portable.nonblocking_questions,
        )
        check_scopes(
            content=portable.content,
            index=index,
            scopes=portable.discovery_scopes,
            questions=portable.nonblocking_questions,
        )
        return replace(
            selected,
            decision_summaries=portable.decision_summaries,
            discovery_scopes=portable.discovery_scopes,
            nonblocking_questions=portable.nonblocking_questions,
            review_snapshot_hash=review_digest(portable),
        )

    def capture(
        self, candidate: Candidate, *, pack: ReferencePack | None, captured_at: datetime
    ) -> Candidate:
        """Represent incomplete knowledge as an inspectable refusal, never an implicit approval."""
        missing = tuple(
            Issue(
                code="missing_reviewed_support",
                path=("definitions", item.id.value),
                message="Review explicit support for the retained revision before publication.",
            )
            for item in (*candidate.content.definitions, *candidate.content.retired_definitions)
            if item.support is None
        )
        if missing:
            selected = replace(candidate, publication_issues=missing)
        else:
            try:
                selected = self._select(candidate, pack=pack, captured_at=captured_at)
            except InvalidBundleError as error:
                selected = replace(candidate, publication_issues=tuple(error.issues))
        return replace(selected, content_hash=candidate_digest(candidate=selected))
