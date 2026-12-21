"""Public handle for an independently managed model workspace."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, final, overload

from domain_kernel.authoring import UNSET, DraftSession, ModelDraft, Unset
from domain_kernel.bundles import DomainModelBundle, require_valid_bundle
from domain_kernel.discovery.application.commands.continue_discovery_command import (
    ContinueDiscoveryCommand,
)
from domain_kernel.discovery.application.commands.extract_proposals_command import (
    ExtractProposalsCommand,
)
from domain_kernel.discovery.application.commands.resume_discovery_command import (
    ResumeDiscoveryCommand,
)
from domain_kernel.discovery.application.commands.start_discovery_command import (
    StartDiscoveryCommand,
)
from domain_kernel.discovery.application.factories.discovery_resources import DiscoveryResources
from domain_kernel.discovery.application.services.inspect_discovery_service import (
    InspectDiscoveryService,
)
from domain_kernel.discovery.domain.identifiers.candidate_id import CandidateId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.value_objects.interpretation_context import (
    InterpretationContext,
)
from domain_kernel.interchange import rdf_projector, require_disclosure
from domain_kernel.modeling.application.compilation_ports import CompilationTransaction
from domain_kernel.modeling.application.compiler import ModelCompiler
from domain_kernel.modeling.application.dependencies import DependencyTransaction
from domain_kernel.modeling.application.exports import PublicationExport, bundle_payload
from domain_kernel.modeling.application.json_schema_projection import JsonSchemaExporter
from domain_kernel.modeling.application.publication import PublicationService
from domain_kernel.modeling.application.publication_ports import PublicationTransaction
from domain_kernel.modeling.application.rdf_projection import rdf_payload
from domain_kernel.modeling.application.services.definition_queries_service import (
    DefinitionQueriesService,
)
from domain_kernel.modeling.application.validation import (
    CandidateValidation,
    CompositeModelValidator,
)
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.interchange import (
    JsonSchemaProjectionFormat,
    RdfProjectionFormat,
    require_projection_request,
)
from domain_kernel.modeling.domain.process import Process
from domain_kernel.publication.domain.authority import DEFAULT_PRINCIPAL, Principal
from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
from domain_kernel.reconciliation.application.matcher import EvidenceBasedConceptMatcher
from domain_kernel.reconciliation.application.ports import ReconciliationTransaction
from domain_kernel.reconciliation.application.service import Reconciliation
from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
from domain_kernel.reference_packs.application.selection_ports import PackSelectionTransaction
from domain_kernel.review.application.coordinated_review import CoordinatedReview
from domain_kernel.review.application.manual_review import ManualReview
from domain_kernel.review.application.ports import ReviewTransaction
from domain_kernel.review.application.scope_review import ScopeReview
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
from domain_kernel.review.domain.models import ReviewCase, ReviewImpact
from domain_kernel.review.domain.scope import ImpactAssessment
from domain_kernel.shared.application.results.page import Page
from domain_kernel.shared.application.services.deliver_artifact_service import (
    DeliverArtifactService,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.concept import Concept
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.enums.semantic_graph_role import RdfGraphRole
from domain_kernel.shared.domain.errors.definition_kind_mismatch_error import (
    DefinitionKindMismatchError,
)
from domain_kernel.shared.domain.policies.lookup_naming_policy import LookupNamingPolicy
from domain_kernel.shared.domain.value_objects.authored_content import AuthoredContent
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.plans.restore_definition import RestoreDefinition
from domain_kernel.shared.domain.value_objects.plans.retire_definition import RetireDefinition
from domain_kernel.shared.domain.value_objects.plans.revise_definition import ReviseDefinition
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.application.citations import recorded_citation
from domain_kernel.sources.application.ports import SourceTransaction
from domain_kernel.sources.domain.models import Evidence

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterator, Mapping, Sequence

    from domain_kernel.discovery.application.protocols.extract_proposals import (
        ExtractProposals as Extraction,
    )
    from domain_kernel.discovery.application.protocols.inspect_discovery import InspectDiscovery
    from domain_kernel.discovery.application.protocols.run_discovery import RunDiscovery
    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
    from domain_kernel.discovery.domain.types.progress_callback import ProgressCallback
    from domain_kernel.discovery.domain.value_objects.discovery_coverage import DiscoveryCoverage
    from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
    from domain_kernel.discovery.domain.value_objects.relationship_binding import (
        RelationshipBinding,
    )
    from domain_kernel.discovery.domain.value_objects.schema_discovery_options import (
        SchemaDiscoveryOptions,
    )
    from domain_kernel.modeling.application.exports import ExportDestination
    from domain_kernel.modeling.application.protocols.definition_queries import DefinitionQueries
    from domain_kernel.modeling.domain.models import ModelInfo
    from domain_kernel.modeling.domain.publications import PreparedPublication
    from domain_kernel.modeling.domain.snapshots import (
        Candidate,
        PublicationRules,
        ValidationReport,
    )
    from domain_kernel.publication.domain.authority import PublicationAuthorization
    from domain_kernel.reconciliation.application.ports import SimilarityScorer
    from domain_kernel.reconciliation.domain.models import Alignment
    from domain_kernel.reference_packs.domain.contracts import DefinitionBinding, Pattern
    from domain_kernel.reference_packs.domain.packs import ReferencePack
    from domain_kernel.review.domain.decisions import ReviewAction
    from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
    from domain_kernel.review.domain.models import (
        CaseDecision,
        DecisionRecord,
        ReviewReceipt,
    )
    from domain_kernel.shared.application.protocols.catalog_transaction import CatalogTransaction
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.shared.domain.entities.artifact import Artifact
    from domain_kernel.shared.domain.entities.audit_record import AuditRecord
    from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.value_objects.change_set import ChangeSet
    from domain_kernel.shared.domain.value_objects.definition_support import (
        AuthoredOrigin,
        ProposedSupport,
    )
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.sources.domain.models import SourceRevision


@final
class Model:
    """Read the model's captured metadata and attributed history."""

    def __init__(  # noqa: PLR0913 - Bind independent workspace capabilities.
        self,
        *,
        info: ModelInfo,
        resources: UnitOfWorkFactory[CatalogTransaction],
        publication_rules: PublicationRules,
        principal: Principal = DEFAULT_PRINCIPAL,
        artifact_destinations: Mapping[str, ExportDestination] | None = None,
        validator: CompositeModelValidator | None = None,
        extraction: Extraction | None = None,
        similarity_scorer: SimilarityScorer | None = None,
    ) -> None:
        """Bind a detached metadata snapshot to the client's resource factory."""
        self._info = info
        self._principal = principal
        self._extraction = extraction
        self._matcher = EvidenceBasedConceptMatcher(similarity=similarity_scorer)
        self._resources = resources
        self._publication_rules = publication_rules
        self._artifact_destinations = artifact_destinations
        self._validator = CompositeModelValidator() if validator is None else validator

    @property
    def actor(self) -> str:
        """Return the client identity used for writes through this model."""
        return self._principal.actor

    @property
    def info(self) -> ModelInfo:
        """Return the loaded metadata without querying the workspace."""
        return self._info

    @property
    def scope(self) -> ModelScope:
        """Return the stable project and model IDs."""
        return self._info.scope

    async def get_audit_history(
        self,
        *,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[AuditRecord]:
        """Inspect durable events for this model."""
        async with self._resources() as transaction, transaction.begin(read_only=True):
            return await transaction.audit.list(
                project_id=self.scope.project_id,
                model_id=self.scope.model_id,
                limit=limit,
                cursor=cursor,
            )

    @asynccontextmanager
    async def _open_compilation(self) -> AsyncGenerator[CompilationTransaction]:
        async with self._resources() as transaction:
            if not isinstance(transaction, CompilationTransaction):
                raise MissingCapabilityError(
                    message="Configure persistence for compiled model snapshots"
                )
            yield transaction

    @staticmethod
    def _compiler(*, transaction: CompilationTransaction) -> ModelCompiler:
        return ModelCompiler(
            models=transaction.models,
            definitions=transaction.definitions,
            reviews=transaction.reviews,
            compilation=transaction.compilation,
            audit=transaction.audit,
            operations=transaction.operations,
            transaction=transaction,
            packs=transaction.packs if isinstance(transaction, PackSelectionTransaction) else None,
            resolver=transaction.dependencies
            if isinstance(transaction, DependencyTransaction)
            else None,
        )

    async def compile(self) -> Candidate:
        """Capture and save the current reviewed workspace."""
        async with self._open_compilation() as transaction:
            return await self._compiler(transaction=transaction).compile(
                model=self._info, actor=self._principal.actor
            )

    async def get_candidate(self, *, candidate_id: CandidateId) -> Candidate:
        """Read one exact compiled model snapshot."""
        RuntimeTypeValidation.require_exact(
            value=candidate_id, expected=CandidateId, field="Candidate ID"
        )
        async with self._open_compilation() as transaction, transaction.begin(read_only=True):
            stored = await transaction.compilation.get_candidate(
                scope=self.scope,
                candidate_id=candidate_id,
            )
            return stored.candidate

    async def validate(self, *, candidate: Candidate) -> ValidationReport:
        """Evaluate and store findings from the exact captured candidate."""
        async with self._open_compilation() as transaction:
            return await CandidateValidation(
                scope=self.scope,
                compilation=transaction.compilation,
                audit=transaction.audit,
                transaction=transaction,
                validator=self._validator,
            ).validate(candidate=candidate, actor=self._principal.actor)

    @asynccontextmanager
    async def _open_publications(self) -> AsyncGenerator[PublicationTransaction]:
        async with self._resources() as transaction:
            if not isinstance(transaction, PublicationTransaction):
                raise MissingCapabilityError(message="Configure persistence for model publications")
            yield transaction

    def _publication_service(self, *, transaction: PublicationTransaction) -> PublicationService:
        return PublicationService(
            compiler=self._compiler(transaction=transaction),
            compilation=transaction.compilation,
            publications=transaction.publications,
            operations=transaction.operations,
            audit=transaction.audit,
            transaction=transaction,
            validator=self._validator,
            rules=self._publication_rules,
        )

    async def prepare_publication(
        self,
        *,
        idempotency_key: str | None = None,
    ) -> PreparedPublication:
        """Save the inspected candidate and readiness, raising with any saved blockers."""
        async with self._open_publications() as transaction:
            return await self._publication_service(transaction=transaction).prepare(
                model=self.info,
                actor=self._principal.actor,
                idempotency_key=idempotency_key,
            )

    async def get_publication(self, *, publication_id: PublicationId) -> PreparedPublication:
        """Read an exact saved preparation, including a blocked result."""
        RuntimeTypeValidation.require_exact(
            value=publication_id, expected=PublicationId, field="Publication ID"
        )
        async with self._open_publications() as transaction, transaction.begin(read_only=True):
            return await transaction.publications.preparation(
                scope=self.scope,
                publication_id=publication_id,
            )

    async def list_publications(
        self,
        *,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[PreparedPublication]:
        """Page inspected and blocked preparations in the order recorded."""
        async with self._open_publications() as transaction, transaction.begin(read_only=True):
            return await transaction.publications.list_preparations(
                scope=self.scope,
                limit=limit,
                cursor=cursor,
            )

    async def publish(
        self,
        *,
        publication: PreparedPublication,
        approval: PublicationAuthorization | None = None,
        version: str,
        reason: str,
        idempotency_key: str | None = None,
    ) -> DomainModelBundle:
        """Authorize and store the exact inspected publication as a named version."""
        async with self._open_publications() as transaction:
            return await self._publication_service(transaction=transaction).publish(
                model=self.info,
                publication=publication,
                approval=approval,
                version=version,
                actor=self._principal.actor,
                reason=reason,
                idempotency_key=idempotency_key,
            )

    async def get_version(self, *, version: str) -> DomainModelBundle:
        """Open one immutable released version by its exact label."""
        TextValidation.require_text(value=version, field="Release version")
        async with self._open_publications() as transaction, transaction.begin(read_only=True):
            return await transaction.publications.bundle(scope=self.scope, version=version)

    def _destination(
        self, *, bundle: DomainModelBundle, store: str | None, path: str | None, projection: bool
    ) -> tuple[str, str]:
        if store is None and path is None and not projection:
            store = self._principal.default_store
            digest = bundle.content_hash.value.removeprefix("sha256:")
            path = f"releases/{bundle.id.value}/{digest}.json"
        if store is None or path is None:
            raise ValueError("Supply both store and path for an explicit export")
        TextValidation.require_text(value=store, field="Artifact store")
        return store, path

    @staticmethod
    def _check_format(
        *,
        request: JsonSchemaProjectionFormat | RdfProjectionFormat | None,
        role: RdfGraphRole | Unset,
    ) -> None:
        if request is not None:
            require_projection_request(request=request)
            if type(request) not in (JsonSchemaProjectionFormat, RdfProjectionFormat):
                raise TypeError("Only JSON Schema and RDF support managed projection delivery")
        if isinstance(request, RdfProjectionFormat) and role is UNSET:
            raise TypeError("Select an explicit RDF graph role")
        if role is not UNSET and not isinstance(request, RdfProjectionFormat):
            raise TypeError("Select a graph role only for an RDF projection")

    @overload
    async def export(
        self,
        *,
        bundle: DomainModelBundle,
        store: None = None,
        path: None = None,
        format: None = None,
        idempotency_key: str | None = None,
    ) -> Artifact: ...

    @overload
    async def export(
        self,
        *,
        bundle: DomainModelBundle,
        store: str,
        path: str,
        format: JsonSchemaProjectionFormat | None = None,
        idempotency_key: str | None = None,
    ) -> Artifact: ...

    @overload
    async def export(
        self,
        *,
        bundle: DomainModelBundle,
        store: str,
        path: str,
        format: RdfProjectionFormat,
        role: RdfGraphRole,
        idempotency_key: str | None = None,
    ) -> Artifact: ...

    async def export(  # noqa: PLR0913 - Exact source, configured destination and retry key.
        self,
        *,
        bundle: DomainModelBundle,
        store: str | None = None,
        path: str | None = None,
        format: JsonSchemaProjectionFormat | RdfProjectionFormat | None = None,  # noqa: A002 - Public format selector.
        role: RdfGraphRole | Unset = UNSET,
        idempotency_key: str | None = None,
    ) -> Artifact:
        """Write the exact registered release or one assessed projection."""
        request = format
        RuntimeTypeValidation.require_exact(
            value=bundle, expected=DomainModelBundle, field="Published model bundle"
        )
        TextValidation.require_text(value=self._principal.actor, field="Actor")
        self._check_format(request=request, role=role)
        store, path = self._destination(
            bundle=bundle, store=store, path=path, projection=request is not None
        )
        if bundle.scope != self.scope:
            raise ScopeMismatchError
        require_valid_bundle(bundle=bundle)
        async with self._open_publications() as transaction:
            async with transaction.begin(read_only=True):
                registered = await transaction.publications.bundle(
                    scope=self.scope, version=bundle.version
                )
                if registered != bundle:
                    raise StaleStateError(message="Reload the exact registered publication")
            destination = (
                None
                if self._artifact_destinations is None
                else self._artifact_destinations.get(store)
            )
            if destination is None:
                raise MissingCapabilityError(message="Configure the named artifact destination")
            if request is not None:
                require_disclosure(
                    bundle=registered, request=request, authority=destination.authority
                )
            if isinstance(request, RdfProjectionFormat):
                resolved_role = role
                RuntimeTypeValidation.require_exact(
                    value=resolved_role, expected=RdfGraphRole, field="Semantic role"
                )
                if isinstance(resolved_role, Unset):
                    raise TypeError("Select a semantic graph role")
                rendered = await asyncio.to_thread(
                    rdf_payload,
                    projector=rdf_projector(),
                    bundle=registered,
                    request=request,
                    role=resolved_role,
                )
            elif isinstance(request, JsonSchemaProjectionFormat):
                rendered = await asyncio.to_thread(
                    JsonSchemaExporter().export,
                    bundle=registered,
                    request=request,
                )
            else:
                rendered = bundle_payload(bundle=registered, request=request)
            return await PublicationExport(
                actor=self._principal.actor,
                bundle=registered,
                store=store,
                path=path,
                idempotency_key=idempotency_key,
            ).deliver(
                delivery=DeliverArtifactService(
                    audit=transaction.audit,
                    operations=transaction.operations,
                    transaction=transaction,
                ),
                destination=destination,
                payload=rendered,
            )

    async def list_versions(
        self,
        *,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[ModelVersion]:
        """Page immutable released versions in publication order."""
        async with self._open_publications() as transaction, transaction.begin(read_only=True):
            return await transaction.publications.list_versions(
                scope=self.scope,
                limit=limit,
                cursor=cursor,
            )

    async def diff(
        self,
        *,
        before: DomainModelBundle | ModelVersion | Candidate,
        after: DomainModelBundle | ModelVersion | Candidate,
    ) -> ChangeSet:
        """Compare exact workspace snapshots or the direct published baseline."""
        async with self._open_publications() as transaction:
            return await self._publication_service(transaction=transaction).diff(
                model=self.info,
                before=before,
                after=after,
            )

    @asynccontextmanager
    async def _open_review(self) -> AsyncGenerator[ReviewTransaction]:
        async with self._resources() as transaction:
            if not isinstance(transaction, ReviewTransaction):
                raise MissingCapabilityError(
                    message="Configure persistence with manual review support"
                )
            yield transaction

    def _review_service(self, *, transaction: ReviewTransaction) -> ManualReview:
        return ManualReview(
            scope=self.scope,
            definitions=transaction.definitions,
            reviews=transaction.reviews,
            audit=transaction.audit,
            operations=transaction.operations,
            revisions=transaction.revisions,
            transaction=transaction,
            packs=transaction.packs if isinstance(transaction, PackSelectionTransaction) else None,
            resolver=transaction.dependencies
            if isinstance(transaction, DependencyTransaction)
            else None,
        )

    def _coordinated_service(self, *, transaction: ReviewTransaction) -> CoordinatedReview:
        return CoordinatedReview(
            scope=self.scope,
            definitions=transaction.definitions,
            reviews=transaction.reviews,
            audit=transaction.audit,
            operations=transaction.operations,
            revisions=transaction.revisions,
            transaction=transaction,
            packs=transaction.packs if isinstance(transaction, PackSelectionTransaction) else None,
            resolver=transaction.dependencies
            if isinstance(transaction, DependencyTransaction)
            else None,
        )

    async def draft_changes(self, *, authorship: AuthoredOrigin | None = None) -> ModelDraft:
        """Start a detached draft at the current model revision and selected pins."""
        async with self._resources() as transaction, transaction.begin(read_only=True):
            info = await transaction.models.get(
                project_id=self.scope.project_id, name=self.info.name
            )
            if info.scope != self.scope:
                raise InvalidDecisionError(message="Open the current model before drafting.")
            return DraftSession(model_info=info, authorship=authorship)

    async def submit_changes(
        self, *, draft: ModelDraft, reason: str, idempotency_key: str | None = None
    ) -> ReviewCase:
        """Submit one connected change for review and seal it on successful reservation."""
        if not isinstance(draft, DraftSession):
            raise InvalidDecisionError(message="Start a draft on this model.")
        with draft.submission(reason=reason, actor=self._principal.actor, key=idempotency_key) as (
            plan,
            inspected,
        ):
            async with self._open_review() as transaction:
                return await self._coordinated_service(transaction=transaction).submit_plan(
                    actor=self._principal.actor,
                    plan=plan,
                    idempotency_key=idempotency_key,
                    inspected=inspected,
                )

    async def propose_change_plan(
        self,
        *,
        plan: ModelChangePlan,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Reserve one authored plan and its immutable member snapshots."""
        async with self._open_review() as transaction:
            return await self._coordinated_service(transaction=transaction).submit_plan(
                actor=self._principal.actor,
                plan=plan,
                idempotency_key=idempotency_key,
            )

    async def propose_pattern(
        self,
        *,
        pattern: Pattern,
        authorship: AuthoredOrigin | None = None,
        bindings: Sequence[DefinitionBinding] = (),
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Reserve a local graph from an exact selected pack for explicit review."""
        async with self._open_review() as transaction:
            if not isinstance(transaction, PackSelectionTransaction):
                raise MissingCapabilityError(message="Configure durable selected-pack persistence")
            return await self._coordinated_service(transaction=transaction).adopt_pattern(
                actor=self._principal.actor,
                pattern=pattern,
                authorship=authorship,
                bindings=bindings,
                reason=reason,
                idempotency_key=idempotency_key,
                packs=transaction.packs,
            )

    async def propose_reference_alignment(
        self,
        *,
        local_definition: Definition,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Open explicit review of the current local definition and selected reference pack."""
        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).propose_reference_alignment(
                actor=self._principal.actor,
                local_definition=local_definition,
                reason=reason,
                idempotency_key=idempotency_key,
            )

    async def propose_reference_pack_change(
        self,
        *,
        reference_pack: ReferencePack | None,
        expected_workspace_revision: int,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Propose an exact pack selection, or explicitly request its removal."""
        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).propose_pack_change(
                actor=self._principal.actor,
                reference_pack=reference_pack,
                expected_workspace_revision=expected_workspace_revision,
                reason=reason,
                idempotency_key=idempotency_key,
            )

    async def propose_confirmation(
        self,
        *,
        subject: ReviewCase,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Prepare separate review of the evidence confirming an inspected case."""
        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).propose_confirmation(
                actor=self._principal.actor,
                subject=subject,
                reason=reason,
                idempotency_key=idempotency_key,
            )

    async def propose_change_set(
        self,
        *,
        decisions: Sequence[CaseDecision],
        expected_workspace_revision: int,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Group explicit decisions on existing inspected leaf cases."""
        async with self._open_review() as transaction:
            return await self._coordinated_service(transaction=transaction).group_cases(
                actor=self._principal.actor,
                decisions=decisions,
                expected_workspace_revision=expected_workspace_revision,
                reason=reason,
                idempotency_key=idempotency_key,
            )

    async def extract_proposals(
        self,
        *,
        source_revisions: Sequence[SourceRevision],
        additional_instructions: str | None = None,
        prompt_override: str | None = None,
        idempotency_key: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> DiscoveryDraft:
        """Extract evidence-backed typed proposals through the client's configured gateway."""
        if self._extraction is None:
            raise MissingCapabilityError(message="Configure a model gateway to extract proposals.")
        for instructions in (additional_instructions, prompt_override):
            if instructions is not None:
                TextValidation.require_text(value=instructions, field="Discovery instructions")
        context = await self._interpretation_context()
        return await self._extraction.extract(
            command=ExtractProposalsCommand(
                actor=self._principal.actor,
                context=context,
                source_revisions=source_revisions,
                additional_instructions=additional_instructions,
                prompt_override=prompt_override,
                idempotency_key=idempotency_key,
                on_progress=on_progress,
            ),
        )

    def _discovery_workflow(self) -> RunDiscovery:
        """Bind durable writes to this model and its configured extraction gateway."""
        from domain_kernel.discovery.application.services.run_discovery_service import (  # noqa: PLC0415 - Load provider schemas only for discovery writes.
            RunDiscoveryService,
        )

        return RunDiscoveryService(
            scope=self.scope,
            resources=DiscoveryResources(resources=self._resources).discovery,
            extraction=None if self._extraction is None else self._extraction.for_discovery(),
            align=self._align,
        )

    def _inspect_discovery(self) -> InspectDiscovery:
        """Bind run inspection independently of any configured gateway."""
        return InspectDiscoveryService(
            scope=self.scope,
            resources=DiscoveryResources(resources=self._resources).discovery,
        )

    async def discover(  # noqa: PLR0913 - Explicit source selection, prompt and retry identity.
        self,
        *,
        sources: Sequence[SourceRevision],
        additional_instructions: str | None = None,
        prompt_override: str | None = None,
        idempotency_key: str | None = None,
        on_progress: ProgressCallback | None = None,
        schema_options: SchemaDiscoveryOptions | None = None,
    ) -> DiscoveryResult:
        """Discover and prepare review of one or more exact ingested source revisions."""
        return await self._discovery_workflow().discover(
            command=StartDiscoveryCommand(
                actor=self._principal.actor,
                context=await self._interpretation_context(),
                sources=sources,
                additional_instructions=additional_instructions,
                prompt_override=prompt_override,
                idempotency_key=idempotency_key,
                on_progress=on_progress,
                schema_options=schema_options,
            ),
        )

    async def resume_discovery(
        self,
        *,
        run_id: DiscoveryRunId,
        idempotency_key: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> DiscoveryResult:
        """Recover unfinished source work with the original run and prompt."""
        return await self._discovery_workflow().resume(
            command=ResumeDiscoveryCommand(
                actor=self._principal.actor,
                run_id=run_id,
                idempotency_key=idempotency_key,
                on_progress=on_progress,
            ),
        )

    async def get_discovery_run(self, *, run_id: DiscoveryRunId) -> DiscoveryResult:
        """Inspect the current checkpoint for a run in this model."""
        return await self._inspect_discovery().get(run_id=run_id)

    async def get_discovery_coverage(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> DiscoveryCoverage | None:
        """Read completed and deferred omission spans in a pinned source."""
        return await self._inspect_discovery().coverage(run_id=run_id, source=source)

    async def continue_discovery(
        self, *, run_id: DiscoveryRunId, idempotency_key: str | None = None
    ) -> DiscoveryResult:
        """Continue deferred omissions in a linked run without modifying review history."""
        return await self._discovery_workflow().continue_discovery(
            command=ContinueDiscoveryCommand(
                actor=self._principal.actor,
                run_id=run_id,
                context=await self._interpretation_context(),
                idempotency_key=idempotency_key,
            ),
        )

    async def get_relationship_bindings(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> tuple[RelationshipBinding, ...]:
        """Read the resolved and held relationship bindings for an exact source revision."""
        return await self._inspect_discovery().bindings(run_id=run_id, source=source)

    async def get_held_relationships(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> tuple[HeldRelationship, ...]:
        """Read unresolved verified source claims and reopenable evidence for one revision."""
        return await self._inspect_discovery().held_relationships(run_id=run_id, source=source)

    async def list_discovery_runs(
        self,
        *,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[DiscoveryResult]:
        """Page through this model's discovery results."""
        return await self._inspect_discovery().list(limit=limit, cursor=cursor)

    async def _interpretation_context(self) -> InterpretationContext:
        async with self._resources() as transaction, transaction.begin(read_only=True):
            if not isinstance(transaction, ReviewTransaction):
                raise MissingCapabilityError(
                    message="Configure workspace inspection for extraction."
                )
            info = await transaction.models.get(
                project_id=self.scope.project_id, name=self.info.name
            )
            definitions = await transaction.definitions.active(scope=self.scope)
        return InterpretationContext(
            scope=self.scope,
            model_description=info.description,
            workspace_revision=info.revision,
            approved_definitions=definitions,
            reference_pack=info.reference_pack,
            baseline=info.baseline,
            dependencies=info.dependencies,
        )

    @asynccontextmanager
    async def _open_reconciliation(self) -> AsyncGenerator[ReconciliationTransaction]:
        async with self._resources() as transaction:
            if not isinstance(transaction, ReconciliationTransaction):
                raise MissingCapabilityError(
                    message="Configure durable reconciliation persistence."
                )
            yield transaction

    async def propose_alignment(
        self,
        *,
        discovery_id: DiscoveryDraftId,
        idempotency_key: str | None = None,
        ontology_shortlist: bool = False,
    ) -> Alignment:
        """Prepare evidence-backed source and reference review cases."""
        return await self._align(
            actor=self._principal.actor,
            discovery_id=discovery_id,
            idempotency_key=idempotency_key,
            ontology_shortlist=ontology_shortlist,
        )

    async def _align(
        self,
        *,
        actor: str,
        discovery_id: DiscoveryDraftId,
        idempotency_key: str | None,
        ontology_shortlist: bool = False,
    ) -> Alignment:
        """Keep automated checkpoints bound to the run owner across resumptions."""
        async with self._open_reconciliation() as transaction:
            return await Reconciliation(
                transaction=transaction,
                matcher=self._matcher,
                ontology_shortlist=ontology_shortlist,
            ).propose(
                model=self.info,
                actor=actor,
                discovery_id=discovery_id,
                idempotency_key=idempotency_key,
            )

    async def get_alignment(self, *, alignment_id: AlignmentId) -> Alignment:
        """Reopen an exact prepared reconciliation checkpoint."""
        RuntimeTypeValidation.require_exact(
            value=alignment_id, expected=AlignmentId, field="Alignment ID"
        )
        async with self._open_reconciliation() as transaction, transaction.begin(read_only=True):
            return await transaction.reconciliation.get(scope=self.scope, alignment_id=alignment_id)

    async def propose_definition(  # noqa: PLR0913 - The SDK exposes exact authoring inputs.
        self,
        *,
        display_name: str | None = None,
        name: str | None = None,
        meaning: str,
        body: DefinitionBody,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
        evidence: Sequence[Evidence] = (),
        support: ProposedSupport | None = None,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Propose an authored definition for review and retain its reserved name."""
        citations = SequenceValidation.snapshot_sequence(
            items=evidence, item_type=Evidence, field="Evidence"
        )
        async with self._open_review() as transaction:
            if citations:
                if not isinstance(transaction, SourceTransaction):
                    raise MissingCapabilityError(message="Configure source citation persistence")
                async with transaction.begin(read_only=True):
                    for citation in citations:
                        _ = await recorded_citation(
                            repository=transaction.sources,
                            project_id=self.scope.project_id,
                            expected=citation,
                        )
            return await self._review_service(transaction=transaction).propose(
                actor=self._principal.actor,
                name=name,
                display_name=display_name,
                meaning=meaning,
                body=body,
                aliases=aliases,
                terminology=terminology,
                reason=reason,
                evidence=citations,
                support=support,
                idempotency_key=idempotency_key,
            )

    async def propose_definition_revision(  # noqa: PLR0913 - Replace the declared authored fields.
        self,
        *,
        definition_id: DefinitionId,
        expected_revision: int,
        display_name: str,
        meaning: str,
        body: DefinitionBody,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
        evidence: Sequence[Evidence] = (),
        support: ProposedSupport | None = None,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Propose a full next revision of the exact inspected definition."""
        citations = SequenceValidation.snapshot_sequence(
            items=evidence, item_type=Evidence, field="Support evidence"
        )
        aliases = SequenceValidation.snapshot_sequence(
            items=aliases, item_type=str, field="Aliases"
        )
        terms = Terminology() if terminology is None else terminology

        def revised(before: Definition) -> ReviseDefinition:
            return ReviseDefinition(
                before=before,
                proposed_support=support,
                evidence=citations,
                reason=reason,
                content=AuthoredContent(
                    name=before.name,
                    display_name=display_name,
                    meaning=meaning,
                    body=body,
                    aliases=aliases,
                    terminology=terms,
                    schema_origins=before.schema_origins,
                ),
            )

        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).propose_lifecycle(
                actor=self._principal.actor,
                definition_id=definition_id,
                expected_revision=expected_revision,
                idempotency_key=idempotency_key,
                operation=revised,
                intent=RecordCodec.to_value(
                    value=(
                        "revise",
                        display_name,
                        meaning,
                        body,
                        aliases,
                        terms,
                        reason,
                        *((support, citations) if support is not None or citations else ()),
                    )
                ),
            )

    async def propose_definition_retirement(
        self,
        *,
        definition_id: DefinitionId,
        expected_revision: int,
        replacement_ids: Sequence[DefinitionId] = (),
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Propose retaining the current definition as a tombstone."""
        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).propose_lifecycle(
                actor=self._principal.actor,
                definition_id=definition_id,
                expected_revision=expected_revision,
                idempotency_key=idempotency_key,
                operation=lambda before: RetireDefinition(
                    before=before,
                    reason=reason,
                    replacement_ids=replacement_ids,
                ),
                intent=RecordCodec.to_value(value=("retire", replacement_ids, reason)),
            )

    async def propose_definition_restoration(  # noqa: PLR0913 - Pin the revision and its new support.
        self,
        *,
        definition_id: DefinitionId,
        expected_revision: int,
        evidence: Sequence[Evidence] = (),
        support: ProposedSupport | None = None,
        reason: str,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Propose restoring the same identity and stable name."""
        citations = SequenceValidation.snapshot_sequence(
            items=evidence, item_type=Evidence, field="Support evidence"
        )
        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).propose_lifecycle(
                actor=self._principal.actor,
                definition_id=definition_id,
                expected_revision=expected_revision,
                idempotency_key=idempotency_key,
                operation=lambda before: RestoreDefinition(
                    before=before, reason=reason, proposed_support=support, evidence=citations
                ),
                intent=RecordCodec.to_value(
                    value=(
                        "restore",
                        reason,
                        *((support, citations) if support is not None or citations else ()),
                    )
                ),
            )

    async def preview_decision(self, *, case: ReviewCase, decision: ReviewAction) -> ReviewImpact:
        """Inspect prospective effects from the exact supplied case."""
        async with self._open_review() as transaction:
            if case.kind is CaseKind.CHANGE_SET:
                return await self._coordinated_service(transaction=transaction).preview(
                    case=case,
                    decision=decision,
                )
            return await self._review_service(transaction=transaction).preview(
                case=case, decision=decision
            )

    @overload
    async def record_decision(
        self,
        *,
        case: ReviewCase,
        decision: ReviewAction,
        assessments: Sequence[ImpactAssessment] = (),
        idempotency_key: str | None = None,
    ) -> ReviewReceipt: ...

    @overload
    async def record_decision(
        self,
        *,
        preview: ReviewImpact,
        assessments: Sequence[ImpactAssessment] = (),
        idempotency_key: str | None = None,
    ) -> ReviewReceipt: ...

    async def record_decision(
        self,
        *,
        case: ReviewCase | None = None,
        decision: ReviewAction | None = None,
        preview: ReviewImpact | None = None,
        assessments: Sequence[ImpactAssessment] = (),
        idempotency_key: str | None = None,
    ) -> ReviewReceipt:
        """Record a reasoned judgment against a case or its exact read-only preview."""
        if preview is not None:
            if case is not None or decision is not None or type(preview) is not ReviewImpact:
                raise InvalidDecisionError(
                    message="Supply a preview alone or a case with its decision."
                )
            ScopeReview.verify_preview(preview)
            case, decision = preview.case, preview.decision
        if type(case) is not ReviewCase or decision is None:
            raise InvalidDecisionError(message="Inspect a case and supply a decision.")
        judgments = SequenceValidation.snapshot_sequence(
            items=assessments, item_type=ImpactAssessment, field="Impact assessments"
        )
        async with self._open_review() as transaction:
            service = (
                self._coordinated_service(transaction=transaction)
                if case.kind is CaseKind.CHANGE_SET
                else self._review_service(transaction=transaction)
            )
            return await service.decide(
                case=case,
                decision=decision,
                actor=self._principal.actor,
                idempotency_key=idempotency_key,
                preview=preview,
                assessments=judgments,
            )

    async def get_review_case(
        self, *, case_id: ReviewCaseId, version: int | None = None
    ) -> ReviewCase:
        """Open an exact review case in this model."""
        RuntimeTypeValidation.require_exact(
            value=case_id, expected=ReviewCaseId, field="Review case ID"
        )
        async with self._open_review() as transaction, transaction.begin(read_only=True):
            if version is not None:
                RuntimeTypeValidation.require_exact(
                    value=version, expected=int, field="Inspected case version"
                )
                if version < 1:
                    raise ValueError("Select a positive review case version.")
                return await transaction.reviews.get(
                    scope=self.scope, case_id=case_id, version=version
                )
            case = await transaction.reviews.get(scope=self.scope, case_id=case_id, version=None)
            return await ScopeReview(
                transaction=transaction,
                reviews=transaction.reviews,
                definitions=transaction.definitions,
            ).inspect(case)

    async def reopen_review_case(
        self,
        *,
        case: ReviewCase,
        reason: str,
        proposal_ids: Sequence[ProposalId] | None = None,
        idempotency_key: str | None = None,
    ) -> ReviewCase:
        """Prepare a new correction for the selected source occurrences."""
        async with self._open_review() as transaction:
            return await self._review_service(transaction=transaction).reopen_source_case(
                actor=self._principal.actor,
                inspected=case,
                proposal_ids=proposal_ids,
                reason=reason,
                idempotency_key=idempotency_key,
            )

    async def list_review_cases(  # noqa: PLR0913 - Explicit query filters bind continuation.
        self,
        *,
        run_id: DiscoveryRunId | None = None,
        reconciliation_id: AlignmentId | None = None,
        kind: CaseKind | None = None,
        status: CaseStatus | None = None,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[ReviewCase]:
        """Page through inspected review cases in this model."""
        if kind is not None:
            RuntimeTypeValidation.require_exact(value=kind, expected=CaseKind, field="Case kind")
        if status is not None:
            RuntimeTypeValidation.require_exact(
                value=status, expected=CaseStatus, field="Case status"
            )
        if run_id is not None:
            RuntimeTypeValidation.require_exact(
                value=run_id, expected=DiscoveryRunId, field="Discovery run ID"
            )
        if reconciliation_id is not None:
            RuntimeTypeValidation.require_exact(
                value=reconciliation_id, expected=AlignmentId, field="Alignment ID"
            )
        async with self._open_review() as transaction, transaction.begin(read_only=True):
            page = await transaction.reviews.list(
                scope=self.scope,
                kind=kind,
                status=status,
                limit=limit,
                cursor=cursor,
                run_id=run_id,
                reconciliation_id=reconciliation_id,
            )
            scopes = ScopeReview(
                transaction=transaction,
                reviews=transaction.reviews,
                definitions=transaction.definitions,
            )
            return Page(
                items=[await scopes.inspect(item) for item in page.items],
                next_cursor=page.next_cursor,
            )

    async def iter_review_cases(  # noqa: PLR0913 - Preserve all filters accepted by the page API.
        self,
        *,
        run_id: DiscoveryRunId | None = None,
        reconciliation_id: AlignmentId | None = None,
        kind: CaseKind | None = None,
        status: CaseStatus | None = None,
        page_size: int = 50,
        cursor: PageCursor | None = None,
    ) -> AsyncIterator[ReviewCase]:
        """Fetch one page at a time as the caller consumes review cases."""
        continuation = cursor
        while True:
            page = await self.list_review_cases(
                run_id=run_id,
                reconciliation_id=reconciliation_id,
                kind=kind,
                status=status,
                limit=page_size,
                cursor=continuation,
            )
            for case in page.items:
                yield case
            continuation = page.next_cursor
            if continuation is None:
                return

    async def get_review_history(
        self,
        *,
        case_id: ReviewCaseId,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[DecisionRecord]:
        """Inspect committed decisions for the selected case."""
        RuntimeTypeValidation.require_exact(
            value=case_id, expected=ReviewCaseId, field="Review case ID"
        )
        async with self._open_review() as transaction, transaction.begin(read_only=True):
            return await transaction.reviews.history(
                scope=self.scope,
                case_id=case_id,
                limit=limit,
                cursor=cursor,
            )

    @asynccontextmanager
    async def _open_definition_queries(self) -> AsyncGenerator[DefinitionQueries]:
        # Existing adapters expose exact lookup through the Review resource.
        async with self._open_review() as transaction:
            yield DefinitionQueriesService(reader=transaction.definitions, transaction=transaction)

    @overload
    async def get_definition(
        self, *, name: str, definition_id: None = None, revision: int | None = None
    ) -> Definition: ...

    @overload
    async def get_definition(
        self, *, definition_id: DefinitionId, name: None = None, revision: int | None = None
    ) -> Definition: ...

    async def get_definition(
        self,
        *,
        name: str | None = None,
        definition_id: DefinitionId | None = None,
        revision: int | None = None,
    ) -> Definition:
        """Find an exact materialized definition, optionally at a historical revision."""
        return await self._definition(name=name, definition_id=definition_id, revision=revision)

    async def _definition(
        self, *, name: str | None, definition_id: DefinitionId | None, revision: int | None
    ) -> Definition:
        if (name is None) == (definition_id is None):
            raise ValueError("Supply exactly one definition name or ID")
        if name is not None:
            LookupNamingPolicy.require_lookup_name(name=name)
        else:
            RuntimeTypeValidation.require_exact(
                value=definition_id, expected=DefinitionId, field="Definition ID"
            )
        if revision is not None:
            RuntimeTypeValidation.require_exact(
                value=revision, expected=int, field="Definition revision"
            )
            if revision < 1:
                raise ValueError("Definition revision must be positive")
        async with self._open_definition_queries() as queries:
            stored = await queries.get_definition(
                scope=self.scope,
                name=name,
                definition_id=definition_id,
                revision=revision,
            )
        if isinstance(stored.body, ProcessDefinition):
            return Definition.typed_definition(
                value=stored, body_type=ProcessDefinition, view_type=Process
            )
        return stored

    @overload
    async def get_concept(
        self, *, name: str, concept_id: None = None, revision: int | None = None
    ) -> Concept: ...

    @overload
    async def get_concept(
        self, *, concept_id: DefinitionId, name: None = None, revision: int | None = None
    ) -> Concept: ...

    async def get_concept(
        self,
        *,
        name: str | None = None,
        concept_id: DefinitionId | None = None,
        revision: int | None = None,
    ) -> Concept:
        """Return an inspected concept with its local attribute and key reads."""
        value = await self._definition(name=name, definition_id=concept_id, revision=revision)
        concept = Definition.typed_definition(
            value=value, body_type=ConceptDefinition, view_type=Concept
        )
        if not isinstance(concept, Concept):
            raise DefinitionKindMismatchError
        return concept

    @overload
    async def get_process(
        self, *, name: str, process_id: None = None, revision: int | None = None
    ) -> Process: ...

    @overload
    async def get_process(
        self, *, process_id: DefinitionId, name: None = None, revision: int | None = None
    ) -> Process: ...

    async def get_process(
        self,
        *,
        name: str | None = None,
        process_id: DefinitionId | None = None,
        revision: int | None = None,
    ) -> Process:
        """Read an exact process revision with local part inspection."""
        value = await self._definition(name=name, definition_id=process_id, revision=revision)
        if not isinstance(value, Process):
            raise DefinitionKindMismatchError
        return value

    @overload
    async def get_relationship(
        self, *, name: str, relationship_id: None = None, revision: int | None = None
    ) -> Definition[RelationshipDefinition]: ...

    @overload
    async def get_relationship(
        self, *, relationship_id: DefinitionId, name: None = None, revision: int | None = None
    ) -> Definition[RelationshipDefinition]: ...

    async def get_relationship(
        self,
        *,
        name: str | None = None,
        relationship_id: DefinitionId | None = None,
        revision: int | None = None,
    ) -> Definition[RelationshipDefinition]:
        """Return an exact relationship revision."""
        value = await self._definition(name=name, definition_id=relationship_id, revision=revision)
        return Definition.typed_definition(
            value=value,
            body_type=RelationshipDefinition,
            view_type=Definition[RelationshipDefinition],
        )

    @overload
    async def get_unit(
        self, *, name: str, unit_id: None = None, revision: int | None = None
    ) -> Definition[UnitDefinition]: ...

    @overload
    async def get_unit(
        self, *, unit_id: DefinitionId, name: None = None, revision: int | None = None
    ) -> Definition[UnitDefinition]: ...

    async def get_unit(
        self,
        *,
        name: str | None = None,
        unit_id: DefinitionId | None = None,
        revision: int | None = None,
    ) -> Definition[UnitDefinition]:
        """Return an exact unit revision."""
        value = await self._definition(name=name, definition_id=unit_id, revision=revision)
        return Definition.typed_definition(
            value=value, body_type=UnitDefinition, view_type=Definition[UnitDefinition]
        )

    async def list_definitions(
        self,
        *,
        status: DefinitionStatus | None = None,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[Definition]:
        """Page through current definitions within this model."""
        if status is not None:
            RuntimeTypeValidation.require_exact(
                value=status, expected=DefinitionStatus, field="Definition status"
            )
        async with self._open_review() as transaction, transaction.begin(read_only=True):
            return await transaction.definitions.list(
                scope=self.scope,
                status=status,
                limit=limit,
                cursor=cursor,
            )

    async def get_definition_history(
        self,
        *,
        definition_id: DefinitionId,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[Definition]:
        """Inspect immutable revisions for one model-local identity."""
        RuntimeTypeValidation.require_exact(
            value=definition_id, expected=DefinitionId, field="Definition ID"
        )
        async with self._open_review() as transaction, transaction.begin(read_only=True):
            return await transaction.definitions.history(
                scope=self.scope,
                definition_id=definition_id,
                limit=limit,
                cursor=cursor,
            )
