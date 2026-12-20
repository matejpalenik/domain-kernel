"""Immutable manual review state and the effects of an inspected leaf decision."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, overload
from uuid import uuid4

from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.models import ReferencePackPin
from domain_kernel.modeling.domain.snapshots import DecisionRecord, DependencyChange
from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
from domain_kernel.reference_packs.domain.changes import ReferencePackChange
from domain_kernel.reference_packs.domain.contracts import MappingRelation
from domain_kernel.review.domain.decisions import (
    AcceptChanges,
    AnswerQuestion,
    ApproveLocalExtension,
    ConfirmStatement,
    ContentChangeAction,
    Defer,
    EditDefinition,
    Exclude,
    KeepNonblockingQuestion,
    MapToDefinition,
    MapToReference,
    RejectChanges,
)
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.identifiers.decision_id import DecisionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
from domain_kernel.review.domain.questions import Question, QuestionDisposition, ReviewRequirement
from domain_kernel.review.domain.scope import DiscoveryScope, ReviewClosure, ScopedReview
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.validators.definition_support_validation import (
    check_inventory,
    support_basis,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.definition_support import ProposedSupport
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.reference_disposition import ReferenceDisposition
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import Evidence

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from domain_kernel.discovery.domain.value_objects.schema_review_evidence import (
        SchemaReviewEvidence,
    )
    from domain_kernel.reference_packs.domain.contracts import ReferenceDefinition
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan
    from domain_kernel.shared.domain.enums.compatibility import Compatibility
    from domain_kernel.shared.domain.value_objects.change_set import ChangeSet
    from domain_kernel.shared.domain.value_objects.definition_change import DefinitionChange
    from domain_kernel.shared.domain.value_objects.reference_disposition_change import (
        ReferenceDispositionChange,
    )
    from domain_kernel.shared.domain.value_objects.source_alignment_change import (
        SourceAlignmentChange,
    )


__all__ = ["CaseDecision", "DecisionRecord", "ReviewCase", "ReviewImpact", "ReviewReceipt"]


@dataclass(frozen=True, kw_only=True)
class CaseDecision:
    """An explicit choice bound to an inspected case version."""

    case_id: ReviewCaseId
    expected_version: int
    decision: ContentChangeAction | RejectChanges

    def __post_init__(self) -> None:
        """Validate the nominal case identity and version."""
        RuntimeTypeValidation.require_exact(
            value=self.case_id, expected=ReviewCaseId, field="Case ID"
        )
        RuntimeTypeValidation.require_exact(
            value=self.expected_version, expected=int, field="Case version"
        )
        if self.expected_version < 1:
            raise ValueError("Case versions are positive")
        if type(self.decision) not in (
            AcceptChanges,
            ApproveLocalExtension,
            EditDefinition,
            Exclude,
            MapToDefinition,
            MapToReference,
            RejectChanges,
        ):
            raise TypeError("Use a supported manual review action")


@dataclass(frozen=True, kw_only=True)
class ReviewCase:
    """An immutable inspected case for manual definition authoring."""

    id: ReviewCaseId
    scope: ModelScope
    kind: CaseKind
    status: CaseStatus
    version: int
    definitions: Sequence[Definition]
    reason: str

    proposed_support: ProposedSupport | None = None
    before_definition: Definition | None = None
    change_plan: ModelChangePlan | None = None
    dependency_change: DependencyChange | None = None
    members: Sequence[CaseDecision] = ()
    generated_member_case_ids: Sequence[ReviewCaseId] = ()
    grouped_by_case_id: ReviewCaseId | None = None
    guarded_workspace_revision: int | None = None
    reference_pack: ReferencePackPin | None = None
    reference_before: ReferenceDisposition | None = None
    run_id: DiscoveryRunId | None = None
    reconciliation_id: AlignmentId | None = None
    proposal_ids: Sequence[ProposalId] = ()
    evidence: Sequence[Evidence] = ()
    context_fingerprint: str | None = None
    correction_of_decision_id: DecisionId | None = None
    correction_of_case_id: ReviewCaseId | None = None
    confirmation_subject_id: ReviewCaseId | None = None
    question: Question | None = None
    requirements: Sequence[ReviewRequirement] = ()
    reference_pack_change: ReferencePackChange | None = None
    superseded_by_decision_id: DecisionId | None = None
    generated_by_pack_change_id: ReviewCaseId | None = None
    relationship_endpoint_definitions: Sequence[Definition] = ()
    schema_review: SchemaReviewEvidence | None = None
    discovery_id: DiscoveryDraftId | None = None
    inspection: ContentHash | None = None
    review: ScopedReview | None = None

    def __post_init__(self) -> None:
        """Capture case identity, reason and the inspected definitions."""
        RuntimeTypeValidation.require_exact(
            value=self.id, expected=ReviewCaseId, field="Review case identity"
        )
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Review scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.kind, expected=CaseKind, field="Review case kind"
        )
        RuntimeTypeValidation.require_exact(
            value=self.status, expected=CaseStatus, field="Review case status"
        )
        RuntimeTypeValidation.require_exact(
            value=self.version, expected=int, field="Review case version"
        )
        TextValidation.require_text(value=self.reason, field="Proposal reason")
        if self.version < 1:
            raise ValueError("Review case version must be positive")
        object.__setattr__(
            self,
            "definitions",
            SequenceValidation.snapshot_sequence(
                items=self.definitions, item_type=Definition, field="Review definitions"
            ),
        )
        self._check_proposed_support()
        if self.before_definition is not None:
            RuntimeTypeValidation.require_exact(
                value=self.before_definition, expected=Definition, field="Inspected definition"
            )
            if (
                self.before_definition.scope != self.scope
                or len(self.definitions) != 1
                or self.definitions[0].id != self.before_definition.id
                or self.definitions[0].revision != self.before_definition.revision + 1
            ):
                raise ValueError(
                    "A lifecycle case must propose the next revision of the inspected definition"
                )
        if self.kind is CaseKind.REFERENCE_ALIGNMENT:
            RuntimeTypeValidation.require_exact(
                value=self.reference_pack, expected=ReferencePackPin, field="Case pack pin"
            )
            if len(self.definitions) != 1 or self.definitions[0].scope != self.scope:
                raise ValueError("Inspect one exact local definition for reference review")
            if self.reference_before is not None:
                RuntimeTypeValidation.require_exact(
                    value=self.reference_before,
                    expected=ReferenceDisposition,
                    field="Prior disposition",
                )
                if (
                    self.reference_before.definition_id != self.definitions[0].id
                    or self.reference_before.definition_revision != self.definitions[0].revision
                    or self.reference_before.reference_pack != self.reference_pack
                ):
                    raise ValueError("Use the case's exact prior disposition")
        elif self.reference_pack is not None or self.reference_before is not None:
            raise ValueError("Only reference alignment cases capture a selected pack pin")
        self._capture_inspection()
        self._capture_occurrences()
        self._capture_endpoint_definitions()
        self._capture_requirements()
        self._capture_members()
        self._capture_pack_change()

    def _check_proposed_support(self) -> None:
        if self.proposed_support is not None:
            if (
                type(self.proposed_support) is not ProposedSupport
                or self.kind
                not in (
                    CaseKind.PROPOSAL,
                    CaseKind.SOURCE_ALIGNMENT,
                    CaseKind.DEFINITION_REVISION,
                    CaseKind.DEFINITION_RESTORATION,
                )
                or not self.definitions
                or (self.kind is not CaseKind.SOURCE_ALIGNMENT and len(self.definitions) != 1)
                or self.definitions[0].basis is not support_basis(self.proposed_support)
                or self.definitions[0].scope != self.scope
            ):
                raise ValueError("invalid_support_proposal")
            draft = self.definitions[0]
            check_inventory(
                draft.body,
                draft.meaning,
                self.proposed_support,
                evidence=tuple(draft.evidence),
                project_id=draft.scope.project_id,
            )

    def _capture_endpoint_definitions(self) -> None:
        pins = SequenceValidation.snapshot_sequence(
            items=self.relationship_endpoint_definitions,
            item_type=Definition,
            field="Approved relationship endpoints",
        )
        if pins:
            if self.kind is not CaseKind.SOURCE_ALIGNMENT or not self.definitions:
                raise ValueError("Pin approved endpoints on a sourced relationship case.")
            body = self.definitions[0].body
            if not isinstance(body, RelationshipDefinition) or any(
                pin.scope != self.scope
                or not isinstance(pin.body, ConceptDefinition)
                or pin.id not in (body.source_concept_id, body.target_concept_id)
                for pin in pins
            ):
                raise ValueError("Pin the exact approved concepts referenced by the relationship.")
        object.__setattr__(self, "relationship_endpoint_definitions", pins)

    def require_current_endpoints(
        self, *, active: Sequence[Definition], proposed: Sequence[Definition]
    ) -> None:
        """Guard a relationship approval against changes to its approved participants."""
        if not self.relationship_endpoint_definitions:
            return
        referenced = {
            endpoint
            for item in proposed
            if isinstance(item.body, RelationshipDefinition)
            for endpoint in (item.body.source_concept_id, item.body.target_concept_id)
        }
        definitions = {item.id: item for item in active}
        if any(
            pin.id in referenced and definitions.get(pin.id) != pin
            for pin in self.relationship_endpoint_definitions
        ):
            raise StaleStateError(
                message="Reinspect the relationship against its revised endpoints."
            )

    def _capture_pack_change(self) -> None:
        if self.kind is CaseKind.REFERENCE_PACK_CHANGE:
            RuntimeTypeValidation.require_exact(
                value=self.reference_pack_change, expected=ReferencePackChange, field="Pack change"
            )
            RuntimeTypeValidation.require_exact(
                value=self.guarded_workspace_revision, expected=int, field="Pack change guard"
            )
            if self.definitions or self.grouped_by_case_id is not None:
                raise ValueError("A reference-pack change owns its separate scope review.")
        elif self.reference_pack_change is not None:
            raise ValueError("Capture a pack transition on its dedicated case.")
        if self.generated_by_pack_change_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.generated_by_pack_change_id,
                expected=ReviewCaseId,
                field="Generating pack change",
            )
            if (
                self.kind is not CaseKind.REFERENCE_ALIGNMENT
                or self.generated_by_pack_change_id == self.id
            ):
                raise ValueError("Identify the pack change that generated reference alignment.")
        if self.superseded_by_decision_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.superseded_by_decision_id,
                expected=DecisionId,
                field="Superseding decision",
            )
            if self.status is not CaseStatus.SUPERSEDED:
                raise ValueError("Only a superseded case identifies its superseding decision.")

    def _capture_inspection(self) -> None:
        if self.discovery_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.discovery_id, expected=DiscoveryDraftId, field="Inspected draft"
            )
        if self.inspection is not None:
            RuntimeTypeValidation.require_exact(
                value=self.inspection, expected=ContentHash, field="Inspection digest"
            )
        if self.discovery_id is not None and self.run_id is None:
            raise ValueError("Bind the inspected draft to its discovery run.")
        if self.review is not None:
            RuntimeTypeValidation.require_exact(
                value=self.review, expected=ScopedReview, field="Recorded review"
            )

    def _capture_occurrences(self) -> None:
        proposals = SequenceValidation.snapshot_sequence(
            items=self.proposal_ids, item_type=ProposalId, field="Case occurrences"
        )
        evidence = SequenceValidation.snapshot_sequence(
            items=self.evidence, item_type=Evidence, field="Case evidence"
        )
        if self.run_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.run_id, expected=DiscoveryRunId, field="Case discovery run"
            )
        if self.reconciliation_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.reconciliation_id, expected=AlignmentId, field="Case alignment"
            )
        if self.context_fingerprint is not None:
            TextValidation.require_text(value=self.context_fingerprint, field="Case context")
        if self.correction_of_case_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.correction_of_case_id, expected=ReviewCaseId, field="Earlier case"
            )
            if self.correction_of_decision_id is None or self.correction_of_case_id == self.id:
                raise ValueError("Bind the earlier case and its exact decision")
        if self.correction_of_decision_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.correction_of_decision_id,
                expected=DecisionId,
                field="Earlier decision",
            )
            if self.kind is not CaseKind.SOURCE_ALIGNMENT:
                raise ValueError("Reopen an earlier source occurrence decision")
        if len(set(proposals)) != len(proposals) or any(
            item.source.project_id != self.scope.project_id for item in evidence
        ):
            raise ValueError("Use distinct case occurrences and evidence from this project")
        if self.kind is CaseKind.SOURCE_ALIGNMENT and (
            not proposals or not evidence or self.context_fingerprint is None
        ):
            raise ValueError("Capture exact occurrences, evidence and context for source review")
        object.__setattr__(self, "proposal_ids", proposals)
        object.__setattr__(self, "evidence", evidence)

    def _capture_requirements(self) -> None:
        requirements = SequenceValidation.snapshot_sequence(
            items=self.requirements,
            item_type=ReviewRequirement,
            field="Review requirements",
        )
        object.__setattr__(self, "requirements", requirements)
        if self.confirmation_subject_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.confirmation_subject_id,
                expected=ReviewCaseId,
                field="Confirmation subject",
            )
            if self.kind is not CaseKind.CONFIRMATION or self.confirmation_subject_id == self.id:
                raise ValueError("Select a different case as the subject of confirmation")
        if self.question is not None:
            RuntimeTypeValidation.require_exact(
                value=self.question, expected=Question, field="Case question"
            )
            if any(
                item.source.project_id != self.scope.project_id for item in self.question.evidence
            ):
                raise ValueError("Use question evidence from this project")

    def _capture_members(self) -> None:
        members = SequenceValidation.snapshot_sequence(
            items=self.members, item_type=CaseDecision, field="Group members"
        )
        generated = SequenceValidation.snapshot_sequence(
            items=self.generated_member_case_ids,
            item_type=ReviewCaseId,
            field="Generated members",
        )
        member_ids = {member.case_id for member in members}
        if self.kind is CaseKind.CHANGE_SET:
            adoption_only = (
                self.change_plan is not None and self.change_plan.pattern_adoption is not None
            )
            dependency_plan = self._capture_dependency_audit(
                generated=set(generated),
                members=member_ids,
            )
            if (
                (not members and not adoption_only and not dependency_plan)
                or len(member_ids) != len(members)
                or not set(generated) <= member_ids
            ):
                raise ValueError("Use one explicit decision per distinct coordinated member")
            if self.guarded_workspace_revision is None or self.grouped_by_case_id is not None:
                raise ValueError("A group requires its own inspected workspace guard")
            if self.change_plan is not None and self.change_plan.scope != self.scope:
                raise ValueError("The plan must belong to the group's workspace")
        elif (
            members
            or generated
            or self.change_plan is not None
            or self.dependency_change is not None
            or (
                self.guarded_workspace_revision is not None
                and self.kind is not CaseKind.REFERENCE_PACK_CHANGE
            )
        ):
            raise ValueError("Only coordinated cases can own grouped review metadata")
        if len(set(generated)) != len(generated):
            raise ValueError("Generated member IDs must be distinct")
        if self.grouped_by_case_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.grouped_by_case_id, expected=ReviewCaseId, field="Parent case"
            )
        object.__setattr__(self, "members", members)
        object.__setattr__(self, "generated_member_case_ids", generated)

    def _capture_dependency_audit(
        self,
        *,
        generated: set[ReviewCaseId],
        members: set[ReviewCaseId],
    ) -> bool:
        declared = None if self.change_plan is None else self.change_plan.dependency_change
        if (declared is None) != (self.dependency_change is None):
            raise ValueError("Bind the exact dependency audit to its inspected plan")
        if self.dependency_change is not None:
            RuntimeTypeValidation.require_exact(
                value=self.dependency_change,
                expected=DependencyChange,
                field="Dependency audit",
            )
        if self.dependency_change is not None and (
            self.dependency_change.request != declared or generated != members
        ):
            raise ValueError("A dependency case owns each generated repair and its exact request")
        return declared is not None

    def _map(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        relation: MappingRelation,
        reason: str,
    ) -> MapToReference:
        if self.kind is not CaseKind.REFERENCE_ALIGNMENT:
            raise InvalidDecisionError(message="Choose a reference alignment case")
        if (
            local_definition.scope != self.scope
            or reference_definition.reference_pack != self.reference_pack
        ):
            raise InvalidDecisionError(message="Use the case's exact model and selected pack")
        return MapToReference(
            local_definition=local_definition,
            reference_definition=reference_definition,
            relation=relation,
            reason=reason,
        )

    @overload
    def same_as(self, *, definition: Definition, reason: str) -> MapToDefinition: ...

    @overload
    def same_as(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reason: str,
    ) -> MapToReference: ...

    def same_as(
        self,
        *,
        definition: Definition | None = None,
        local_definition: Definition | None = None,
        reference_definition: ReferenceDefinition | None = None,
        reason: str,
    ) -> MapToDefinition | MapToReference:
        """Prepare a source meaning or business reference equivalence for review."""
        if definition is not None:
            if local_definition is not None or reference_definition is not None:
                raise InvalidDecisionError(message="Choose one source or reference mapping form.")
            if (
                self.kind is not CaseKind.SOURCE_ALIGNMENT
                or definition.scope != self.scope
                or definition.status is not DefinitionStatus.APPROVED
            ):
                raise InvalidDecisionError(
                    message="Inspect an approved local meaning for this source case."
                )
            return MapToDefinition(definition=definition, reason=reason)
        if local_definition is None or reference_definition is None:
            raise InvalidDecisionError(
                message="Supply both inspected definitions for reference review."
            )
        return self._map(
            local_definition=local_definition,
            reference_definition=reference_definition,
            relation=MappingRelation.EQUIVALENT,
            reason=reason,
        )

    def narrower_than(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reason: str,
    ) -> MapToReference:
        """Record a narrower business relationship for this case."""
        return self._map(
            local_definition=local_definition,
            reference_definition=reference_definition,
            relation=MappingRelation.NARROWER,
            reason=reason,
        )

    def broader_than(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reason: str,
    ) -> MapToReference:
        """Record a broader business relationship for this case."""
        return self._map(
            local_definition=local_definition,
            reference_definition=reference_definition,
            relation=MappingRelation.BROADER,
            reason=reason,
        )

    def related_to(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reason: str,
    ) -> MapToReference:
        """Record a related business relationship for this case."""
        return self._map(
            local_definition=local_definition,
            reference_definition=reference_definition,
            relation=MappingRelation.RELATED,
            reason=reason,
        )

    def distinct_from(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reason: str,
    ) -> MapToReference:
        """Record a distinct business relationship for this case."""
        return self._map(
            local_definition=local_definition,
            reference_definition=reference_definition,
            relation=MappingRelation.DISTINCT,
            reason=reason,
        )

    def _check_reference_decision(self, *, decision: ReviewAction) -> None:
        if type(decision) not in (MapToReference, ApproveLocalExtension, RejectChanges):
            raise InvalidDecisionError(message="Review a reference relationship or local extension")
        if (
            isinstance(decision, MapToReference)
            and decision.local_definition != self.definitions[0]
        ):
            raise InvalidDecisionError(message="Use the exact inspected local definition")
        if (
            isinstance(decision, ApproveLocalExtension)
            and decision.definition_id != self.definitions[0].id
        ):
            raise InvalidDecisionError(message="Use the exact inspected local extension")

    def _question_choice(self, *, decision: ReviewAction) -> bool:
        if isinstance(decision, Defer):
            if self.kind not in (CaseKind.SOURCE_ALIGNMENT, CaseKind.QUESTION):
                raise InvalidDecisionError(message="Defer a source occurrence or an open question.")
            return True
        if not isinstance(decision, (AnswerQuestion, KeepNonblockingQuestion)):
            return False
        if self.question is None:
            raise InvalidDecisionError(message="Inspect an open question before deciding it.")
        if isinstance(decision, KeepNonblockingQuestion) and (
            self.question.required or any(item.required for item in self.requirements)
        ):
            raise InvalidDecisionError(message="Resolve required review gaps before publication.")
        if (
            isinstance(decision, AnswerQuestion)
            and decision.confirmation is None
            and any(
                item.required and item.code == "confirmation_required" for item in self.requirements
            )
        ):
            raise InvalidDecisionError(message="Supply the required confirmation with this answer.")
        return True

    def _preview(self, *, decision: ReviewAction) -> tuple[Definition, ...]:
        if self.grouped_by_case_id is not None:
            raise InvalidDecisionError(message="Inspect and decide the coordinating parent case")
        if self.status not in (CaseStatus.PENDING, CaseStatus.DEFERRED):
            raise InvalidDecisionError(message="Open a pending or deferred case before deciding it")
        if self.kind is CaseKind.REFERENCE_PACK_CHANGE:
            if not isinstance(decision, (AcceptChanges, RejectChanges)):
                raise InvalidDecisionError(message="Accept or reject the inspected pack change.")
            return ()
        if self._question_choice(decision=decision):
            return ()
        if self.kind is CaseKind.CONFIRMATION:
            if not isinstance(decision, (ConfirmStatement, RejectChanges)):
                raise InvalidDecisionError(message="Choose a confirmation action for this case.")
            return ()
        if self.kind is CaseKind.REFERENCE_ALIGNMENT:
            self._check_reference_decision(decision=decision)
            return ()
        if self.kind is CaseKind.SOURCE_ALIGNMENT:
            return self._preview_source_definition(decision=decision)
        return self._preview_definition(decision=decision)

    def _preview_source_definition(self, *, decision: ReviewAction) -> tuple[Definition, ...]:
        if type(decision) in (Exclude, MapToDefinition, RejectChanges):
            return ()
        if self.correction_of_decision_id is not None or type(decision) not in (
            AcceptChanges,
            EditDefinition,
        ):
            raise InvalidDecisionError(message="Choose an applicable source occurrence decision.")
        return self._preview_definition(decision=decision)

    def _preview_definition(self, *, decision: ReviewAction) -> tuple[Definition, ...]:
        if (
            self.kind
            not in (
                CaseKind.PROPOSAL,
                CaseKind.DEFINITION_REVISION,
                CaseKind.DEFINITION_RETIREMENT,
                CaseKind.DEFINITION_RESTORATION,
                CaseKind.SOURCE_ALIGNMENT,
            )
            or not self.definitions
            or (self.kind is not CaseKind.SOURCE_ALIGNMENT and len(self.definitions) != 1)
        ):
            raise InvalidDecisionError(message="Use a manual definition proposal for this decision")
        if type(decision) is RejectChanges:
            return ()
        proposed = self.definitions[0]
        if proposed.scope != self.scope or proposed.status is not DefinitionStatus.PROPOSED:
            raise InvalidDecisionError(message="Use the proposed definition from this case")
        if type(decision) is EditDefinition:
            proposed = corrected_case(case=self, decision=decision).definitions[0]
        elif type(decision) is not AcceptChanges:
            raise InvalidDecisionError(message="Choose an applicable manual review action")
        status = (
            DefinitionStatus.RETIRED
            if self.kind is CaseKind.DEFINITION_RETIREMENT
            else DefinitionStatus.APPROVED
        )
        return (replace(proposed, status=status),)

    def _decide(
        self,
        *,
        decision: ReviewAction,
        actor: str,
        expected_version: int,
        now: datetime,
        decision_id: DecisionId | None,
    ) -> ReviewCase:
        TextValidation.require_text(value=actor, field="Actor")
        RuntimeTypeValidation.require_exact(
            value=expected_version, expected=int, field="Expected case version"
        )
        if expected_version != self.version:
            raise StaleStateError
        if now.utcoffset() is None:
            raise ValueError("Decision time must include a time zone")
        _ = self._preview(decision=decision)
        if isinstance(decision, Defer):
            question = self.question or Question(
                id=QuestionId(value=uuid4().hex),
                text=decision.question,
                scope_text=self.reason,
                required=any(item.required for item in self.requirements),
                obligation_id=None,
                evidence=self.evidence,
            )
            return replace(
                self,
                status=CaseStatus.DEFERRED,
                question=question,
                version=self.version + 1,
            )
        if isinstance(decision, (AnswerQuestion, KeepNonblockingQuestion)):
            return self._resolve_question(decision=decision, actor=actor, decision_id=decision_id)
        if isinstance(decision, RejectChanges) and any(item.required for item in self.requirements):
            return replace(self, status=CaseStatus.DEFERRED, version=self.version + 1)
        return replace(self, status=CaseStatus.RESOLVED, version=self.version + 1)

    def _resolve_question(
        self,
        *,
        decision: AnswerQuestion | KeepNonblockingQuestion,
        actor: str,
        decision_id: DecisionId | None,
    ) -> ReviewCase:
        if self.question is None or decision_id is None:
            raise InvalidDecisionError(
                message="Capture the question and its attributed decision ID."
            )
        optional = isinstance(decision, KeepNonblockingQuestion)
        question = replace(
            self.question,
            disposition=(
                QuestionDisposition.REVIEWED_NONBLOCKING
                if optional
                else QuestionDisposition.ANSWERED
            ),
            scope_text=decision.scope_text if optional else self.question.scope_text,
            rationale=decision.reason,
            reviewer=actor,
            decision_id=decision_id,
        )
        return replace(
            self,
            version=self.version + 1,
            question=question,
            status=CaseStatus.REVIEWED_NONBLOCKING if optional else CaseStatus.RESOLVED,
        )


def corrected_case(*, case: ReviewCase, decision: ReviewAction | None) -> ReviewCase:
    """Materialize an edit for validation and binding. Preserve the stored proposal."""
    if not isinstance(decision, EditDefinition):
        return case
    if not case.definitions or case.kind not in (
        CaseKind.PROPOSAL,
        CaseKind.SOURCE_ALIGNMENT,
        CaseKind.DEFINITION_REVISION,
    ):
        raise InvalidDecisionError(message="Select a proposed definition to edit.")
    original = case.definitions[0]
    if (
        (len(case.definitions) > 1 and decision.target is None)
        or (decision.target is not None and decision.target != original)
        or (decision.definition_id is not None and decision.definition_id != original.id)
        or (decision.name is not None and decision.name != original.name)
        or (decision.body is not None and decision.body.kind is not original.kind)
    ):
        raise InvalidDecisionError(
            message="Keep the inspected target, identity, lookup name and kind."
        )
    support = decision.support or case.proposed_support
    if decision.qualifications is not None or decision.citation_groups is not None:
        if support is None:
            raise InvalidDecisionError(
                message="Inspect existing support before patching its fields."
            )
        support = replace(
            support,
            qualifications=support.qualifications
            if decision.qualifications is None
            else decision.qualifications,
            evidence=support.evidence
            if decision.citation_groups is None
            else decision.citation_groups,
        )
    if decision.evidence is not None and support is None:
        raise InvalidDecisionError(message="Supply support for the corrected evidence.")
    edited = replace(
        original,
        display_name=original.display_name
        if decision.display_name is None
        else decision.display_name,
        meaning=original.meaning if decision.meaning is None else decision.meaning,
        aliases=original.aliases if decision.aliases is None else decision.aliases,
        body=original.body if decision.body is None else decision.body,
        terminology=original.terminology if decision.terminology is None else decision.terminology,
        evidence=original.evidence if decision.evidence is None else decision.evidence,
        basis=original.basis if support is None else support_basis(support),
    )
    if edited == original and support == case.proposed_support:
        raise InvalidDecisionError(message="Change at least one inspected field.")
    if (
        case.proposed_support is not None
        and (edited.meaning != original.meaning or edited.body != original.body)
        and support == case.proposed_support
    ):
        raise InvalidDecisionError(message="Propose the corrected meaning and support together.")
    pins = case.relationship_endpoint_definitions
    if isinstance(edited.body, RelationshipDefinition):
        endpoints = (edited.body.source_concept_id, edited.body.target_concept_id)
        pins = tuple(pin for pin in pins if pin.id in endpoints)
    return replace(
        case,
        definitions=(edited, *case.definitions[1:]),
        proposed_support=support,
        relationship_endpoint_definitions=pins,
    )


def preview_case(*, case: ReviewCase, decision: ReviewAction) -> tuple[Definition, ...]:
    """Use the case-local effect policy inside the review service."""
    return case._preview(decision=decision)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001


def resolve_case(  # noqa: PLR0913 - Explicit case, decision and attributed commit context.
    *,
    case: ReviewCase,
    decision: ReviewAction,
    actor: str,
    expected_version: int,
    now: datetime,
    decision_id: DecisionId | None = None,
) -> ReviewCase:
    """Apply the case-local transition after service-supplied current state checks."""
    return case._decide(  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
        decision=decision,
        actor=actor,
        expected_version=expected_version,
        now=now,
        decision_id=decision_id,
    )


@dataclass(frozen=True, kw_only=True)
class ReviewImpact:
    """Read-only prospective effects scoped to one inspected workspace revision."""

    changes: ChangeSet
    workspace_revision: int
    case: ReviewCase | None = None
    decision: ReviewAction | None = None
    closure: ReviewClosure | None = None
    binding: ContentHash | None = None
    runs: tuple[DiscoveryScope, ...] = ()
    affected_case_ids: Sequence[ReviewCaseId]
    invalidated_decision_ids: Sequence[DecisionId] = ()
    blockers: Sequence[Issue] = ()
    dependency_change: DependencyChange | None = None
    reference_pack_change: ReferencePackChange | None = None

    def __post_init__(self) -> None:
        """Detach prospective changes and diagnostic sequences."""
        object.__setattr__(
            self,
            "affected_case_ids",
            SequenceValidation.snapshot_sequence(
                items=self.affected_case_ids,
                item_type=ReviewCaseId,
                field="Affected review cases",
            ),
        )
        object.__setattr__(
            self,
            "invalidated_decision_ids",
            SequenceValidation.snapshot_sequence(
                items=self.invalidated_decision_ids,
                item_type=DecisionId,
                field="Invalidated decisions",
            ),
        )
        object.__setattr__(
            self,
            "blockers",
            SequenceValidation.snapshot_sequence(
                items=self.blockers, item_type=Issue, field="Blockers"
            ),
        )

    @property
    def definition_changes(self) -> Sequence[DefinitionChange]:
        """Return the changes from the shared change set."""
        return self.changes.changes

    @property
    def source_alignment_changes(self) -> Sequence[SourceAlignmentChange]:
        """Return source effects from the shared change set."""
        return self.changes.source_alignment_changes

    @property
    def reference_disposition_changes(self) -> Sequence[ReferenceDispositionChange]:
        """Return reference effects from the shared change set."""
        return self.changes.reference_disposition_changes

    @property
    def compatibility(self) -> Compatibility:
        """Return the shared contract compatibility assessment."""
        return self.changes.compatibility


@dataclass(frozen=True, kw_only=True)
class ReviewReceipt:
    """Identity and workspace revision of a committed review."""

    scope: ModelScope
    case_id: ReviewCaseId
    case_version: int
    decision_id: DecisionId
    workspace_revision: int
    member_decision_ids: tuple[DecisionId, ...] = ()
