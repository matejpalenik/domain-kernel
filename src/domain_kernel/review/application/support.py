"""Bind attribution to actual member decisions inside the existing review transaction."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.review.domain.decisions import Accept, ConfirmStatement
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.shared.domain.entities.definition import bind_support, meaning_digest
from domain_kernel.shared.domain.validators.definition_support_validation import (
    check_inventory,
)
from domain_kernel.shared.domain.value_objects.definition_support import (
    ConfirmedOrigin,
    SourcedOrigin,
    SupportDecision,
)
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.sources.application.citations import recorded_citation
from domain_kernel.sources.application.ports import SourceTransaction

if TYPE_CHECKING:
    from datetime import datetime

    from domain_kernel.review.application.ports import ReviewRepository
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.models import DecisionRecord, ReviewCase
    from domain_kernel.shared.application.protocols.transaction_manager import TransactionManager
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.sources.domain.models import Evidence


async def _current_proof(reviews: ReviewRepository, case: ReviewCase) -> DecisionRecord | None:
    """A rejected confirmation can be deferred and subsequently resolved."""
    cursor = None
    while True:
        history = await reviews.history(scope=case.scope, case_id=case.id, limit=100, cursor=cursor)
        for item in history.items:
            if (
                item.case_version + 1 == case.version
                and item.case_id == case.id
                and item.scope == case.scope
                and isinstance(item.action, ConfirmStatement)
            ):
                return item
        cursor = history.next_cursor
        if cursor is None:
            return None


async def _confirmation(*, reviews: ReviewRepository, subject: ReviewCase) -> DecisionRecord:
    """Match the exact pending subject, ignoring unrelated or superseded confirmations."""
    matches: list[DecisionRecord] = []
    cursor = None
    while True:
        page = await reviews.list(
            scope=subject.scope,
            kind=CaseKind.CONFIRMATION,
            status=CaseStatus.RESOLVED,
            limit=100,
            cursor=cursor,
        )
        for case in page.items:
            if (
                case.confirmation_subject_id != subject.id
                or case.definitions != subject.definitions
                or case.superseded_by_decision_id is not None
            ):
                continue
            proof = await _current_proof(reviews, case)
            if proof is not None:
                matches.append(proof)
        cursor = page.next_cursor
        if cursor is None:
            break
    if len(matches) != 1:
        raise InvalidDecisionError(
            message="Require one current confirmation for the inspected statement."
        )
    return matches[0]


@dataclass(frozen=True, kw_only=True)
class SupportReview:
    """Resolve proof using only repositories already bound to the operation."""

    transaction: TransactionManager
    reviews: ReviewRepository

    async def verify(self, *, case: ReviewCase, evidence: tuple[Evidence, ...]) -> None:
        """Recheck exact recorded occurrences without reading files or calling providers."""
        if not evidence:
            return
        if not isinstance(self.transaction, SourceTransaction):
            raise MissingCapabilityError(message="Configure exact evidence persistence.")
        for citation in evidence:
            _ = await recorded_citation(
                repository=self.transaction.sources,
                project_id=case.scope.project_id,
                expected=citation,
            )

    async def inspect(self, *, case: ReviewCase, definition: Definition) -> DecisionRecord | None:
        """Refuse implicit downgrade and recheck all supporting records at read and write time."""
        before = case.before_definition
        proposed = case.proposed_support
        if proposed is None:
            if (
                before is not None
                and before.support is not None
                and definition.status is not DefinitionStatus.RETIRED
            ):
                raise InvalidDecisionError(message="Supply fresh support for the changed revision.")
            return None
        check_inventory(
            definition.body,
            definition.meaning,
            proposed,
            evidence=tuple(definition.evidence),
            project_id=definition.scope.project_id,
        )
        await self.verify(case=case, evidence=tuple(definition.evidence))
        origins = (proposed.origin, *(item.origin for item in proposed.exceptions))
        if any(
            isinstance(origin, SourcedOrigin)
            and origin.run_id is not None
            and origin.run_id != case.run_id
            for origin in origins
        ):
            raise InvalidDecisionError(
                message="Use the inspected discovery run for this assertion."
            )
        if not any(isinstance(origin, ConfirmedOrigin) for origin in origins):
            return None
        proof = await _confirmation(reviews=self.reviews, subject=case)
        if not isinstance(proof.action, ConfirmStatement):
            raise InvalidDecisionError(message="Require an applicable confirmation.")
        await self.verify(case=case, evidence=tuple(proof.action.confirmation.evidence))
        return proof

    async def bind(  # noqa: PLR0913 - Reuse the exact commit context for both review paths.
        self,
        *,
        case: ReviewCase,
        definition: Definition,
        action: ReviewAction,
        identity: DecisionId,
        actor: str,
        now: datetime,
    ) -> Definition:
        """Append existing decision identities, preserving inactive attribution on retirement."""
        if definition.status is DefinitionStatus.RETIRED:
            return replace(
                definition,
                decision_ids=(*definition.decision_ids, identity),
                support=case.before_definition.support
                if case.before_definition is not None
                else None,
            )
        proposed = case.proposed_support
        if proposed is None:
            return replace(definition, decision_ids=(*definition.decision_ids, identity))
        if not isinstance(action, Accept):
            raise InvalidDecisionError(message="Accept only the inspected support proposal.")
        proof = await self.inspect(case=case, definition=definition)
        evidence = tuple(definition.evidence)
        if proof is not None and isinstance(proof.action, ConfirmStatement):
            evidence = (*evidence, *proof.action.confirmation.evidence)
        approved = replace(definition, evidence=evidence)
        after = meaning_digest(approved, proposed)
        before = case.before_definition
        previous = None if before is None else meaning_digest(before, before.support)
        decisions: list[SupportDecision] = []
        if proof is not None and isinstance(proof.action, ConfirmStatement):
            decisions.append(
                SupportDecision(
                    id=proof.id,
                    case_id=proof.case_id,
                    case_version=proof.case_version,
                    actor=proof.actor,
                    at=proof.recorded_at,
                    action="confirm_statement",
                    reason=proof.action.reason,
                    before=None,
                    after=after,
                    supersedes=proof.supersedes_decision_id,
                    confirmation_evidence=tuple(
                        item.id for item in proof.action.confirmation.evidence
                    ),
                )
            )
        decisions.append(
            SupportDecision(
                id=identity,
                case_id=case.id,
                case_version=case.version,
                actor=actor,
                at=now,
                action="accept",
                reason=action.reason,
                before=previous,
                after=after,
                supersedes=case.correction_of_decision_id,
            )
        )
        return replace(
            approved,
            decision_ids=(*approved.decision_ids, *(item.id for item in decisions)),
            support=bind_support(approved, proposed, tuple(decisions)),
        )
