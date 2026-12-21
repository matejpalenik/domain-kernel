"""Domain Kernel's public SDK namespace."""

from importlib import import_module
from typing import TYPE_CHECKING

from domain_kernel.authoring import UNSET, DomainModelBuilder, ModelDraft, Unset
from domain_kernel.bundles import BundleValidation, DomainModelBundle, validate_bundle
from domain_kernel.composition import compose_models, slice_model
from domain_kernel.configuration_error import ConfigurationError
from domain_kernel.diagnostics import (
    ConfigurationReport,
    ConfigurationSetting,
    ConfigurationSource,
    DatabaseCompatibilityError,
    DatabaseInitialization,
    DatabaseInspection,
)
from domain_kernel.discovery.api.discovery_input import DiscoveryInput
from domain_kernel.discovery.api.discovery_pipeline import DiscoveryPipeline
from domain_kernel.discovery.api.evidence_reader import EvidenceReader
from domain_kernel.discovery.api.proposal_validator import ProposalValidator
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.requests.model_request import ModelRequest
from domain_kernel.discovery.application.results.model_response import ModelResponse
from domain_kernel.discovery.application.results.validated_batch import ValidatedBatch
from domain_kernel.discovery.domain.enums.answer_status import AnswerStatus
from domain_kernel.discovery.domain.enums.evidence_page_status import EvidencePageStatus
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.enums.proposal_outcome import ProposalOutcome
from domain_kernel.discovery.domain.enums.reinvocation_safety import ReinvocationSafety
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.discovery.domain.identifiers.candidate_id import CandidateId
from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
from domain_kernel.discovery.domain.identifiers.evidence_cursor import EvidenceCursor
from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
from domain_kernel.discovery.domain.identifiers.obligation_id import ObligationId
from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import StrategyInvocationId
from domain_kernel.discovery.domain.identifiers.validation_report_id import ValidationReportId
from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
from domain_kernel.discovery.domain.snapshots.proposal import Proposal
from domain_kernel.discovery.domain.types.source_role import SourceRole
from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.discovery.domain.value_objects.cell_claim import CellClaim
from domain_kernel.discovery.domain.value_objects.competency_question import CompetencyQuestion
from domain_kernel.discovery.domain.value_objects.context_definition import ContextDefinition
from domain_kernel.discovery.domain.value_objects.definition_proposal import DefinitionProposal
from domain_kernel.discovery.domain.value_objects.discovery_answer import DiscoveryAnswer
from domain_kernel.discovery.domain.value_objects.discovery_context import DiscoveryContext
from domain_kernel.discovery.domain.value_objects.discovery_coverage import DiscoveryCoverage
from domain_kernel.discovery.domain.value_objects.discovery_failure import DiscoveryFailure
from domain_kernel.discovery.domain.value_objects.discovery_gap import DiscoveryGap
from domain_kernel.discovery.domain.value_objects.discovery_outcome import DiscoveryOutcome
from domain_kernel.discovery.domain.value_objects.discovery_progress import DiscoveryProgress
from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
from domain_kernel.discovery.domain.value_objects.discovery_source_context import (
    DiscoverySourceContext,
)
from domain_kernel.discovery.domain.value_objects.discovery_window import DiscoveryWindow
from domain_kernel.discovery.domain.value_objects.endpoint_binding import EndpointBinding
from domain_kernel.discovery.domain.value_objects.evidence_capture import EvidenceCapture
from domain_kernel.discovery.domain.value_objects.evidence_entry import EvidenceEntry
from domain_kernel.discovery.domain.value_objects.evidence_manifest import EvidenceManifest
from domain_kernel.discovery.domain.value_objects.evidence_page import EvidencePage
from domain_kernel.discovery.domain.value_objects.evidence_read_limits import EvidenceReadLimits
from domain_kernel.discovery.domain.value_objects.extraction_provenance import ExtractionProvenance
from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
from domain_kernel.discovery.domain.value_objects.interpretation_context import (
    InterpretationContext,
)
from domain_kernel.discovery.domain.value_objects.pipeline_descriptor import PipelineDescriptor
from domain_kernel.discovery.domain.value_objects.proposal_assertion import ProposalAssertion
from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
from domain_kernel.discovery.domain.value_objects.proposal_citation import ProposalCitation
from domain_kernel.discovery.domain.value_objects.proposal_group import ProposalGroup
from domain_kernel.discovery.domain.value_objects.proposal_limits import ProposalLimits
from domain_kernel.discovery.domain.value_objects.proposal_member import ProposalMember
from domain_kernel.discovery.domain.value_objects.record_claim import RecordClaim
from domain_kernel.discovery.domain.value_objects.relationship_binding import RelationshipBinding
from domain_kernel.discovery.domain.value_objects.reported_usage import ReportedUsage
from domain_kernel.discovery.domain.value_objects.schema_discovery_options import (
    SchemaDiscoveryOptions,
)
from domain_kernel.discovery.domain.value_objects.text_claim import TextClaim
from domain_kernel.interchange import (
    ReasoningModelValidator,
    load_linkml,
    project_linkml,
    project_semantics,
)
from domain_kernel.modeling.api.model import Model
from domain_kernel.modeling.application.contracts.export_payload import ExportPayload
from domain_kernel.modeling.application.errors.missing_dependency_error import (
    MissingDependencyError,
)
from domain_kernel.modeling.application.ontology import (
    OntologyAdapter,
    OntologyModuleExtractor,
    OntologyReasoner,
)
from domain_kernel.modeling.application.validation_ports import SemanticValidator
from domain_kernel.modeling.domain.composition import (
    ModelComposition,
    ModelSlice,
    SliceDefinition,
    TraversalDirection,
)
from domain_kernel.modeling.domain.enums.definition_change_kind import DefinitionChangeKind
from domain_kernel.modeling.domain.enums.definition_kind import DefinitionKind
from domain_kernel.modeling.domain.enums.definition_origin import DefinitionOrigin
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.enums.model_kind import ModelKind
from domain_kernel.modeling.domain.errors.definition_already_exists_error import (
    DefinitionAlreadyExistsError,
)
from domain_kernel.modeling.domain.errors.definition_not_found_error import DefinitionNotFoundError
from domain_kernel.modeling.domain.errors.invalid_bundle_error import InvalidBundleError
from domain_kernel.modeling.domain.errors.invalid_schema_error import InvalidSchemaError
from domain_kernel.modeling.domain.errors.model_already_exists_error import ModelAlreadyExistsError
from domain_kernel.modeling.domain.errors.model_not_found_error import ModelNotFoundError
from domain_kernel.modeling.domain.errors.process_part_not_found_error import (
    ProcessPartNotFoundError,
)
from domain_kernel.modeling.domain.errors.projection_blocked_error import ProjectionBlockedError
from domain_kernel.modeling.domain.errors.unsupported_bundle_version_error import (
    UnsupportedBundleVersionError,
)
from domain_kernel.modeling.domain.identifiers.activity_id import ActivityId
from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
from domain_kernel.modeling.domain.identifiers.condition_id import ConditionId
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.identifiers.event_id import EventId
from domain_kernel.modeling.domain.identifiers.flow_id import FlowId
from domain_kernel.modeling.domain.identifiers.gateway_id import GatewayId
from domain_kernel.modeling.domain.identifiers.key_id import KeyId
from domain_kernel.modeling.domain.identifiers.model_id import ModelId
from domain_kernel.modeling.domain.identifiers.role_id import RoleId
from domain_kernel.modeling.domain.interchange import (
    IdentityBinding,
    JsonSchemaDocument,
    JsonSchemaMapping,
    JsonSchemaProjection,
    JsonSchemaProjectionFormat,
    LinkmlMapping,
    LinkmlProjectionFormat,
    LinkmlSyntax,
    MappingDescriptor,
    ProjectionAssessment,
    ProjectionAuthority,
    ProjectionAvailability,
    ProjectionDisclosure,
    ProjectionFeature,
    ProjectionFinding,
    ProjectionFormat,
    ProjectionLocation,
    ProjectionRemedy,
    RdfDocument,
    RdfMapping,
    RdfProjection,
    RdfProjectionFormat,
    RdfSyntax,
    RepresentationSupport,
    SemanticOntologyDependency,
    UnitAnnotation,
    UnitBindingAnnotation,
    ValidationGraphs,
    ValidationResponsibility,
)
from domain_kernel.modeling.domain.linkml import (
    LinkmlProjection,
    OpenValueSetAnnotation,
    SchemaDocument,
    SchemaImportResult,
)
from domain_kernel.modeling.domain.models import ModelInfo, ReferencePackPin
from domain_kernel.modeling.domain.process import Process
from domain_kernel.modeling.domain.projections import Projection
from domain_kernel.modeling.domain.publications import Approval, PreparedPublication
from domain_kernel.modeling.domain.semantics import (
    OntologyModuleResult,
    ReasoningRequest,
    ReasoningResult,
)
from domain_kernel.modeling.domain.snapshots import (
    Candidate,
    DependencyChange,
    ModelContent,
    PublicationRules,
    Readiness,
    ReadinessCheck,
    ReviewSnapshot,
    ValidationReport,
    VisibleQuestion,
)
from domain_kernel.ontologies import (
    extract_ontology_module,
    load_ontology,
    reason_ontology,
    serialize_ontology,
    transcode_ontology,
)
from domain_kernel.projects.domain.errors.project_already_exists_error import (
    ProjectAlreadyExistsError,
)
from domain_kernel.projects.domain.errors.project_not_found_error import ProjectNotFoundError
from domain_kernel.projects.domain.identifiers.project_id import ProjectId
from domain_kernel.projects.domain.project_info import ProjectInfo
from domain_kernel.publication.domain.authority import AuthorizationError, PublicationAuthorization
from domain_kernel.publication.domain.errors.publication_blocked_error import (
    PublicationBlockedError,
)
from domain_kernel.publication.domain.errors.publication_not_found_error import (
    PublicationNotFoundError,
)
from domain_kernel.publication.domain.errors.version_exists_error import VersionExistsError
from domain_kernel.publication.domain.identifiers.bundle_id import BundleId
from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
from domain_kernel.reconciliation.domain.identifiers.alignment_suggestion_id import (
    AlignmentSuggestionId,
)
from domain_kernel.reconciliation.domain.identifiers.mapping_id import MappingId
from domain_kernel.reconciliation.domain.models import (
    Alignment,
    AlignmentLayer,
    AlignmentStatus,
    AlignmentSuggestion,
)
from domain_kernel.reference_packs.api.packs import (
    ReferencePack,
    ReferencePackBuild,
    ReferencePackImport,
    ReferencePackSpec,
)
from domain_kernel.reference_packs.domain.changes import ReferencePackChange
from domain_kernel.reference_packs.domain.contracts import (
    DefinitionBinding,
    MappingRelation,
    ObligationKind,
    PackMaturity,
    Pattern,
    PatternAdoption,
    ReferenceAlignment,
    ReferenceAssetKind,
    ReferenceDefinition,
    ReferenceOrigin,
    ReferencePackComposition,
    ReferencePackDependency,
    ReferencePackImportManifest,
    ReferencePackObligation,
    ReferencePackValidation,
)
from domain_kernel.reference_packs.domain.errors.invalid_reference_pack_error import (
    InvalidReferencePackError,
)
from domain_kernel.reference_packs.domain.errors.pattern_not_found_error import PatternNotFoundError
from domain_kernel.reference_packs.domain.errors.reference_pack_not_found_error import (
    ReferencePackNotFoundError,
)
from domain_kernel.reference_packs.domain.errors.unsupported_reference_pack_version_error import (
    UnsupportedReferencePackVersionError,
)
from domain_kernel.reference_packs.domain.identifiers.pattern_id import PatternId
from domain_kernel.reference_packs.domain.identifiers.reference_definition_id import (
    ReferenceDefinitionId,
)
from domain_kernel.review.api.review import ConfirmStatement
from domain_kernel.review.domain.decisions import (
    AcceptChanges,
    AnswerQuestion,
    ApproveLocalExtension,
    Confirmation,
    ConfirmationMethod,
    Defer,
    EditDefinition,
    Exclude,
    KeepNonblockingQuestion,
    MapToDefinition,
    MapToReference,
    RejectChanges,
    ReviewAction,
)
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.enums.review_action_kind import ReviewActionKind
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.identifiers.approval_id import ApprovalId
from domain_kernel.review.domain.identifiers.change_plan_id import ChangePlanId
from domain_kernel.review.domain.identifiers.decision_id import DecisionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
from domain_kernel.review.domain.models import (
    CaseDecision,
    DecisionRecord,
    ReviewCase,
    ReviewImpact,
    ReviewReceipt,
)
from domain_kernel.review.domain.questions import (
    Question,
    QuestionDisposition,
    RequirementKind,
    ReviewRequirement,
)
from domain_kernel.review.domain.scope import (
    DiscoveryScope,
    ImpactAssessment,
    ReviewClosure,
    ReviewGap,
    ScopeDisposition,
    ScopedReview,
)
from domain_kernel.shared.application.errors.artifact_conflict_error import ArtifactConflictError
from domain_kernel.shared.application.idempotency.idempotency_conflict_error import (
    IdempotencyConflictError,
)
from domain_kernel.shared.application.idempotency.operation_in_progress_error import (
    OperationInProgressError,
)
from domain_kernel.shared.application.protocols.artifact_store import ArtifactStore
from domain_kernel.shared.application.requests.artifact_write_request import ArtifactWriteRequest
from domain_kernel.shared.application.results.page import Page
from domain_kernel.shared.application.results.page_cursor import PageCursor
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.diagnostics.issue_severity import IssueSeverity
from domain_kernel.shared.domain.entities.activity import Activity
from domain_kernel.shared.domain.entities.artifact import Artifact
from domain_kernel.shared.domain.entities.attribute_definition import AttributeDefinition
from domain_kernel.shared.domain.entities.audit_record import AuditRecord
from domain_kernel.shared.domain.entities.concept import Concept
from domain_kernel.shared.domain.entities.condition import Condition
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.entities.event import Event
from domain_kernel.shared.domain.entities.flow import Flow
from domain_kernel.shared.domain.entities.gateway import Gateway
from domain_kernel.shared.domain.entities.key_definition import KeyDefinition
from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan
from domain_kernel.shared.domain.entities.role import Role
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.domain.enums.check_outcome import CheckOutcome
from domain_kernel.shared.domain.enums.check_requirement import CheckRequirement
from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
from domain_kernel.shared.domain.enums.comparison_kind import ComparisonKind
from domain_kernel.shared.domain.enums.compatibility import Compatibility
from domain_kernel.shared.domain.enums.constraint_language import ConstraintLanguage
from domain_kernel.shared.domain.enums.constraint_target import ConstraintTarget
from domain_kernel.shared.domain.enums.data_type import DataType
from domain_kernel.shared.domain.enums.event_kind import EventKind
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.enums.flow_kind import FlowKind
from domain_kernel.shared.domain.enums.gateway_direction import GatewayDirection
from domain_kernel.shared.domain.enums.gateway_kind import GatewayKind
from domain_kernel.shared.domain.enums.hit_policy import HitPolicy
from domain_kernel.shared.domain.enums.label_role import LabelRole
from domain_kernel.shared.domain.enums.module_extraction_method import ModuleExtractionMethod
from domain_kernel.shared.domain.enums.module_guarantee import ModuleGuarantee
from domain_kernel.shared.domain.enums.nullability import Nullability
from domain_kernel.shared.domain.enums.ontology_entity_kind import OntologyEntityKind
from domain_kernel.shared.domain.enums.ontology_syntax import OntologySyntax
from domain_kernel.shared.domain.enums.reasoning_profile import ReasoningProfile
from domain_kernel.shared.domain.enums.reasoning_task import ReasoningTask
from domain_kernel.shared.domain.enums.semantic_graph_role import RdfGraphRole
from domain_kernel.shared.domain.enums.semantic_regime import SemanticRegime
from domain_kernel.shared.domain.enums.semantic_relation import SemanticRelation
from domain_kernel.shared.domain.enums.semantic_status import SemanticStatus
from domain_kernel.shared.domain.enums.source_disposition import SourceDisposition
from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
from domain_kernel.shared.domain.errors.attribute_already_exists_error import (
    AttributeAlreadyExistsError,
)
from domain_kernel.shared.domain.errors.attribute_not_found_error import AttributeNotFoundError
from domain_kernel.shared.domain.errors.definition_kind_mismatch_error import (
    DefinitionKindMismatchError,
)
from domain_kernel.shared.domain.errors.invalid_ontology_error import InvalidOntologyError
from domain_kernel.shared.domain.errors.key_already_exists_error import KeyAlreadyExistsError
from domain_kernel.shared.domain.errors.key_not_found_error import KeyNotFoundError
from domain_kernel.shared.domain.errors.process_part_already_exists_error import (
    ProcessPartAlreadyExistsError,
)
from domain_kernel.shared.domain.types.acceptance_predicate import AcceptancePredicate
from domain_kernel.shared.domain.types.attribute_type import AttributeType
from domain_kernel.shared.domain.types.company_definition_reference import (
    CompanyDefinitionReference,
)
from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
from domain_kernel.shared.domain.types.definition_body import DefinitionBody
from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
from domain_kernel.shared.domain.types.mapping_correction_action import MappingCorrectionAction
from domain_kernel.shared.domain.types.planned_operation import PlannedOperation
from domain_kernel.shared.domain.types.process_node_id import ProcessNodeId
from domain_kernel.shared.domain.types.scalar_data_type import ScalarDataType
from domain_kernel.shared.domain.types.snapshot_reference import SnapshotReference
from domain_kernel.shared.domain.value_objects.acceptance_check_definition import (
    AcceptanceCheckDefinition,
)
from domain_kernel.shared.domain.value_objects.acceptance_check_result import AcceptanceCheckResult
from domain_kernel.shared.domain.value_objects.attribute_equals import AttributeEquals
from domain_kernel.shared.domain.value_objects.attribution_selector import (
    AttributionPart,
    AttributionSelector,
)
from domain_kernel.shared.domain.value_objects.audit_resource import AuditResource
from domain_kernel.shared.domain.value_objects.authored_content import AuthoredContent
from domain_kernel.shared.domain.value_objects.blank_node import BlankNode
from domain_kernel.shared.domain.value_objects.business_code import BusinessCode
from domain_kernel.shared.domain.value_objects.business_decision_definition import (
    BusinessDecisionDefinition,
)
from domain_kernel.shared.domain.value_objects.candidate_pin import CandidatePin
from domain_kernel.shared.domain.value_objects.cardinality_bounds import CardinalityBounds
from domain_kernel.shared.domain.value_objects.cardinality_rule import CardinalityRule
from domain_kernel.shared.domain.value_objects.change_set import ChangeSet
from domain_kernel.shared.domain.value_objects.collection_semantics_obligation import (
    CollectionSemanticsObligation,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.concept_reference_type import ConceptReferenceType
from domain_kernel.shared.domain.value_objects.constraint_definition import ConstraintDefinition
from domain_kernel.shared.domain.value_objects.count import Count
from domain_kernel.shared.domain.value_objects.decimal_facets import DecimalFacets
from domain_kernel.shared.domain.value_objects.decimal_precision import DecimalPrecision
from domain_kernel.shared.domain.value_objects.decimal_scale import DecimalScale
from domain_kernel.shared.domain.value_objects.decision_input import DecisionInput
from domain_kernel.shared.domain.value_objects.decision_output import DecisionOutput
from domain_kernel.shared.domain.value_objects.decision_rule import DecisionRule
from domain_kernel.shared.domain.value_objects.decision_value import DecisionValue
from domain_kernel.shared.domain.value_objects.definition_change import DefinitionChange
from domain_kernel.shared.domain.value_objects.definition_support import (
    AttributionException,
    AuthoredOrigin,
    ConfirmedOrigin,
    DefinitionSupport,
    EvidenceWitness,
    ProposedSupport,
    Qualification,
    QualificationKind,
    SourcedOrigin,
    SupportDecision,
    WitnessGroup,
    WitnessRole,
)
from domain_kernel.shared.domain.value_objects.dependency_change_intent import (
    DependencyChangeIntent,
)
from domain_kernel.shared.domain.value_objects.dependency_remapping import DependencyRemapping
from domain_kernel.shared.domain.value_objects.distinct_definitions_check import (
    DistinctDefinitionsCheck,
)
from domain_kernel.shared.domain.value_objects.effective_interval_obligation import (
    EffectiveIntervalObligation,
)
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.key_enforcement_obligation import (
    KeyEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.label_text import LabelText
from domain_kernel.shared.domain.value_objects.language_tag import LanguageTag
from domain_kernel.shared.domain.value_objects.localized_description import LocalizedDescription
from domain_kernel.shared.domain.value_objects.localized_label import LocalizedLabel
from domain_kernel.shared.domain.value_objects.manual_criterion import ManualCriterion
from domain_kernel.shared.domain.value_objects.meaning_text import MeaningText
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.model_term_reference import ModelTermReference
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.domain.value_objects.module_extraction_support import (
    ModuleExtractionSupport,
)
from domain_kernel.shared.domain.value_objects.ontology_capabilities import OntologyCapabilities
from domain_kernel.shared.domain.value_objects.ontology_closure import OntologyClosure
from domain_kernel.shared.domain.value_objects.ontology_closure_pin import OntologyClosurePin
from domain_kernel.shared.domain.value_objects.ontology_context_binding import (
    OntologyContextBinding,
)
from domain_kernel.shared.domain.value_objects.ontology_document import OntologyDocument
from domain_kernel.shared.domain.value_objects.ontology_document_pin import OntologyDocumentPin
from domain_kernel.shared.domain.value_objects.ontology_import_binding import OntologyImportBinding
from domain_kernel.shared.domain.value_objects.ontology_limits import OntologyLimits
from domain_kernel.shared.domain.value_objects.ontology_module_definition import (
    OntologyModuleDefinition,
)
from domain_kernel.shared.domain.value_objects.ontology_statement import OntologyStatement
from domain_kernel.shared.domain.value_objects.ontology_term_reference import OntologyTermReference
from domain_kernel.shared.domain.value_objects.parsed_ontology import ParsedOntology
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.plans.correct_mapping import CorrectMapping
from domain_kernel.shared.domain.value_objects.plans.create_definition import CreateDefinition
from domain_kernel.shared.domain.value_objects.plans.include_case import IncludeCase
from domain_kernel.shared.domain.value_objects.plans.map_to_planned_definition import (
    MapToPlannedDefinition,
)
from domain_kernel.shared.domain.value_objects.plans.restore_definition import RestoreDefinition
from domain_kernel.shared.domain.value_objects.plans.retire_definition import RetireDefinition
from domain_kernel.shared.domain.value_objects.plans.revise_definition import ReviseDefinition
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.quantity_binding import QuantityBinding
from domain_kernel.shared.domain.value_objects.quantity_required_check import QuantityRequiredCheck
from domain_kernel.shared.domain.value_objects.rdf_literal import RdfLiteral
from domain_kernel.shared.domain.value_objects.reasoning_support import ReasoningSupport
from domain_kernel.shared.domain.value_objects.reference_target_obligation import (
    ReferenceTargetObligation,
)
from domain_kernel.shared.domain.value_objects.relation_type_ref import RelationTypeRef
from domain_kernel.shared.domain.value_objects.relationship_cardinality import (
    RelationshipCardinality,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.relationship_enforcement_obligation import (
    RelationshipEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.scalar_value_type import ScalarValueType
from domain_kernel.shared.domain.value_objects.schema_artifact_metadata import (
    SchemaArtifactMetadata,
)
from domain_kernel.shared.domain.value_objects.schema_origin import SchemaOrigin
from domain_kernel.shared.domain.value_objects.semantic_artifact_metadata import (
    SemanticArtifactMetadata,
)
from domain_kernel.shared.domain.value_objects.semantic_link_definition import (
    SemanticLinkDefinition,
)
from domain_kernel.shared.domain.value_objects.source_alignment import SourceAlignment
from domain_kernel.shared.domain.value_objects.source_alignment_change import SourceAlignmentChange
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.structured_value_type import StructuredValueType
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.domain.value_objects.value_set_member import ValueSetMember
from domain_kernel.shared.domain.value_objects.value_set_type import ValueSetType
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.source_read_error import SourceReadError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.errors.unsupported_capability_error import (
    UnsupportedCapabilityError,
)
from domain_kernel.shared.identifiers.audit_id import AuditId
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.sources.domain.coverage import CoverageStatus, CoverageUnit
from domain_kernel.sources.domain.document_formats import DocumentFormat
from domain_kernel.sources.domain.errors.evidence_unavailable_error import EvidenceUnavailableError
from domain_kernel.sources.domain.errors.source_already_exists_error import SourceAlreadyExistsError
from domain_kernel.sources.domain.errors.source_not_found_error import SourceNotFoundError
from domain_kernel.sources.domain.errors.source_revision_mismatch_error import (
    SourceRevisionMismatchError,
)
from domain_kernel.sources.domain.errors.source_unavailable_error import SourceUnavailableError
from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
from domain_kernel.sources.domain.identifiers.person_id import PersonId
from domain_kernel.sources.domain.identifiers.source_id import SourceId
from domain_kernel.sources.domain.identifiers.source_manifest_id import SourceManifestId
from domain_kernel.sources.domain.identifiers.source_revision_id import SourceRevisionId
from domain_kernel.sources.domain.models import (
    Evidence,
    EvidenceContent,
    FileOrigin,
    IngestedSource,
    Origin,
    OriginalCopy,
    ProcessingLimits,
    ProcessingRecord,
    Source,
    SourceProfile,
    SourceRevision,
)
from domain_kernel.sources.domain.parsed import (
    CellRange,
    CellValue,
    DocumentSpan,
    EvidenceLocator,
    ExternalLocation,
    ParsedGraph,
    ParsedPart,
    ParsedPayload,
    ParsedSourceOrigin,
    ParsedTable,
    ParsedText,
    StatementSpan,
)
from domain_kernel.sources.domain.statements import (
    Person,
    StatementForm,
    StatementIntent,
    StatementOrigin,
)
from domain_kernel.sources.domain.tables import ColumnProfile, InferredColumnType, TableProfile

if TYPE_CHECKING:
    from domain_kernel._composition import ClientIntegrations
    from domain_kernel.authority import PublicationAuthority
    from domain_kernel.client import Client
    from domain_kernel.configuration import AuthorizationPolicy, ClientConfiguration, SQLite
    from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
    from domain_kernel.discovery.infrastructure.langgraph.discovery_stage_route import (
        DiscoveryStageRoute,
    )
    from domain_kernel.discovery.infrastructure.langgraph_gateway import LangGraphDiscoveryGateway
    from domain_kernel.discovery.infrastructure.litellm_gateway import LiteLLMGateway
    from domain_kernel.discovery.infrastructure.local_replay_gateway import LocalReplayGateway
    from domain_kernel.discovery.infrastructure.named_entity_hints import NamedEntityHints
    from domain_kernel.modeling.infrastructure.shacl_validation import ShaclModelValidator
    from domain_kernel.notebook import (
        NotebookRenderer,
        NotebookValue,
        disable_notebook_display,
        enable_notebook_display,
        render_notebook,
    )
    from domain_kernel.project import Project
    from domain_kernel.reconciliation.infrastructure.similarity import RapidFuzzSimilarityScorer
    from domain_kernel.sources.application.contracts import (
        CSV,
        PDF,
        BatchIngestionResult,
        CopyTo,
        Document,
        Excel,
        FileDescriptor,
        FileInput,
        IngestionFailure,
        IngestionStage,
        IngestionSuccess,
        Ontology,
        ParsedSource,
        ReaderLocation,
        SourceDescriptor,
        SourceEntry,
        SourceEntryKind,
        SourceFolder,
        SourceInput,
        Statement,
        Word,
    )
    from domain_kernel.sources.application.ports import (
        AcquiredSource,
        FormatParser,
        OriginalStore,
        ParsedChunk,
        ParsedSourceProvider,
        ParsedSourceResolver,
        SourceReader,
    )
    from domain_kernel.sources.infrastructure.aws import (
        AwsCredentialProvider,
        AwsCredentialSnapshot,
    )
    from domain_kernel.sources.infrastructure.docling_documents import DoclingParser
    from domain_kernel.sources.infrastructure.entra import EntraClientCredentials
    from domain_kernel.sources.infrastructure.s3_reader import S3ReaderAdapter
    from domain_kernel.sources.infrastructure.s3_store import S3ArtifactStore, S3OriginalStore
    from domain_kernel.sources.infrastructure.sharepoint_reader import (
        EntraTokenProvider,
        SharePointReaderAdapter,
    )


_NOTEBOOK_EXPORTS = frozenset(
    {
        "NotebookRenderer",
        "NotebookValue",
        "disable_notebook_display",
        "enable_notebook_display",
        "render_notebook",
    }
)


_SOURCE_DESCRIPTORS = frozenset(
    {
        "CSV",
        "PDF",
        "BatchIngestionResult",
        "CopyTo",
        "Document",
        "Excel",
        "FileDescriptor",
        "FileInput",
        "IngestionFailure",
        "IngestionStage",
        "IngestionSuccess",
        "Ontology",
        "ParsedSource",
        "ReaderLocation",
        "SourceDescriptor",
        "SourceEntry",
        "SourceEntryKind",
        "SourceFolder",
        "SourceInput",
        "Statement",
        "Word",
    }
)
_SOURCE_PORTS = frozenset(
    {
        "AcquiredSource",
        "FormatParser",
        "OriginalStore",
        "ParsedChunk",
        "ParsedSourceProvider",
        "ParsedSourceResolver",
        "SourceReader",
    }
)


_SOURCE_ADAPTERS = {
    "EntraClientCredentials": "domain_kernel.sources.infrastructure.entra",
    "S3ArtifactStore": "domain_kernel.sources.infrastructure.s3_store",
    "S3OriginalStore": "domain_kernel.sources.infrastructure.s3_store",
    "AwsCredentialProvider": "domain_kernel.sources.infrastructure.aws",
    "AwsCredentialSnapshot": "domain_kernel.sources.infrastructure.aws",
    "EntraTokenProvider": "domain_kernel.sources.infrastructure.sharepoint_reader",
    "S3ReaderAdapter": "domain_kernel.sources.infrastructure.s3_reader",
    "SharePointReaderAdapter": "domain_kernel.sources.infrastructure.sharepoint_reader",
    "DoclingParser": "domain_kernel.sources.infrastructure.docling_documents",
    "DiscoveryStage": "domain_kernel.discovery.infrastructure.langgraph.discovery_stage",
    "DiscoveryStageRoute": "domain_kernel.discovery.infrastructure.langgraph.discovery_stage_route",
    "LangGraphDiscoveryGateway": "domain_kernel.discovery.infrastructure.langgraph_gateway",
    "NamedEntityHints": "domain_kernel.discovery.infrastructure.named_entity_hints",
    "LocalReplayGateway": "domain_kernel.discovery.infrastructure.local_replay_gateway",
    "LiteLLMGateway": "domain_kernel.discovery.infrastructure.litellm_gateway",
    "RapidFuzzSimilarityScorer": "domain_kernel.reconciliation.infrastructure.similarity",
}


_LAZY_ADAPTER_EXPORTS = {
    "AuthorizationPolicy": "domain_kernel.configuration",
    "PublicationAuthority": "domain_kernel.authority",
    "ShaclModelValidator": "domain_kernel.modeling.infrastructure.shacl_validation",
    **_SOURCE_ADAPTERS,
    **dict.fromkeys(_SOURCE_DESCRIPTORS, "domain_kernel.sources.application.contracts"),
    **dict.fromkeys(_SOURCE_PORTS, "domain_kernel.sources.application.ports"),
    **dict.fromkeys(_NOTEBOOK_EXPORTS, "domain_kernel.notebook"),
}


def __getattr__(name: str) -> object:
    """Load the configuration entry points when requested."""
    if name == "Client":
        from domain_kernel.client import Client  # noqa: PLC0415 - Preserve lightweight root imports.

        return Client
    if name == "ClientIntegrations":
        from domain_kernel._composition import ClientIntegrations  # noqa: PLC0415

        return ClientIntegrations
    if name == "ClientConfiguration":
        from domain_kernel.configuration import ClientConfiguration  # noqa: PLC0415

        return ClientConfiguration
    if name == "SQLite":
        from domain_kernel.configuration import SQLite  # noqa: PLC0415

        return SQLite
    if name == "Project":
        from domain_kernel.project import Project  # noqa: PLC0415

        return Project
    if name in _LAZY_ADAPTER_EXPORTS:
        module = import_module(name=_LAZY_ADAPTER_EXPORTS[name])
        capability: object = getattr(module, name, None)
        if capability is not None:
            return capability
    message = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(message)


__all__ = [
    "CSV",
    "PDF",
    "UNSET",
    "AcceptChanges",
    "AcceptanceCheckDefinition",
    "AcceptanceCheckResult",
    "AcceptancePredicate",
    "AcquiredSource",
    "Activity",
    "ActivityId",
    "Alignment",
    "AlignmentId",
    "AlignmentLayer",
    "AlignmentStatus",
    "AlignmentSuggestion",
    "AlignmentSuggestionId",
    "AnswerQuestion",
    "AnswerStatus",
    "Approval",
    "ApprovalId",
    "ApproveLocalExtension",
    "Artifact",
    "ArtifactConflictError",
    "ArtifactStore",
    "ArtifactWriteRequest",
    "AttributeAlreadyExistsError",
    "AttributeDefinition",
    "AttributeEquals",
    "AttributeId",
    "AttributeNotFoundError",
    "AttributeType",
    "AttributionException",
    "AttributionPart",
    "AttributionSelector",
    "AuditAction",
    "AuditId",
    "AuditOutcome",
    "AuditRecord",
    "AuditResource",
    "AuthoredContent",
    "AuthoredOrigin",
    "AuthorizationError",
    "AuthorizationPolicy",
    "AwsCredentialProvider",
    "AwsCredentialSnapshot",
    "BatchIngestionResult",
    "BindingWitness",
    "BlankNode",
    "BundleId",
    "BundleValidation",
    "BusinessCode",
    "BusinessDecisionDefinition",
    "Candidate",
    "CandidateId",
    "CandidatePin",
    "CardinalityBounds",
    "CardinalityRule",
    "CaseDecision",
    "CaseKind",
    "CaseStatus",
    "CellClaim",
    "CellRange",
    "CellValue",
    "ChangePlanId",
    "ChangeSet",
    "CheckOutcome",
    "CheckRequirement",
    "Client",
    "ClientConfiguration",
    "ClientIntegrations",
    "CollectionKind",
    "CollectionSemanticsObligation",
    "ColumnProfile",
    "CompanyDefinitionReference",
    "ComparisonKind",
    "Compatibility",
    "CompetencyQuestion",
    "Concept",
    "ConceptDefinition",
    "ConceptReferenceType",
    "Condition",
    "ConditionId",
    "ConfigurationError",
    "ConfigurationReport",
    "ConfigurationSetting",
    "ConfigurationSource",
    "ConfirmStatement",
    "Confirmation",
    "ConfirmationMethod",
    "ConfirmedOrigin",
    "ConstraintDefinition",
    "ConstraintLanguage",
    "ConstraintTarget",
    "ConsumerObligation",
    "ContentHash",
    "ContextDefinition",
    "CopyTo",
    "CorrectMapping",
    "Count",
    "CoverageStatus",
    "CoverageUnit",
    "CreateDefinition",
    "DataType",
    "DatabaseCompatibilityError",
    "DatabaseInitialization",
    "DatabaseInspection",
    "DecimalFacets",
    "DecimalPrecision",
    "DecimalScale",
    "DecisionId",
    "DecisionInput",
    "DecisionOutput",
    "DecisionRecord",
    "DecisionRule",
    "DecisionValue",
    "Defer",
    "Definition",
    "DefinitionAlreadyExistsError",
    "DefinitionBinding",
    "DefinitionBody",
    "DefinitionChange",
    "DefinitionChangeKind",
    "DefinitionId",
    "DefinitionKind",
    "DefinitionKindMismatchError",
    "DefinitionNotFoundError",
    "DefinitionOrigin",
    "DefinitionProposal",
    "DefinitionReference",
    "DefinitionStatus",
    "DefinitionSupport",
    "DependencyChange",
    "DependencyChangeIntent",
    "DependencyRemapping",
    "DiscoveryAnswer",
    "DiscoveryContext",
    "DiscoveryCoverage",
    "DiscoveryDraft",
    "DiscoveryDraftId",
    "DiscoveryFailure",
    "DiscoveryGap",
    "DiscoveryInput",
    "DiscoveryOutcome",
    "DiscoveryPipeline",
    "DiscoveryProgress",
    "DiscoveryPrompt",
    "DiscoveryResult",
    "DiscoveryRunId",
    "DiscoveryScope",
    "DiscoverySourceContext",
    "DiscoveryStage",
    "DiscoveryStageRoute",
    "DiscoveryWindow",
    "DistinctDefinitionsCheck",
    "DoclingParser",
    "Document",
    "DocumentFormat",
    "DocumentSpan",
    "DomainKernelError",
    "DomainModelBuilder",
    "DomainModelBundle",
    "EditDefinition",
    "EffectiveIntervalObligation",
    "EndpointBinding",
    "EntraClientCredentials",
    "EntraTokenProvider",
    "Event",
    "EventId",
    "EventKind",
    "Evidence",
    "EvidenceBasis",
    "EvidenceCapture",
    "EvidenceCaptureId",
    "EvidenceContent",
    "EvidenceCursor",
    "EvidenceEntry",
    "EvidenceId",
    "EvidenceLocator",
    "EvidenceManifest",
    "EvidencePage",
    "EvidencePageStatus",
    "EvidenceReadError",
    "EvidenceReadLimits",
    "EvidenceReadReason",
    "EvidenceReader",
    "EvidenceUnavailableError",
    "EvidenceWitness",
    "Excel",
    "Exclude",
    "ExportPayload",
    "ExternalLocation",
    "ExtractionProvenance",
    "FileDescriptor",
    "FileInput",
    "FileOrigin",
    "Flow",
    "FlowId",
    "FlowKind",
    "FormatParser",
    "Gateway",
    "GatewayDirection",
    "GatewayId",
    "GatewayKind",
    "HeldRelationship",
    "HitPolicy",
    "IdempotencyConflictError",
    "IdentityBinding",
    "ImpactAssessment",
    "IncludeCase",
    "InferenceError",
    "InferenceInput",
    "InferredColumnType",
    "IngestedSource",
    "IngestionFailure",
    "IngestionStage",
    "IngestionSuccess",
    "InterpretationContext",
    "InvalidBundleError",
    "InvalidDecisionError",
    "InvalidOntologyError",
    "InvalidReferencePackError",
    "InvalidSchemaError",
    "Iri",
    "Issue",
    "IssueSeverity",
    "IssuedWitnessId",
    "JsonSchemaDocument",
    "JsonSchemaMapping",
    "JsonSchemaProjection",
    "JsonSchemaProjectionFormat",
    "KeepNonblockingQuestion",
    "KeyAlreadyExistsError",
    "KeyDefinition",
    "KeyEnforcementObligation",
    "KeyId",
    "KeyNotFoundError",
    "LabelRole",
    "LabelText",
    "LangGraphDiscoveryGateway",
    "LanguageTag",
    "LinkmlMapping",
    "LinkmlProjection",
    "LinkmlProjectionFormat",
    "LinkmlSyntax",
    "LiteLLMGateway",
    "LocalReplayGateway",
    "LocalizedDescription",
    "LocalizedLabel",
    "ManualCriterion",
    "MapToDefinition",
    "MapToPlannedDefinition",
    "MapToReference",
    "MappingCorrectionAction",
    "MappingDescriptor",
    "MappingId",
    "MappingRelation",
    "MeaningText",
    "MissingCapabilityError",
    "MissingDependencyError",
    "Model",
    "ModelAlreadyExistsError",
    "ModelChangePlan",
    "ModelComposition",
    "ModelContent",
    "ModelDraft",
    "ModelGateway",
    "ModelId",
    "ModelInfo",
    "ModelKind",
    "ModelNotFoundError",
    "ModelRequest",
    "ModelResponse",
    "ModelScope",
    "ModelSlice",
    "ModelTermReference",
    "ModelVersion",
    "ModuleExtractionMethod",
    "ModuleExtractionSupport",
    "ModuleGuarantee",
    "NamedEntityHints",
    "NotebookRenderer",
    "NotebookValue",
    "Nullability",
    "ObligationId",
    "ObligationKind",
    "Ontology",
    "OntologyAdapter",
    "OntologyCapabilities",
    "OntologyClosure",
    "OntologyClosurePin",
    "OntologyContextBinding",
    "OntologyDocument",
    "OntologyDocumentPin",
    "OntologyEntityKind",
    "OntologyImportBinding",
    "OntologyLimits",
    "OntologyModuleDefinition",
    "OntologyModuleExtractor",
    "OntologyModuleResult",
    "OntologyReasoner",
    "OntologyStatement",
    "OntologySyntax",
    "OntologyTermReference",
    "OpenValueSetAnnotation",
    "OperationInProgressError",
    "Origin",
    "OriginalCopy",
    "OriginalStore",
    "PackMaturity",
    "Page",
    "PageCursor",
    "ParsedChunk",
    "ParsedGraph",
    "ParsedOntology",
    "ParsedPart",
    "ParsedPayload",
    "ParsedSource",
    "ParsedSourceOrigin",
    "ParsedSourceProvider",
    "ParsedSourceResolver",
    "ParsedTable",
    "ParsedText",
    "Pattern",
    "PatternAdoption",
    "PatternId",
    "PatternNotFoundError",
    "Person",
    "PersonId",
    "PinnedDefinitionReference",
    "PipelineDescriptor",
    "PlannedOperation",
    "PreparedPublication",
    "Process",
    "ProcessDefinition",
    "ProcessNodeId",
    "ProcessPartAlreadyExistsError",
    "ProcessPartNotFoundError",
    "ProcessingLimits",
    "ProcessingRecord",
    "Project",
    "ProjectAlreadyExistsError",
    "ProjectId",
    "ProjectInfo",
    "ProjectNotFoundError",
    "Projection",
    "ProjectionAssessment",
    "ProjectionAuthority",
    "ProjectionAvailability",
    "ProjectionBlockedError",
    "ProjectionDisclosure",
    "ProjectionFeature",
    "ProjectionFinding",
    "ProjectionFormat",
    "ProjectionLocation",
    "ProjectionRemedy",
    "Proposal",
    "ProposalAssertion",
    "ProposalBatch",
    "ProposalCitation",
    "ProposalGroup",
    "ProposalId",
    "ProposalLimits",
    "ProposalMember",
    "ProposalOutcome",
    "ProposalValidationError",
    "ProposalValidator",
    "ProposedSupport",
    "PublicationAuthority",
    "PublicationAuthorization",
    "PublicationBlockedError",
    "PublicationId",
    "PublicationNotFoundError",
    "PublicationRules",
    "Qualification",
    "QualificationKind",
    "QuantityBinding",
    "QuantityRequiredCheck",
    "Question",
    "QuestionDisposition",
    "QuestionId",
    "RapidFuzzSimilarityScorer",
    "RdfDocument",
    "RdfGraphRole",
    "RdfLiteral",
    "RdfMapping",
    "RdfProjection",
    "RdfProjectionFormat",
    "RdfSyntax",
    "ReaderLocation",
    "Readiness",
    "ReadinessCheck",
    "ReasoningModelValidator",
    "ReasoningProfile",
    "ReasoningRequest",
    "ReasoningResult",
    "ReasoningSupport",
    "ReasoningTask",
    "RecordClaim",
    "ReferenceAlignment",
    "ReferenceAssetKind",
    "ReferenceDefinition",
    "ReferenceDefinitionId",
    "ReferenceOrigin",
    "ReferencePack",
    "ReferencePackBuild",
    "ReferencePackChange",
    "ReferencePackComposition",
    "ReferencePackDependency",
    "ReferencePackImport",
    "ReferencePackImportManifest",
    "ReferencePackNotFoundError",
    "ReferencePackObligation",
    "ReferencePackPin",
    "ReferencePackSpec",
    "ReferencePackValidation",
    "ReferenceTargetObligation",
    "ReinvocationSafety",
    "RejectChanges",
    "RelationTypeRef",
    "RelationshipBinding",
    "RelationshipCardinality",
    "RelationshipDefinition",
    "RelationshipEnforcementObligation",
    "ReportedUsage",
    "RepresentationSupport",
    "RequirementKind",
    "ResourceLimitError",
    "RestoreDefinition",
    "RetireDefinition",
    "ReviewAction",
    "ReviewActionKind",
    "ReviewCase",
    "ReviewCaseId",
    "ReviewClosure",
    "ReviewGap",
    "ReviewImpact",
    "ReviewReceipt",
    "ReviewRequirement",
    "ReviewSnapshot",
    "ReviseDefinition",
    "Role",
    "RoleId",
    "RuleDefinition",
    "RunStatus",
    "S3ArtifactStore",
    "S3OriginalStore",
    "S3ReaderAdapter",
    "SQLite",
    "ScalarDataType",
    "ScalarValueType",
    "SchemaArtifactMetadata",
    "SchemaDiscoveryOptions",
    "SchemaDocument",
    "SchemaImportResult",
    "SchemaOrigin",
    "ScopeDisposition",
    "ScopeMismatchError",
    "ScopedReview",
    "SemanticArtifactMetadata",
    "SemanticLinkDefinition",
    "SemanticOntologyDependency",
    "SemanticRegime",
    "SemanticRelation",
    "SemanticStatus",
    "SemanticValidator",
    "ShaclModelValidator",
    "SharePointReaderAdapter",
    "SliceDefinition",
    "SnapshotReference",
    "Source",
    "SourceAlignment",
    "SourceAlignmentChange",
    "SourceAlreadyExistsError",
    "SourceDescriptor",
    "SourceDisposition",
    "SourceEntry",
    "SourceEntryKind",
    "SourceFolder",
    "SourceId",
    "SourceInput",
    "SourceManifestId",
    "SourceNotFoundError",
    "SourceProfile",
    "SourceReadError",
    "SourceReader",
    "SourceRevision",
    "SourceRevisionId",
    "SourceRevisionMismatchError",
    "SourceRole",
    "SourceUnavailableError",
    "SourcedOrigin",
    "StaleStateError",
    "Statement",
    "StatementForm",
    "StatementIntent",
    "StatementOrigin",
    "StatementSpan",
    "StrategyInvocationId",
    "StructuredValueDefinition",
    "StructuredValueType",
    "SupportDecision",
    "TableProfile",
    "Terminology",
    "TextClaim",
    "TraversalDirection",
    "UnitAnnotation",
    "UnitBindingAnnotation",
    "UnitDefinition",
    "Unset",
    "UnsupportedBundleVersionError",
    "UnsupportedCapabilityError",
    "UnsupportedReferencePackVersionError",
    "ValidatedBatch",
    "ValidationGraphs",
    "ValidationReport",
    "ValidationReportId",
    "ValidationResponsibility",
    "ValueSetDefinition",
    "ValueSetMember",
    "ValueSetMembership",
    "ValueSetType",
    "VersionExistsError",
    "VisibleQuestion",
    "WitnessGroup",
    "WitnessRole",
    "Word",
    "compose_models",
    "disable_notebook_display",
    "enable_notebook_display",
    "extract_ontology_module",
    "load_linkml",
    "load_ontology",
    "project_linkml",
    "project_semantics",
    "reason_ontology",
    "render_notebook",
    "serialize_ontology",
    "slice_model",
    "transcode_ontology",
    "validate_bundle",
]
