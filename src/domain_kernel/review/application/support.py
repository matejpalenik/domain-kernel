"""Bind attribution to actual member decisions inside the existing review transaction."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.protocols.discovery_transaction import DiscoveryTransaction
from domain_kernel.discovery.application.protocols.extraction_transaction import (
    ExtractionTransaction,
)
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.review.domain.decisions import AcceptChanges, ConfirmStatement, EditDefinition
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
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.sources.application.citations import recorded_citation
from domain_kernel.sources.application.ports import SourceTransaction

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime

    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.review.application.ports import ReviewRepository
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
    from domain_kernel.review.domain.models import DecisionRecord, ReviewCase
    from domain_kernel.shared.application.protocols.transaction_manager import TransactionManager
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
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


def _requires_confirmation(case: ReviewCase) -> bool:
    proposed = case.proposed_support
    return proposed is not None and any(
        isinstance(claim.origin, ConfirmedOrigin) for claim in (proposed, *proposed.exceptions)
    )


def _invalid_confirmation(subject: ReviewCase) -> InvalidDecisionError:
    if subject.grouped_by_case_id is not None:
        return InvalidDecisionError(
            message="Include a separately proposed pending case with one current confirmation."
        )
    return InvalidDecisionError(
        message="Require one current confirmation for the inspected statement."
    )


@dataclass(frozen=True, kw_only=True)
class SupportReview:
    """Resolve proof using only repositories already bound to the operation."""

    transaction: TransactionManager
    reviews: ReviewRepository

    async def capture_run(self, *, case: ReviewCase) -> ReviewCase:
        """Bind only the witnesses attributed to a completed run in this workspace."""
        proposed = case.proposed_support
        if proposed is None:
            return case
        run_id = None
        witnesses: set[EvidenceId] = set()
        for claim in (proposed, *proposed.exceptions):
            origin = claim.origin
            if not isinstance(origin, SourcedOrigin) or origin.run_id is None:
                continue
            if run_id is not None and run_id != origin.run_id:
                raise InvalidDecisionError(message="Select one discovery run per review case.")
            run_id = origin.run_id
            witnesses.update(item.id for group in claim.evidence for item in group.witnesses)
        if run_id is None:
            return case
        citations = await self._run_citations(case=case, run_id=run_id)
        if any(
            citations.get(item.id) != item
            for item in case.definitions[0].evidence
            if item.id in witnesses
        ):
            raise InvalidDecisionError(message="Use citations from the inspected discovery run.")
        if not isinstance(self.transaction, DiscoveryTransaction):
            raise MissingCapabilityError(message="Configure discovery run persistence.")
        state = (
            await self.transaction.discovery_runs.get(scope=case.scope, run_id=run_id)
        ).snapshot
        return replace(
            case,
            run_id=run_id,
            discovery_id=state.discovery_id,
            reconciliation_id=state.reconciliation_id,
        )

    async def _run_citations(
        self, *, case: ReviewCase, run_id: DiscoveryRunId
    ) -> dict[EvidenceId, Evidence]:
        if not isinstance(self.transaction, DiscoveryTransaction) or not isinstance(
            self.transaction, ExtractionTransaction
        ):
            raise MissingCapabilityError(message="Configure discovery run and draft persistence.")
        try:
            run = await self.transaction.discovery_runs.get(scope=case.scope, run_id=run_id)
        except StaleStateError as error:
            raise InvalidDecisionError(message="Use a discovery run from this model.") from error
        snapshot = run.snapshot
        if (
            snapshot.discovery_id is None
            or snapshot.status
            not in (
                RunStatus.NEEDS_REVIEW,
                RunStatus.READY_TO_PREPARE,
                RunStatus.PARTIALLY_FAILED,
            )
            or snapshot.reconciliation_id is None
        ):
            raise InvalidDecisionError(message="Inspect a completed discovery run.")
        draft = await self.transaction.extraction.draft(
            identifier=snapshot.discovery_id, scope=case.scope
        )
        if draft.run_id != run_id or draft.scope != case.scope:
            raise InvalidDecisionError(message="Use the draft from the inspected discovery run.")
        return {item.id: item for proposal in draft.proposals for item in proposal.evidence}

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

    async def confirmations(
        self, *, scope: ModelScope, cases: Iterable[ReviewCase]
    ) -> dict[ReviewCaseId, DecisionRecord]:
        """Read resolved cases once per operation, retaining only exact, current proofs."""
        subjects = {case.id: case for case in cases if _requires_confirmation(case)}
        if not subjects:
            return {}
        matches: dict[ReviewCaseId, DecisionRecord] = {}
        cursor = None
        while True:
            page = await self.reviews.list(
                scope=scope,
                kind=CaseKind.CONFIRMATION,
                status=CaseStatus.RESOLVED,
                limit=100,
                cursor=cursor,
            )
            for case in page.items:
                if (
                    case.confirmation_subject_id is None
                    or case.superseded_by_decision_id is not None
                ):
                    continue
                subject = subjects.get(case.confirmation_subject_id)
                if subject is None or case.definitions != subject.definitions:
                    continue
                proof = await _current_proof(self.reviews, case)
                if proof is not None:
                    if subject.id in matches:
                        raise _invalid_confirmation(subject)
                    matches[subject.id] = proof
            cursor = page.next_cursor
            if cursor is None:
                return matches

    async def inspect(
        self, *, case: ReviewCase, definitions: tuple[Definition, ...], proof: DecisionRecord | None
    ) -> tuple[Definition, ...]:
        """Resolve the complete evidence inventory for preview and approval."""
        if not definitions:
            return ()
        before = case.before_definition
        proposed = case.proposed_support
        if proposed is None:
            if (
                before is not None
                and before.support is not None
                and definitions[0].status is not DefinitionStatus.RETIRED
            ):
                raise InvalidDecisionError(message="Supply fresh support for the changed revision.")
            return definitions
        (definition,) = definitions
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
        if case.proposed_support is not None and any(
            isinstance(item, SourcedOrigin) and item.run_id is not None for item in origins
        ):
            captured = await self.capture_run(case=case)
            if (captured.discovery_id, captured.reconciliation_id) != (
                case.discovery_id,
                case.reconciliation_id,
            ):
                raise StaleStateError(message="Review the current contributing discovery draft.")
        if not _requires_confirmation(case):
            return definitions
        if proof is None or not isinstance(proof.action, ConfirmStatement):
            raise _invalid_confirmation(case)
        confirmation = tuple(proof.action.confirmation.evidence)
        await self.verify(case=case, evidence=confirmation)
        approved = replace(definition, evidence=(*definition.evidence, *confirmation))
        if (
            case.kind is CaseKind.DEFINITION_REVISION
            and before is not None
            and before.support is not None
            and meaning_digest(approved, proposed) == before.support.content_digest
        ):
            raise InvalidDecisionError(
                message="Change the definition or its reviewed support before revising."
            )
        return (approved,)

    @staticmethod
    def bind(  # noqa: PLR0913 - Reuse the exact commit context for both review paths.
        *,
        case: ReviewCase,
        definition: Definition,
        proof: DecisionRecord | None,
        action: ReviewAction,
        identity: DecisionId,
        actor: str,
        now: datetime,
    ) -> Definition:
        """Bind decisions to the evidence already inspected in this transaction."""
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
        if not isinstance(action, (AcceptChanges, EditDefinition)):
            raise InvalidDecisionError(message="Accept only the inspected support proposal.")
        after = meaning_digest(definition, proposed)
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
                supersedes=case.correction_of_decision_id
                if before is None or before.support is None
                else before.support.decisions[-1].id,
            )
        )
        return replace(
            definition,
            decision_ids=(*definition.decision_ids, *(item.id for item in decisions)),
            support=bind_support(definition, proposed, tuple(decisions)),
        )
