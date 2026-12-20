"""Manual proposal and decision use cases over a short workspace transaction."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, final
from uuid import uuid4

from domain_kernel.modeling.domain.dependencies import dependency_definitions
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.reference_packs.domain.changes import pack_pin
from domain_kernel.reference_packs.domain.dispositions import missing_coverage
from domain_kernel.reference_packs.domain.errors.invalid_reference_pack_error import (
    InvalidReferencePackError,
)
from domain_kernel.reference_packs.domain.packs import ReferencePack
from domain_kernel.review.application.lifecycle import check_inspected, lifecycle_case
from domain_kernel.review.application.ontology_resources import review_ontology_resources
from domain_kernel.review.application.pack_change import (
    PackReview,
    apply_pack_requirements,
    inspect_pack_review,
    require_current_pack_review,
)
from domain_kernel.review.application.proposal_intent import proposal_intent
from domain_kernel.review.application.reference_alignment import (
    inspect_alignment,
    prior_disposition,
)
from domain_kernel.review.application.scope_review import ScopeReview
from domain_kernel.review.application.source_review import (
    affected_confirmations,
    capture_correction,
    check_source_citations,
    reopen_affected_confirmations,
    source_decisions,
)
from domain_kernel.review.application.support import SupportReview
from domain_kernel.review.domain.decisions import (
    AcceptChanges,
    AnswerQuestion,
    ConfirmationMethod,
    ConfirmStatement,
    EditDefinition,
    Exclude,
    MapToDefinition,
    RejectChanges,
)
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.identifiers.decision_id import DecisionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
from domain_kernel.review.domain.models import (
    DecisionRecord,
    ReviewCase,
    ReviewImpact,
    ReviewReceipt,
    corrected_case,
    preview_case,
    resolve_case,
)
from domain_kernel.review.domain.occurrences import (
    effective_occurrences,
    source_effects,
)
from domain_kernel.review.domain.questions import RequirementKind, ReviewRequirement
from domain_kernel.review.domain.scope import scope_digest
from domain_kernel.shared.application.idempotency.idempotency_conflict_error import (
    IdempotencyConflictError,
)
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.audit_record import AuditRecord
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.domain.enums.comparison_kind import ComparisonKind
from domain_kernel.shared.domain.enums.compatibility import Compatibility
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.policies.definition_lifecycle_policy import (
    DefinitionLifecyclePolicy,
)
from domain_kernel.shared.domain.policies.lookup_naming_policy import LookupNamingPolicy
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)
from domain_kernel.shared.domain.validators.definition_support_validation import support_basis
from domain_kernel.shared.domain.value_objects.audit_resource import AuditResource
from domain_kernel.shared.domain.value_objects.change_set import ChangeSet
from domain_kernel.shared.domain.value_objects.definition_support import ProposedSupport
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.audit_id import AuditId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.application.citations import recorded_citation
from domain_kernel.sources.application.ports import SourceTransaction
from domain_kernel.sources.domain.errors.evidence_unavailable_error import EvidenceUnavailableError
from domain_kernel.sources.domain.errors.source_revision_mismatch_error import (
    SourceRevisionMismatchError,
)
from domain_kernel.sources.domain.statements import StatementOrigin

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from domain_kernel.modeling.application.dependencies import PublishedDependencies
    from domain_kernel.reference_packs.application.selection_ports import SelectedPacks
    from domain_kernel.review.application.ports import DefinitionRepository, ReviewRepository
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.scope import ImpactAssessment
    from domain_kernel.shared.application.protocols.audit_repository import AuditRepository
    from domain_kernel.shared.application.protocols.idempotency_repository import (
        IdempotencyRepository,
    )
    from domain_kernel.shared.application.protocols.transaction_manager import TransactionManager
    from domain_kernel.shared.application.protocols.workspace_revisions import WorkspaceRevisions
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.types.lifecycle_operation import LifecycleOperation
    from domain_kernel.shared.domain.value_objects.definition_change import DefinitionChange
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.reference_disposition_change import (
        ReferenceDispositionChange,
    )
    from domain_kernel.shared.domain.value_objects.source_alignment_change import (
        SourceAlignmentChange,
    )
    from domain_kernel.shared.json_value import JsonValue
    from domain_kernel.sources.domain.models import Evidence, SourceRevision


def _resource(
    *,
    identity: ReviewCaseId | DecisionId | DefinitionId,
    revision: int | None,
    value: object,
) -> AuditResource:
    return AuditResource(
        resource_id=identity,
        revision=revision,
        content_hash=Hashing.hash_bytes(content=RecordCodec.encode(value=value)),
    )


def _validate_selection(*, pack: ReferencePack | None) -> None:
    if pack is not None:
        RuntimeTypeValidation.require_exact(
            value=pack, expected=ReferencePack, field="Requested reference pack"
        )
        validation = pack.validate()
        if not validation.valid:
            raise InvalidReferencePackError(issues=validation.issues)


@final
class ManualReview:
    """Coordinate scope checks, domain transitions and the durable review result."""

    def __init__(  # noqa: PLR0913 - Inject the bound capabilities individually.
        self,
        *,
        scope: ModelScope,
        definitions: DefinitionRepository,
        reviews: ReviewRepository,
        audit: AuditRepository,
        operations: IdempotencyRepository,
        revisions: WorkspaceRevisions,
        transaction: TransactionManager,
        packs: SelectedPacks | None = None,
        resolver: PublishedDependencies | None = None,
    ) -> None:
        """Bind only the repositories used during manual review."""
        self._scope = scope
        self._definitions = definitions
        self._reviews = reviews
        self._support = SupportReview(transaction=transaction, reviews=reviews)
        self._scopes = ScopeReview(
            transaction=transaction, reviews=reviews, definitions=definitions
        )
        self._audit = audit
        self._operations = operations
        self._revisions = revisions
        self._transaction = transaction
        self._packs = packs
        self._resolver = resolver

    async def propose(  # noqa: PLR0913 - Public proposal fields participate in request identity.
        self,
        *,
        actor: str,
        name: str | None,
        display_name: str | None,
        meaning: str,
        body: DefinitionBody,
        aliases: Sequence[str],
        terminology: Terminology | None,
        reason: str,
        idempotency_key: str | None,
        evidence: Sequence[Evidence] = (),
        support: ProposedSupport | None = None,
    ) -> ReviewCase:
        """Reserve a proposed definition and record its author without activating it."""
        if support is not None and type(support) is not ProposedSupport:
            raise TypeError("Propose unreviewed support")
        lookup_name, label = LookupNamingPolicy.resolve_names(name=name, display_name=display_name)
        draft = Definition(
            id=DefinitionId(value=uuid4().hex),
            scope=self._scope,
            revision=1,
            name=lookup_name,
            display_name=label,
            meaning=meaning,
            body=body,
            aliases=aliases,
            terminology=Terminology() if terminology is None else terminology,
            rationale=reason,
            basis=EvidenceBasis.HYPOTHESIS if support is None else support_basis(support),
            evidence=evidence,
        )
        case = ReviewCase(
            id=ReviewCaseId(value=uuid4().hex),
            scope=self._scope,
            kind=CaseKind.PROPOSAL,
            status=CaseStatus.PENDING,
            version=1,
            definitions=(draft,),
            proposed_support=support,
            reason=reason,
        )
        invocation = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="propose_change",
            actor=actor,
            key=idempotency_key,
            intent=proposal_intent(case=case),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=invocation, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "review_case" or claim.resource_version != "1":
                    raise InvalidDecisionError(message="The stored proposal outcome is invalid")
                original = await self._reviews.get(
                    scope=self._scope,
                    case_id=ReviewCaseId(value=claim.resource_id),
                    version=1,
                )
                if (
                    original.kind is not CaseKind.PROPOSAL
                    or len(original.definitions) != 1
                    or proposal_intent(case=original) != proposal_intent(case=case)
                ):
                    raise IdempotencyConflictError
                return original
            case = await self._support.capture_run(case=case)
            active = await self._definitions.active(scope=self._scope)
            archives = (
                ()
                if self._resolver is None
                else await self._resolver.materialize(
                    scope=self._scope,
                    pins=await self._resolver.selected(scope=self._scope),
                )
            )
            dependencies = dependency_definitions(scope=self._scope, bundles=archives)
            ontologies = await review_ontology_resources(
                scope=self._scope,
                selected=self._packs,
                dependencies=archives,
            )
            issues = ShapeGraphValidationPolicy.validate_model_shapes(
                scope=self._scope,
                definitions=(*active, draft),
                dependencies=dependencies,
                ontologies=ontologies,
            )
            if issues:
                raise InvalidDecisionError(
                    message="Resolve the proposed definition's shape references first",
                    issues=issues,
                )
            await self._definitions.reserve(definition=draft)
            case = await self._scopes.inspect(case)
            await self._reviews.add(case=case)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=self._scope.project_id,
                    model_id=self._scope.model_id,
                    action=AuditAction.PROPOSE_CHANGE,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    recorded_at=datetime.now(tz=UTC),
                    reason=reason,
                    before=(),
                    after=(_resource(identity=case.id, revision=1, value=case),),
                )
            )
            await self._operations.complete(
                invocation=invocation,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="review_case",
                    resource_id=case.id.value,
                    resource_version="1",
                ),
            )
            return case

    async def propose_lifecycle(  # noqa: PLR0913 - Capture command identity and version separately.
        self,
        *,
        definition_id: DefinitionId,
        expected_revision: int,
        actor: str,
        idempotency_key: str | None,
        intent: JsonValue,
        operation: Callable[[Definition], LifecycleOperation],
    ) -> ReviewCase:
        """Store a pending lifecycle case against an inspected definition revision."""
        RuntimeTypeValidation.require_exact(
            value=definition_id, expected=DefinitionId, field="Definition identity"
        )
        RuntimeTypeValidation.require_exact(
            value=expected_revision, expected=int, field="Expected revision"
        )
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="propose_lifecycle",
            actor=actor,
            key=idempotency_key,
            intent=[definition_id.value, expected_revision, intent],
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "review_case" or claim.resource_version != "1":
                    raise InvalidDecisionError(message="The stored lifecycle outcome is invalid")
                return await self._reviews.get(
                    scope=self._scope,
                    case_id=ReviewCaseId(value=claim.resource_id),
                    version=1,
                )
            before = await self._definitions.get(
                scope=self._scope,
                definition_id=definition_id,
                name=None,
                revision=None,
            )
            if before.revision != expected_revision:
                raise StaleStateError(
                    message="Inspect the current definition before proposing an edit"
                )
            case = lifecycle_case(operation=operation(before))
            if case.proposed_support is not None:
                case = await self._support.capture_run(case=case)
                await self._support.verify(case=case, evidence=tuple(case.definitions[0].evidence))
            case = await self._scopes.inspect(case)
            await self._reviews.add(case=case)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=self._scope.project_id,
                    model_id=self._scope.model_id,
                    action=AuditAction.PROPOSE_CHANGE,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    recorded_at=datetime.now(tz=UTC),
                    reason=case.reason,
                    before=(_resource(identity=before.id, revision=before.revision, value=before),),
                    after=(_resource(identity=case.id, revision=case.version, value=case),),
                )
            )
            await self._operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="review_case",
                    resource_id=case.id.value,
                    resource_version="1",
                ),
            )
            return case

    async def _selected_pack(self) -> ReferencePack:
        pack = None if self._packs is None else await self._packs.get(scope=self._scope)
        if pack is None:
            raise MissingCapabilityError(
                message="Use a workspace with an explicitly selected reference pack"
            )
        return pack

    def _pack_repository(self) -> SelectedPacks:
        if self._packs is None:
            raise MissingCapabilityError(message="Configure durable selected-pack persistence.")
        return self._packs

    async def propose_pack_change(
        self,
        *,
        actor: str,
        reference_pack: ReferencePack | None,
        expected_workspace_revision: int,
        reason: str,
        idempotency_key: str | None,
    ) -> ReviewCase:
        """Reserve an attach, replacement or explicit removal for separate review."""
        RuntimeTypeValidation.require_exact(
            value=expected_workspace_revision, expected=int, field="Expected workspace revision"
        )
        TextValidation.require_text(value=reason, field="Reference change reason")
        _validate_selection(pack=reference_pack)
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="propose_reference_pack_change",
            actor=actor,
            key=idempotency_key,
            intent=RecordCodec.to_value(
                value=(pack_pin(pack=reference_pack), expected_workspace_revision, reason)
            ),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "review_case" or claim.resource_version != "1":
                    raise InvalidDecisionError(
                        message="Inspect the stored reference-pack proposal."
                    )
                return await self._reviews.get(
                    scope=self._scope, case_id=ReviewCaseId(value=claim.resource_id), version=1
                )
            case = await self._reserve_pack_change(
                target=reference_pack, revision=expected_workspace_revision, reason=reason
            )
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=self._scope.project_id,
                    model_id=self._scope.model_id,
                    action=AuditAction.PROPOSE_CHANGE,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    recorded_at=datetime.now(tz=UTC),
                    reason=reason,
                    before=(),
                    after=(_resource(identity=case.id, revision=case.version, value=case),),
                )
            )
            await self._operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="review_case", resource_id=case.id.value, resource_version="1"
                ),
            )
            return case

    async def _reserve_pack_change(
        self, *, target: ReferencePack | None, revision: int, reason: str
    ) -> ReviewCase:
        if await self._revisions.revision(scope=self._scope) != revision:
            raise StaleStateError(message="Reload the workspace before proposing a pack change.")
        for kind in (CaseKind.REFERENCE_PACK_CHANGE, CaseKind.CHANGE_SET):
            pending = await self._reviews.list(
                scope=self._scope, kind=kind, status=CaseStatus.PENDING, limit=1, cursor=None
            )
            if pending.items:
                raise InvalidDecisionError(
                    message="Resolve or reject the pending scope or grouped review."
                )
        current = await self._pack_repository().get(scope=self._scope)
        if pack_pin(pack=current) == pack_pin(pack=target):
            raise InvalidDecisionError(
                message="Choose a different reference pack or request removal."
            )
        effects = await self._pack_effects(before=current, after=target)
        case = ReviewCase(
            id=ReviewCaseId(value=uuid4().hex),
            scope=self._scope,
            kind=CaseKind.REFERENCE_PACK_CHANGE,
            status=CaseStatus.PENDING,
            version=1,
            definitions=(),
            reason=reason,
            guarded_workspace_revision=revision + 1,
            reference_pack_change=effects.change,
        )
        await self._revisions.advance(scope=self._scope, expected_revision=revision)
        await self._reviews.add(case=case)
        return case

    async def _pack_effects(
        self, *, before: ReferencePack | None, after: ReferencePack | None
    ) -> PackReview:
        return await inspect_pack_review(
            reviews=self._reviews,
            scope=self._scope,
            active=await self._definitions.active(scope=self._scope),
            before=before,
            after=after,
        )

    async def _inspect_pack_accept(
        self, *, case: ReviewCase, decision: ReviewAction
    ) -> PackReview | None:
        if case.kind is not CaseKind.REFERENCE_PACK_CHANGE or not isinstance(
            decision, AcceptChanges
        ):
            return None
        change = require_current_pack_review(
            case=case,
            revision=await self._revisions.revision(scope=self._scope),
            current=await self._pack_repository().get(scope=self._scope),
        )
        _validate_selection(pack=change.after)
        effects = await self._pack_effects(before=change.before, after=change.after)
        if effects.change != change:
            raise StaleStateError(message="Inspect a new pack change against current review work.")
        return effects

    async def propose_reference_alignment(
        self,
        *,
        actor: str,
        local_definition: Definition,
        reason: str,
        idempotency_key: str | None,
    ) -> ReviewCase:
        """Request explicit review of one current local definition against its selected pack."""
        if local_definition.scope != self._scope:
            raise ScopeMismatchError
        if local_definition.status is not DefinitionStatus.APPROVED:
            raise InvalidDecisionError(message="Review the local definition before aligning it")
        TextValidation.require_text(value=reason, field="Reference review reason")
        local = Definition.typed_definition(
            value=local_definition,
            body_type=type(local_definition.body),
            view_type=Definition,
        )
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="propose_reference_alignment",
            actor=actor,
            key=idempotency_key,
            intent=RecordCodec.to_value(value=(local, reason)),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "review_case" or claim.resource_version != "1":
                    raise InvalidDecisionError(
                        message="The stored reference review request is invalid"
                    )
                return await self._reviews.get(
                    scope=self._scope,
                    case_id=ReviewCaseId(value=claim.resource_id),
                    version=1,
                )
            pack = await self._selected_pack()
            await check_inspected(repository=self._definitions, before=local)
            prior = await prior_disposition(repository=self._reviews, local=local, pack=pack.pin)
            case = ReviewCase(
                id=ReviewCaseId(value=uuid4().hex),
                scope=self._scope,
                kind=CaseKind.REFERENCE_ALIGNMENT,
                status=CaseStatus.PENDING,
                version=1,
                definitions=(local,),
                reason=reason,
                reference_pack=pack.pin,
                reference_before=prior,
            )
            case = await self._scopes.inspect(case)
            await self._reviews.add(case=case)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=self._scope.project_id,
                    model_id=self._scope.model_id,
                    action=AuditAction.PROPOSE_ALIGNMENT,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    reason=reason,
                    recorded_at=datetime.now(tz=UTC),
                    before=(_resource(identity=local.id, revision=local.revision, value=local),),
                    after=(_resource(identity=case.id, revision=case.version, value=case),),
                )
            )
            await self._operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="review_case",
                    resource_id=case.id.value,
                    resource_version="1",
                ),
            )
            return case

    async def propose_confirmation(
        self,
        *,
        actor: str,
        subject: ReviewCase,
        reason: str,
        idempotency_key: str | None,
    ) -> ReviewCase:
        """Open independent confirmation review for an inspected subject."""
        self._check_scope(case=subject)
        TextValidation.require_text(value=reason, field="Confirmation reason")
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="propose_confirmation",
            actor=actor,
            key=idempotency_key,
            intent=RecordCodec.to_value(value=(subject, reason)),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "review_case":
                    raise StaleStateError(message="Inspect the stored confirmation request.")
                return await self._reviews.get(
                    scope=self._scope,
                    case_id=ReviewCaseId(value=claim.resource_id),
                    version=1,
                )
            current = await self._current(inspected=subject)
            if current.kind not in (
                CaseKind.PROPOSAL,
                CaseKind.DEFINITION_REVISION,
                CaseKind.DEFINITION_RESTORATION,
                CaseKind.QUESTION,
                CaseKind.SOURCE_ALIGNMENT,
            ):
                raise InvalidDecisionError(
                    message="Select a definition, question or source interpretation."
                )
            evidence = tuple(
                dict.fromkeys(
                    (
                        *current.evidence,
                        *(proof for item in current.definitions for proof in item.evidence),
                    )
                )
            )
            case = ReviewCase(
                id=ReviewCaseId(value=uuid4().hex),
                scope=self._scope,
                kind=CaseKind.CONFIRMATION,
                status=CaseStatus.PENDING,
                version=1,
                definitions=current.definitions,
                reason=reason,
                confirmation_subject_id=current.id,
                proposal_ids=current.proposal_ids,
                evidence=evidence,
                run_id=current.run_id,
                discovery_id=current.discovery_id,
                reconciliation_id=current.reconciliation_id,
                requirements=(
                    ReviewRequirement(
                        kind=RequirementKind.EVIDENCE, code="confirmation_required", required=True
                    ),
                ),
            )
            revision = await self._revisions.revision(scope=self._scope)
            await self._revisions.advance(scope=self._scope, expected_revision=revision)
            case = await self._scopes.inspect(case)
            await self._reviews.add(case=case)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=self._scope.project_id,
                    model_id=self._scope.model_id,
                    action=AuditAction.PROPOSE_CHANGE,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    recorded_at=datetime.now(tz=UTC),
                    reason=reason,
                    before=(
                        _resource(identity=current.id, revision=current.version, value=current),
                    ),
                    after=(_resource(identity=case.id, revision=case.version, value=case),),
                )
            )
            await self._operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="review_case", resource_id=case.id.value, resource_version="1"
                ),
            )
            return case

    async def _check_confirmation(self, *, case: ReviewCase, decision: ReviewAction) -> None:
        if (
            not isinstance(decision, (ConfirmStatement, AnswerQuestion))
            or decision.confirmation is None
        ):
            return
        confirmation = decision.confirmation
        if not isinstance(self._transaction, SourceTransaction):
            raise MissingCapabilityError(
                message="Configure exact confirmation evidence persistence."
            )
        subject_sources: set[SourceRevision] = (
            {item.source for item in case.evidence} if case.kind is CaseKind.CONFIRMATION else set()
        )
        for item in confirmation.evidence:
            if item.source in subject_sources:
                raise InvalidDecisionError(
                    message="Select separately captured confirmation evidence."
                )
            try:
                recorded = await recorded_citation(
                    repository=self._transaction.sources,
                    project_id=self._scope.project_id,
                    expected=item,
                )
            except (EvidenceUnavailableError, SourceRevisionMismatchError, ScopeMismatchError):
                raise InvalidDecisionError(
                    message="Select exact stored confirmation evidence from this project."
                ) from None
            origin = recorded.source.origin
            if confirmation.method is ConfirmationMethod.RECORDED and (
                not isinstance(origin, StatementOrigin)
                or origin.speaker != confirmation.confirmed_by
                or origin.stated_at != confirmation.confirmed_at
                or origin.recorded_by != confirmation.recorded_by
                or origin.recorded_at != confirmation.recorded_at
            ):
                raise InvalidDecisionError(
                    message="Use the recorded statement's exact attribution and timestamps."
                )

    async def reopen_source_case(
        self,
        *,
        actor: str,
        inspected: ReviewCase,
        proposal_ids: Sequence[ProposalId] | None,
        reason: str,
        idempotency_key: str | None,
    ) -> ReviewCase:
        """Open a new review case scoped to still-effective selected occurrences."""
        self._check_scope(case=inspected)
        case_id, expected_version = inspected.id, inspected.version
        RuntimeTypeValidation.require_exact(
            value=case_id, expected=ReviewCaseId, field="Review case ID"
        )
        RuntimeTypeValidation.require_exact(
            value=expected_version, expected=int, field="Review case version"
        )
        TextValidation.require_text(value=reason, field="Correction reason")
        selected = (
            None
            if proposal_ids is None
            else SequenceValidation.snapshot_sequence(
                items=proposal_ids,
                item_type=ProposalId,
                field="Selected occurrences",
            )
        )
        request = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="reopen_review_case",
            actor=actor,
            key=idempotency_key,
            intent=RecordCodec.to_value(value=(case_id, expected_version, selected, reason)),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "review_case":
                    raise StaleStateError(message="Inspect the stored correction outcome.")
                return await self._reviews.get(
                    scope=self._scope,
                    case_id=ReviewCaseId(value=claim.resource_id),
                    version=1,
                )
            original = await self._reviews.get(scope=self._scope, case_id=case_id, version=None)
            if original != inspected:
                raise StaleStateError(message="Reload the exact source review before reopening it.")
            case = await capture_correction(
                repository=self._reviews, original=original, selected=selected, reason=reason
            )
            revision = await self._revisions.revision(scope=self._scope)
            await self._revisions.advance(scope=self._scope, expected_revision=revision)
            case = await self._scopes.inspect(case)
            await self._reviews.add(case=case)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=self._scope.project_id,
                    model_id=self._scope.model_id,
                    action=AuditAction.REOPEN_REVIEW_CASE,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    recorded_at=datetime.now(tz=UTC),
                    reason=reason,
                    before=(
                        _resource(identity=original.id, revision=original.version, value=original),
                    ),
                    after=(_resource(identity=case.id, revision=case.version, value=case),),
                )
            )
            await self._operations.complete(
                invocation=request,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="review_case", resource_id=case.id.value, resource_version="1"
                ),
            )
            return case

    async def _source_changes(
        self,
        *,
        case: ReviewCase,
        decision: ReviewAction,
    ) -> tuple[SourceAlignmentChange, ...]:
        if case.kind is not CaseKind.SOURCE_ALIGNMENT or not isinstance(
            decision, (MapToDefinition, Exclude, AcceptChanges, EditDefinition)
        ):
            return ()
        if isinstance(decision, MapToDefinition):
            target = decision.definition
            if target.scope != self._scope:
                raise ScopeMismatchError
            if target.status is not DefinitionStatus.APPROVED:
                raise InvalidDecisionError(message="Inspect the approved local meaning.")
            await check_inspected(repository=self._definitions, before=target)
            if target.body.kind is not case.definitions[0].body.kind:
                raise InvalidDecisionError(message="Map meanings with the same definition kind.")
        await check_source_citations(transaction=self._transaction, case=case)
        decisions = await source_decisions(repository=self._reviews, scope=self._scope)
        return source_effects(
            case=case, decision=decision, effective=effective_occurrences(decisions=decisions)
        )

    async def _reference_changes(
        self,
        *,
        case: ReviewCase,
        decision: ReviewAction,
    ) -> tuple[ReferenceDispositionChange, ...]:
        if case.kind is not CaseKind.REFERENCE_ALIGNMENT or isinstance(decision, RejectChanges):
            return ()
        local = case.definitions[0]
        pack = await self._selected_pack()
        await check_inspected(repository=self._definitions, before=local)
        previous = await prior_disposition(repository=self._reviews, local=local, pack=pack.pin)
        return inspect_alignment(case=case, decision=decision, pack=pack, previous=previous)

    def _check_scope(self, *, case: ReviewCase) -> None:
        RuntimeTypeValidation.require_exact(
            value=case, expected=ReviewCase, field="Inspected review case"
        )
        if case.scope != self._scope:
            raise InvalidDecisionError(message="Use a review case from this model workspace")

    async def _current(self, *, inspected: ReviewCase) -> ReviewCase:
        return await self._scopes.current(inspected)

    async def _impact(
        self, *, case: ReviewCase, decision: ReviewAction, pack_review: PackReview | None
    ) -> tuple[ReviewImpact, DecisionRecord | None]:
        amendments = preview_case(case=case, decision=decision)
        # A confirmation committed after we read the proofs must invalidate the approval.
        revision = await self._revisions.revision(scope=self._scope)
        if pack_review is not None:
            change = pack_review.change
            return ReviewImpact(
                changes=ChangeSet(
                    scope=self._scope,
                    comparison=ComparisonKind.PROPOSAL,
                    compatibility=Compatibility.UNDETERMINED,
                    changes=(),
                    before_reference_pack=pack_pin(pack=change.before),
                    after_reference_pack=pack_pin(pack=change.after),
                    reference_disposition_changes=pack_review.disposals,
                ),
                workspace_revision=revision,
                affected_case_ids=(
                    case.id,
                    *change.superseded_case_ids,
                    *(item.id for item in pack_review.mixed),
                ),
                invalidated_decision_ids=tuple(
                    item.before.decision_id
                    for item in pack_review.disposals
                    if item.before is not None and item.before.decision_id is not None
                ),
                blockers=missing_coverage(dispositions=(), pack=change.after),
                reference_pack_change=change,
            ), None
        await self._check_confirmation(case=case, decision=decision)
        proof = None
        if amendments:
            effective = corrected_case(case=case, decision=decision)
            proofs = await self._support.confirmations(scope=self._scope, cases=(effective,))
            proof = proofs.get(case.id)
            amendments = await self._support.inspect(
                case=effective, definitions=amendments, proof=proof
            )
        changes = tuple(
            DefinitionLifecyclePolicy.definition_change(before=case.before_definition, after=item)
            for item in amendments
        )
        issues = ()
        if changes:
            if case.before_definition is not None:
                await check_inspected(repository=self._definitions, before=case.before_definition)
            active = await self._definitions.active(scope=self._scope)
            case.require_current_endpoints(active=active, proposed=amendments)
            archives = (
                ()
                if self._resolver is None
                else await self._resolver.materialize(
                    scope=self._scope,
                    pins=await self._resolver.selected(scope=self._scope),
                )
            )
            dependencies = dependency_definitions(scope=self._scope, bundles=archives)
            ontologies = await review_ontology_resources(
                scope=self._scope,
                selected=self._packs,
                dependencies=archives,
            )
            issues = DefinitionLifecyclePolicy.check_definition_changes(
                scope=self._scope,
                active=active,
                changes=changes,
                dependencies=dependencies,
                ontologies=ontologies,
            )
        reference_changes = await self._reference_changes(case=case, decision=decision)
        occurrence_changes = await self._source_changes(case=case, decision=decision)
        impacted = (case.id,)
        if occurrence_changes and case.correction_of_case_id is not None:
            confirmations = await affected_confirmations(repository=self._reviews, correction=case)
            impacted = (case.id, case.correction_of_case_id, *(item.id for item in confirmations))
        return ReviewImpact(
            changes=ChangeSet(
                scope=self._scope,
                comparison=ComparisonKind.PROPOSAL,
                compatibility=Compatibility.COMPATIBLE,
                changes=changes,
                reference_disposition_changes=reference_changes,
                source_alignment_changes=occurrence_changes,
            ),
            workspace_revision=revision,
            affected_case_ids=impacted,
            blockers=issues,
            reference_pack_change=case.reference_pack_change,
        ), proof

    async def preview(self, *, case: ReviewCase, decision: ReviewAction) -> ReviewImpact:
        """Recheck the inspected case and calculate effects without writes."""
        self._check_scope(case=case)
        async with self._transaction.begin(read_only=True):
            current = await self._current(inspected=case)
            impact, proof = await self._impact(
                case=current,
                decision=decision,
                pack_review=await self._inspect_pack_accept(case=current, decision=decision),
            )
            return await self._scopes.evaluate(
                case=case,
                decision=decision,
                impact=impact,
                subjects=((current, decision),),
                proofs=() if proof is None else (proof,),
            )

    async def decide(  # noqa: PLR0913 - Preserve the inspected judgment, replay key and attribution.
        self,
        *,
        case: ReviewCase,
        decision: ReviewAction,
        actor: str,
        idempotency_key: str | None,
        preview: ReviewImpact | None = None,
        assessments: tuple[ImpactAssessment, ...] = (),
    ) -> ReviewReceipt:
        """Commit inspected effects, decision, audit and replay receipt atomically."""
        self._check_scope(case=case)
        invocation = Invocation.resolve(
            project_id=self._scope.project_id,
            model_id=self._scope.model_id,
            operation="decide_review",
            actor=actor,
            key=idempotency_key,
            intent=RecordCodec.to_value(value=(case, decision, *assessments)),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=invocation, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "decision":
                    raise InvalidDecisionError(message="The stored decision outcome is invalid")
                return await self._reviews.receipt(
                    scope=self._scope,
                    decision_id=DecisionId(value=claim.resource_id),
                )
            current = await self._current(inspected=case)
            receipt = await self._commit(
                case=current,
                decision=decision,
                actor=actor,
                inspected=case,
                preview=preview,
                assessments=assessments,
            )
            await self._operations.complete(
                invocation=invocation,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="decision",
                    resource_id=receipt.decision_id.value,
                    resource_version=Hashing.hash_bytes(
                        content=RecordCodec.encode(value=receipt)
                    ).value,
                ),
            )
            return receipt

    def _amendments(  # noqa: PLR0913 - Use the exact inspected commit context.
        self,
        *,
        impact: ReviewImpact,
        case: ReviewCase,
        proof: DecisionRecord | None,
        decision: ReviewAction,
        identity: DecisionId,
        actor: str,
        recorded_at: datetime,
    ) -> tuple[DefinitionChange, ...]:
        amended: list[DefinitionChange] = []
        for change in impact.definition_changes:
            committed = [
                self._support.bind(
                    case=corrected_case(case=case, decision=decision),
                    definition=value,
                    proof=proof,
                    identity=identity,
                    action=decision,
                    actor=actor,
                    now=recorded_at,
                )
                for value in change.after
            ]
            amended.append(replace(change, after=tuple(committed)))
        return tuple(amended)

    async def _commit(  # noqa: PLR0913 - Compare detached and current inputs within this transaction.
        self,
        *,
        case: ReviewCase,
        decision: ReviewAction,
        actor: str,
        inspected: ReviewCase,
        preview: ReviewImpact | None,
        assessments: tuple[ImpactAssessment, ...],
    ) -> ReviewReceipt:
        pack_review = await self._inspect_pack_accept(case=case, decision=decision)
        impact, proof = await self._impact(case=case, decision=decision, pack_review=pack_review)
        impact = await self._scopes.evaluate(
            case=inspected,
            decision=decision,
            impact=impact,
            subjects=((case, decision),),
            proofs=() if proof is None else (proof,),
        )
        identity = DecisionId(value=uuid4().hex)
        review = await self._scopes.authorize(
            impact=impact, preview=preview, assessments=assessments, identity=identity, actor=actor
        )
        if pack_review is None and any(
            item.code != "impact_assessment_required" for item in impact.blockers
        ):
            raise InvalidDecisionError(
                message="Inspect and resolve the preview's shape blockers", issues=impact.blockers
            )
        if isinstance(decision, (ConfirmStatement, AnswerQuestion)) and (
            decision.confirmation is not None
            and decision.confirmation.method is ConfirmationMethod.AUTHENTICATED
            and decision.confirmation.authenticated_actor != actor
        ):
            raise InvalidDecisionError(
                message="Submit an authenticated confirmation as its verified actor."
            )
        recorded_at = datetime.now(tz=UTC)
        resolved = resolve_case(
            case=case,
            decision=decision,
            actor=actor,
            expected_version=case.version,
            now=recorded_at,
            decision_id=identity,
        )
        resolved = replace(resolved, review=review)
        amended = self._amendments(
            impact=impact,
            case=case,
            proof=proof,
            decision=decision,
            identity=identity,
            actor=actor,
            recorded_at=recorded_at,
        )
        revision = impact.workspace_revision
        changed_pack_cases: tuple[ReviewCase, ...] = ()
        if isinstance(decision, RejectChanges):
            if case.kind is CaseKind.PROPOSAL:
                await self._definitions.release(definition=case.definitions[0])
        else:
            for change in amended:
                for definition in change.after:
                    if case.kind is CaseKind.SOURCE_ALIGNMENT:
                        await self._definitions.reserve(definition=case.definitions[0])
                    await self._definitions.append(definition=definition)
            await self._revisions.advance(scope=self._scope, expected_revision=revision)
            revision += 1
        if pack_review is not None:
            transition = pack_review.change
            await self._pack_repository().replace(
                scope=self._scope, previous=pack_pin(pack=transition.before), pack=transition.after
            )
            changed_pack_cases = await apply_pack_requirements(
                reviews=self._reviews, effects=pack_review, decision_id=identity, case_id=case.id
            )
        await self._reviews.save(case=resolved, expected_version=case.version)
        if impact.source_alignment_changes and case.correction_of_case_id is not None:
            confirmations = await affected_confirmations(repository=self._reviews, correction=case)
            await reopen_affected_confirmations(
                repository=self._reviews,
                correction=case,
                affected=confirmations,
                inspect=self._scopes.inspect,
            )
        receipt = ReviewReceipt(
            scope=self._scope,
            case_id=case.id,
            case_version=resolved.version,
            decision_id=identity,
            workspace_revision=revision,
        )
        record = DecisionRecord(
            id=identity,
            scope_digest=scope_digest(review),
            scope=self._scope,
            case_id=case.id,
            case_version=case.version,
            action=decision,
            actor=actor,
            recorded_at=recorded_at,
            proposal_ids=tuple(case.proposal_ids),
            reference_pack_change=case.reference_pack_change,
            supersedes_decision_id=(
                case.correction_of_decision_id if impact.source_alignment_changes else None
            ),
            applied_changes=replace(
                impact.changes,
                changes=amended,
                source_alignment_changes=tuple(
                    replace(change, after=replace(change.after, decision_id=identity))
                    if change.after is not None
                    else change
                    for change in impact.source_alignment_changes
                ),
                reference_disposition_changes=tuple(
                    replace(change, after=replace(change.after, decision_id=identity))
                    if change.after is not None
                    else change
                    for change in impact.changes.reference_disposition_changes
                ),
            ),
        )
        await self._reviews.record(decision=record, receipt=receipt)
        await self._audit.append(
            record=AuditRecord(
                id=AuditId(value=uuid4().hex),
                project_id=self._scope.project_id,
                model_id=self._scope.model_id,
                action=AuditAction.DECIDE_REVIEW,
                outcome=AuditOutcome.SUCCEEDED,
                actor=actor,
                recorded_at=recorded_at,
                reason=decision.reason,
                before=(
                    _resource(identity=case.id, revision=case.version, value=case),
                    *(
                        _resource(identity=item.id, revision=item.version, value=item)
                        for item in (
                            ()
                            if pack_review is None
                            else (*pack_review.obsolete, *pack_review.mixed)
                        )
                    ),
                ),
                after=(
                    _resource(identity=case.id, revision=resolved.version, value=resolved),
                    _resource(identity=identity, revision=None, value=record),
                    *(
                        _resource(identity=item.id, revision=item.version, value=item)
                        for item in changed_pack_cases
                    ),
                    *(
                        _resource(identity=value.id, revision=value.revision, value=value)
                        for change in amended
                        for value in change.after
                    ),
                ),
            )
        )
        return receipt
