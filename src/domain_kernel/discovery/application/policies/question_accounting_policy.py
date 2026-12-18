"""Reconcile both sides of the question, proposal and unresolved gap inventory."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.answer_status import AnswerStatus
from domain_kernel.discovery.domain.enums.proposal_outcome import ProposalOutcome
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.shared.diagnostics.issue import Issue

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope


class QuestionAccountingPolicy:
    """Require one truthful structural disposition per assigned question."""

    @staticmethod
    def validate(*, scope: ProposalScope, batch: ProposalBatch) -> None:
        """Check exact links in both directions before reporting completeness."""
        expected = {q.id: set[str]() for q in scope.questions}
        gaps = {q.id: set[str]() for q in scope.questions}
        actual = {a.question_id for a in batch.dispositions}
        if actual != expected.keys() or len(actual) != len(batch.dispositions):
            raise ProposalValidationError(
                issue=Issue(
                    code="question_inventory",
                    path=("dispositions",),
                    message="Account for every assigned question exactly once.",
                )
            )
        for index, p in enumerate(batch.proposals):
            if (
                not p.question_ids
                or len(set(p.question_ids)) != len(p.question_ids)
                or not expected.keys() >= set(p.question_ids)
            ):
                raise ProposalValidationError(
                    issue=Issue(
                        code="unknown_question",
                        path=("proposals", index, "question_ids"),
                        message="List distinct assigned questions for each proposal.",
                    )
                )
            for key in p.question_ids:
                expected[key].add(p.key)
        known: set[str] = set()
        for index, gap in enumerate(batch.gaps):
            if (
                not gap.id.strip()
                or gap.id in known
                or gap.question_id not in gaps
                or not gap.reason.strip()
                or (gap.clarification is not None and not gap.clarification.strip())
            ):
                raise ProposalValidationError(
                    issue=Issue(
                        code="invalid_gap",
                        path=("gaps", index),
                        message="Supply a distinct gap ID, question and reason.",
                    )
                )
            known.add(gap.id)
            gaps[gap.question_id].add(gap.id)
        for index, answer in enumerate(batch.dispositions):
            keys = expected[answer.question_id]
            open_items = gaps[answer.question_id]
            unresolved = answer.status in (AnswerStatus.CONFLICT, AnswerStatus.UNFINISHED)
            if (
                not answer.reason.strip()
                or set(answer.proposal_keys) != keys
                or len(keys) != len(answer.proposal_keys)
                or set(answer.gap_ids) != open_items
                or len(open_items) != len(answer.gap_ids)
                or unresolved != bool(open_items)
                or (answer.status is AnswerStatus.SUPPORTED and not keys)
                or (answer.status is AnswerStatus.NO_ANSWER and keys)
            ):
                raise ProposalValidationError(
                    issue=Issue(
                        code="contradictory_answer",
                        path=("dispositions", index),
                        message="Match status and reason to the exact proposals and gaps.",
                    )
                )
        if bool(known) != (batch.outcome is ProposalOutcome.PARTIAL):
            raise ProposalValidationError(
                issue=Issue(
                    code="invalid_outcome",
                    path=("outcome",),
                    message="Declare a partial outcome exactly when unresolved gaps remain.",
                )
            )
