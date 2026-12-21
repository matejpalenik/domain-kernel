"""Typed projection requests, diagnostics and exact generated graph identities."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum, unique
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable
from urllib.parse import urlsplit

from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.identifiers.key_id import KeyId
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.diagnostics.issue_severity import IssueSeverity
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.enums.semantic_graph_role import RdfGraphRole
from domain_kernel.shared.domain.policies.lookup_naming_policy import LookupNamingPolicy
from domain_kernel.shared.domain.value_objects.business_code import BusinessCode
from domain_kernel.shared.domain.value_objects.candidate_pin import CandidatePin
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.meaning_text import MeaningText
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.domain.value_objects.ontology_closure import OntologyClosure
from domain_kernel.shared.domain.value_objects.ontology_closure_pin import OntologyClosurePin
from domain_kernel.shared.domain.value_objects.ontology_statement import OntologyStatement
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.projection_metadata import ProjectionMetadata
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.shared.domain.types.company_definition_reference import (
        CompanyDefinitionReference,
    )
    from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
    from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
    from domain_kernel.shared.domain.value_objects.structured_value_definition import (
        StructuredValueDefinition,
    )

_ADAPTER_VERSION_ARITY = 2


@unique
class RdfMapping(StrEnum):
    """Select a versioned graph mapping independently of reconciliation."""

    DK_RDF_V1 = "dk-rdf/1.0"


@unique
class JsonSchemaMapping(StrEnum):
    """Select a bounded JSON Schema profile."""

    DK_JSON_SCHEMA_V1 = "dk-json-schema/1.0"


@unique
class LinkmlMapping(StrEnum):
    """Select a pinned LinkML exchange profile."""

    DK_LINKML_V1 = "dk-linkml/1.0"


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectionDisclosure:
    """Request release attribution fields subject to independent host permission."""

    publisher: bool = False
    approval_reason: bool = False

    def __post_init__(self) -> None:
        """Reject truthy substitutes at the disclosure boundary."""
        if type(self.publisher) is not bool or type(self.approval_reason) is not bool:
            raise TypeError("Select disclosure fields with booleans")


RDF_MAPPING = RdfMapping.DK_RDF_V1
RDF_VOCABULARY = Iri(value="https://domain-kernel.invalid/vocabulary/dk-rdf/1.0#")
JSON_SCHEMA_MAPPING = JsonSchemaMapping.DK_JSON_SCHEMA_V1
LINKML_MAPPING = LinkmlMapping.DK_LINKML_V1


@unique
class RdfSyntax(StrEnum):
    """Portable graph document representations."""

    TURTLE = "turtle"
    JSONLD = "jsonld"


@unique
class LinkmlSyntax(StrEnum):
    """Portable LinkML schema document representations."""

    YAML = "yaml"
    JSON = "json"


def require_projection_base(*, value: Iri) -> None:
    """Require a slash-terminated host-supplied HTTP(S) identity namespace."""
    RuntimeTypeValidation.require_exact(value=value, expected=Iri, field="Projection base IRI")
    parsed = urlsplit(value.value)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or not value.value.endswith("/")
    ):
        raise ValueError("Use an absolute HTTP(S) base IRI ending in a slash")


@dataclass(frozen=True, kw_only=True)
class RdfProjectionFormat:
    """Select all semantic roles and the full exact published dependency closure."""

    base_iri: Iri
    syntax: RdfSyntax = RdfSyntax.TURTLE
    mapping: RdfMapping = RDF_MAPPING
    disclosure: ProjectionDisclosure = ProjectionDisclosure()
    kind: Literal["rdf_projection"] = field(default="rdf_projection", init=False)

    def __post_init__(self) -> None:
        """Preserve nominal mapping, syntax and base identity."""
        require_projection_base(value=self.base_iri)
        RuntimeTypeValidation.require_exact(
            value=self.disclosure, expected=ProjectionDisclosure, field="Disclosure"
        )
        RuntimeTypeValidation.require_exact(
            value=self.syntax, expected=RdfSyntax, field="RDF syntax"
        )
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=RdfMapping, field="RDF mapping"
        )
        RuntimeTypeValidation.require_exact(
            value=self.kind, expected=str, field="Projection request kind"
        )
        if self.kind != "rdf_projection":
            raise ValueError("Select the RDF projection request kind")


@dataclass(frozen=True, kw_only=True)
class JsonSchemaProjectionFormat:
    """Select a concept or structured value in one exact published closure."""

    root: (
        Definition[ConceptDefinition]
        | Definition[StructuredValueDefinition]
        | CompanyDefinitionReference
    )
    base_iri: Iri
    mapping: JsonSchemaMapping = JSON_SCHEMA_MAPPING
    disclosure: ProjectionDisclosure = ProjectionDisclosure()
    kind: Literal["json_schema_projection"] = field(default="json_schema_projection", init=False)

    def __post_init__(self) -> None:
        """Check the base, root selector and closed discriminator."""
        require_projection_base(value=self.base_iri)
        RuntimeTypeValidation.require_exact(
            value=self.disclosure, expected=ProjectionDisclosure, field="Disclosure"
        )
        _require_schema_root(root=self.root)
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=JsonSchemaMapping, field="JSON Schema mapping"
        )
        RuntimeTypeValidation.require_exact(
            value=self.kind, expected=str, field="Projection request kind"
        )
        if self.kind != "json_schema_projection":
            raise ValueError("Select the JSON Schema projection request kind")


def _require_published_definition(*, definition: object) -> None:
    if not isinstance(definition, Definition):
        raise TypeError("Inspect a published definition")


def _require_schema_root(*, root: object) -> None:
    if not isinstance(root, (Definition, DefinitionId, PinnedDefinitionReference)):
        raise TypeError("Select an inspected definition, local ID or exact pinned root")


@dataclass(frozen=True, kw_only=True)
class LinkmlProjectionFormat:
    """Select a published definition closure for LinkML interchange."""

    base_iri: Iri
    definition_ids: Sequence[DefinitionId] | None = None
    syntax: LinkmlSyntax = LinkmlSyntax.YAML
    mapping: LinkmlMapping = LINKML_MAPPING
    disclosure: ProjectionDisclosure = ProjectionDisclosure()
    kind: Literal["linkml_projection"] = field(default="linkml_projection", init=False)

    def __post_init__(self) -> None:
        """Capture the caller's exact selection and requested mapping."""
        require_projection_base(value=self.base_iri)
        RuntimeTypeValidation.require_exact(
            value=self.disclosure, expected=ProjectionDisclosure, field="Disclosure"
        )
        RuntimeTypeValidation.require_exact(
            value=self.syntax, expected=LinkmlSyntax, field="LinkML syntax"
        )
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=LinkmlMapping, field="LinkML mapping"
        )
        RuntimeTypeValidation.require_exact(
            value=self.kind, expected=str, field="Projection request kind"
        )
        if self.kind != "linkml_projection":
            raise ValueError("Select the LinkML projection request kind")
        if self.definition_ids is not None:
            selection = SequenceValidation.snapshot_sequence(
                items=self.definition_ids, item_type=DefinitionId, field="LinkML selection"
            )
            if not selection or len(set(selection)) != len(selection):
                raise ValueError("Select one or more distinct definitions")
            object.__setattr__(self, "definition_ids", selection)


type ProjectionFormat = JsonSchemaProjectionFormat | RdfProjectionFormat | LinkmlProjectionFormat


@runtime_checkable
class ProjectionAuthority(Protocol):
    """Trusted host policy. The format is the exact request, including requested fields."""

    def permits(self, *, model: ModelVersion, format: ProjectionFormat) -> bool:  # noqa: A002 - Public format selector.
        """Authorize only the requested fields of this exact release and selection."""
        ...


def require_projection_request(*, request: object) -> None:
    """Reject requests without a registered exact projection type."""
    if type(request) not in (
        JsonSchemaProjectionFormat,
        LinkmlProjectionFormat,
        RdfProjectionFormat,
    ):
        raise TypeError("Select a registered projection request")


@unique
class ProjectionAvailability(StrEnum):
    """Whether a complete analysis is available for this request."""

    AVAILABLE = "available"
    MISSING_DEPENDENCY = "missing_dependency"
    UNSUPPORTED_MAPPING = "unsupported_mapping"
    FAILED = "failed"


@unique
class ProjectionFeature(StrEnum):
    """Semantic parts of a projected definition that need explicit assessment."""

    DEFINITION = "definition"
    CONSTRAINT = "constraint"
    VALUE_TYPE = "value_type"
    KNOWN_CODES = "known_codes"
    FIELD_PRESENCE = "field_presence"
    COLLECTION_KIND = "collection_kind"
    ITEM_BOUNDS = "item_bounds"
    VALUE_EQUALITY = "value_equality"
    NULLABILITY = "nullability"
    KEY = "key"
    RELATIONSHIP = "relationship"
    REFERENCE_TARGET = "reference_target"
    TERMINOLOGY = "terminology"
    QUANTITY_BINDING = "quantity_binding"
    UNIT_DEFINITION = "unit_definition"
    UNIT_REFERENCE = "unit_reference"
    DECIMAL_FACETS = "decimal_facets"
    FORMAL_SEMANTICS = "formal_semantics"
    MODEL_CHECK = "model_check"
    REVIEW_SCOPE = "review_scope"


@unique
class RepresentationSupport(StrEnum):
    """How the chosen target carries one feature."""

    NATIVE = "native"
    ANNOTATED = "annotated"
    UNSUPPORTED = "unsupported"


@unique
class ValidationResponsibility(StrEnum):
    """Which participant can enforce a represented feature."""

    TARGET = "target"
    HOST = "host"
    NOT_APPLICABLE = "not_applicable"
    UNSUPPORTED = "unsupported"


@unique
class ProjectionRemedy(StrEnum):
    """Supported next steps for a projection diagnostic."""

    ENFORCE_IN_HOST = "enforce_in_host"
    USE_COMPLETE_BUNDLE = "use_complete_bundle"
    SELECT_SUPPORTED_TARGET = "select_supported_target"
    AUTHOR_REVIEWED_DERIVATION = "author_reviewed_derivation"
    INSTALL_OPTIONAL_DEPENDENCY = "install_optional_dependency"
    SELECT_SUPPORTED_MAPPING = "select_supported_mapping"
    INSPECT_DIAGNOSTICS = "inspect_diagnostics"


@dataclass(frozen=True, kw_only=True)
class ProjectionLocation:
    """Exact release definition and optional nominal local member."""

    definition: PinnedDefinitionReference
    member: AttributeId | KeyId | BusinessCode | None = None

    def __post_init__(self) -> None:
        """Check the declared location kinds."""
        RuntimeTypeValidation.require_exact(
            value=self.definition, expected=PinnedDefinitionReference, field="Owner"
        )
        if self.member is not None and type(self.member) not in (AttributeId, KeyId, BusinessCode):
            raise TypeError("Choose an exact attribute, key or value-set code")


@dataclass(frozen=True, kw_only=True)
class MappingDescriptor:
    """A versioned mapping vocabulary and the exact selected adapter versions."""

    id: RdfMapping | JsonSchemaMapping | LinkmlMapping
    vocabulary_iri: Iri
    supported_capabilities: Sequence[str]
    adapter_versions: Sequence[tuple[str, str]]

    def __post_init__(self) -> None:
        """Detach and verify every fingerprint."""
        if type(self.id) not in (RdfMapping, JsonSchemaMapping, LinkmlMapping):
            raise TypeError("Choose a versioned projection mapping")
        RuntimeTypeValidation.require_exact(
            value=self.vocabulary_iri, expected=Iri, field="Vocabulary IRI"
        )
        capabilities = SequenceValidation.snapshot_sequence(
            items=self.supported_capabilities,
            item_type=str,
            field="Mapping capabilities",
        )
        if not SequenceValidation.is_non_string_sequence(value=self.adapter_versions):
            raise TypeError("Supply a sequence of adapter versions")
        versions = tuple(self.adapter_versions)
        for pair in versions:
            if type(pair) is not tuple or len(pair) != _ADAPTER_VERSION_ARITY:
                raise TypeError("Supply an exact adapter name/version pair")
            for value in pair:
                TextValidation.require_text(value=value, field="Adapter name/version")
        if len({pair[0] for pair in versions}) != len(versions):
            raise ValueError("Choose one reported version per adapter")
        object.__setattr__(self, "supported_capabilities", capabilities)
        object.__setattr__(self, "adapter_versions", tuple(sorted(versions)))


@dataclass(frozen=True, kw_only=True)
class ProjectionFinding:
    """One explained representation and its exact consumer responsibilities."""

    location: ProjectionLocation
    feature: ProjectionFeature
    representation: RepresentationSupport
    validation: ValidationResponsibility
    explanation: MeaningText
    obligations: Sequence[ConsumerObligation] = ()
    next_steps: Sequence[ProjectionRemedy] = ()

    def __post_init__(self) -> None:
        """Bind host validation findings to explicit typed duties."""
        for value, kind, label in (
            (self.location, ProjectionLocation, "Finding location"),
            (self.feature, ProjectionFeature, "Finding feature"),
            (self.representation, RepresentationSupport, "Representation support"),
            (self.validation, ValidationResponsibility, "Validation responsibility"),
            (self.explanation, MeaningText, "Finding explanation"),
        ):
            RuntimeTypeValidation.require_exact(value=value, expected=kind, field=label)
        obligations = ProjectionMetadata(consumer_obligations=self.obligations).consumer_obligations
        if (self.validation is ValidationResponsibility.HOST) != bool(obligations):
            raise ValueError("Select typed obligations exactly when validation requires the host")
        object.__setattr__(self, "obligations", obligations)
        object.__setattr__(
            self,
            "next_steps",
            SequenceValidation.snapshot_sequence(
                items=self.next_steps,
                item_type=ProjectionRemedy,
                field="Projection remedies",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ProjectionAssessment:
    """A reproducible read-only explanation of a projection against an exact release."""

    model: ModelVersion
    request: ProjectionFormat
    availability: ProjectionAvailability
    mapping: MappingDescriptor | None
    findings: Sequence[ProjectionFinding]
    consumer_obligations: Sequence[ConsumerObligation]
    issues: Sequence[Issue]
    next_steps: Sequence[ProjectionRemedy]
    content_hash: ContentHash
    selected: tuple[PinnedDefinitionReference, ...] = ()
    omissions: tuple[str, ...] = ()
    metadata: bytes = field(default=b"{}", repr=False)

    def __post_init__(self) -> None:
        """Freeze evidence and enforce complete analysis state."""
        RuntimeTypeValidation.require_exact(
            value=self.model, expected=ModelVersion, field="Assessment model"
        )
        require_projection_request(request=self.request)
        RuntimeTypeValidation.require_exact(
            value=self.metadata, expected=bytes, field="Assessment metadata"
        )
        if isinstance(self.request, JsonSchemaProjectionFormat) and not isinstance(
            self.request.root, PinnedDefinitionReference
        ):
            raise TypeError("Use the verified pinned root in the assessment")
        RuntimeTypeValidation.require_exact(
            value=self.availability, expected=ProjectionAvailability, field="Availability"
        )
        RuntimeTypeValidation.require_exact(
            value=self.content_hash, expected=ContentHash, field="Assessment hash"
        )
        for name, items, expected in (
            ("selected", self.selected, PinnedDefinitionReference),
            ("omissions", self.omissions, str),
            ("findings", self.findings, ProjectionFinding),
            ("issues", self.issues, Issue),
            ("next_steps", self.next_steps, ProjectionRemedy),
        ):
            object.__setattr__(
                self,
                name,
                SequenceValidation.snapshot_sequence(items=items, item_type=expected, field=name),
            )
        duties = ProjectionMetadata(
            consumer_obligations=self.consumer_obligations
        ).consumer_obligations
        if duties != tuple(
            dict.fromkeys(item for row in self.findings for item in row.obligations)
        ):
            raise ValueError("Report the exact ordered union of finding obligations")
        object.__setattr__(self, "consumer_obligations", duties)
        if self.availability is ProjectionAvailability.AVAILABLE:
            RuntimeTypeValidation.require_exact(
                value=self.mapping, expected=MappingDescriptor, field="Mapping descriptor"
            )
        elif self.findings or self.consumer_obligations:
            raise ValueError("Report capability failures without a partial semantic analysis")

    @property
    def exportable(self) -> bool:
        """Return whether every selected required feature can be represented."""
        return (
            self.availability is ProjectionAvailability.AVAILABLE
            and all(
                finding.representation is not RepresentationSupport.UNSUPPORTED
                and finding.validation is not ValidationResponsibility.UNSUPPORTED
                for finding in self.findings
            )
            and all(issue.severity is not IssueSeverity.ERROR for issue in self.issues)
        )


@dataclass(frozen=True, kw_only=True)
class UnitAnnotation:
    """Preserve a scoped reusable unit in a schema manifest."""

    source: PinnedDefinitionReference
    name: str
    display_name: str
    meaning: str
    body: UnitDefinition
    aliases: Sequence[str] = ()
    terminology: Terminology = field(default_factory=Terminology)
    version: Literal["1"] = field(default="1", init=False)

    def __post_init__(self) -> None:
        """Validate exact unit metadata and its version."""
        RuntimeTypeValidation.require_exact(
            value=self.source, expected=PinnedDefinitionReference, field="Unit source"
        )
        RuntimeTypeValidation.require_exact(
            value=self.body, expected=UnitDefinition, field="Unit body"
        )
        RuntimeTypeValidation.require_exact(
            value=self.terminology, expected=Terminology, field="Unit terminology"
        )
        LookupNamingPolicy.require_lookup_name(name=self.name)
        TextValidation.require_text(value=self.display_name, field="Unit display name")
        TextValidation.require_text(value=self.meaning, field="Unit meaning")
        RuntimeTypeValidation.require_exact(
            value=self.version, expected=str, field="Unit annotation version"
        )
        if self.version != "1":
            raise ValueError("Select a supported unit annotation version")
        object.__setattr__(
            self,
            "aliases",
            SequenceValidation.snapshot_sequence(
                items=self.aliases, item_type=str, field="Unit aliases"
            ),
        )


@dataclass(frozen=True, kw_only=True)
class UnitBindingAnnotation:
    """Preserve the exact edge from a value-set member to a reusable unit."""

    source: PinnedDefinitionReference
    code: BusinessCode
    unit: PinnedDefinitionReference
    version: Literal["1"] = field(default="1", init=False)

    def __post_init__(self) -> None:
        """Require the exact member and both declared pins."""
        RuntimeTypeValidation.require_exact(
            value=self.source, expected=PinnedDefinitionReference, field="Value set"
        )
        RuntimeTypeValidation.require_exact(
            value=self.code, expected=BusinessCode, field="Unit code"
        )
        RuntimeTypeValidation.require_exact(
            value=self.unit, expected=PinnedDefinitionReference, field="Bound unit"
        )
        RuntimeTypeValidation.require_exact(
            value=self.version, expected=str, field="Unit binding version"
        )
        if self.version != "1":
            raise ValueError("Select a supported unit binding version")


@dataclass(frozen=True, kw_only=True)
class IdentityBinding:
    """A stable scoped IRI for a released definition or its typed local path."""

    definition: PinnedDefinitionReference
    term_iri: Iri
    local_path: Sequence[str] = ()

    def __post_init__(self) -> None:
        """Capture the exact owning identity and local child path."""
        RuntimeTypeValidation.require_exact(
            value=self.definition, expected=PinnedDefinitionReference, field="Identity owner"
        )
        RuntimeTypeValidation.require_exact(value=self.term_iri, expected=Iri, field="Term IRI")
        object.__setattr__(
            self,
            "local_path",
            SequenceValidation.snapshot_sequence(
                items=self.local_path,
                item_type=str,
                field="Local term path",
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonSchemaDocument:
    """An independently consumable draft 2020-12 document."""

    document_iri: Iri
    payload: bytes = field(repr=False)
    media_type: Literal["application/schema+json"] = field(
        default="application/schema+json", init=False
    )

    def __post_init__(self) -> None:
        """Require a detached immutable document."""
        RuntimeTypeValidation.require_exact(
            value=self.payload, expected=bytes, field="Schema bytes"
        )
        RuntimeTypeValidation.require_exact(
            value=self.document_iri, expected=Iri, field="Schema IRI"
        )

    @property
    def content_hash(self) -> ContentHash:
        """Identify these exact UTF-8 bytes."""
        return Hashing.hash_bytes(content=self.payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonSchemaProjection:
    """A detached JSON Schema and its assessed application responsibilities."""

    assessment: ProjectionAssessment
    schema: JsonSchemaDocument

    @property
    def model(self) -> ModelVersion:
        """Return the exact publication."""
        return self.assessment.model

    @property
    def mapping(self) -> MappingDescriptor:
        """Return the selected profile."""
        if self.assessment.mapping is None:
            raise ValueError("The projection has no available mapping")
        return self.assessment.mapping

    @property
    def issues(self) -> Sequence[Issue]:
        """Expose the assessment diagnostics."""
        return self.assessment.issues

    @property
    def consumer_obligations(self) -> Sequence[ConsumerObligation]:
        """Return all required receiver checks."""
        return self.assessment.consumer_obligations


@dataclass(frozen=True, kw_only=True)
class RdfDocument:
    """One exact byte representation and its intended graph role."""

    model: ModelVersion
    role: RdfGraphRole
    graph_iri: Iri
    syntax: RdfSyntax
    payload: bytes = field(repr=False)
    content_hash: ContentHash

    @property
    def media_type(self) -> str:
        """Return the parser media type for the delivered bytes."""
        return "text/turtle" if self.syntax is RdfSyntax.TURTLE else "application/ld+json"

    @property
    def suggested_filename(self) -> str:
        """Offer a role-specific basename without selecting a storage path."""
        suffix = "ttl" if self.syntax is RdfSyntax.TURTLE else "jsonld"
        return f"{self.role.value}.{suffix}"

    def __post_init__(self) -> None:
        """Verify transport identity separately from model and graph identities."""
        RuntimeTypeValidation.require_exact(
            value=self.model, expected=ModelVersion, field="Graph model"
        )
        RuntimeTypeValidation.require_exact(
            value=self.role, expected=RdfGraphRole, field="Graph role"
        )
        RuntimeTypeValidation.require_exact(value=self.graph_iri, expected=Iri, field="Graph IRI")
        RuntimeTypeValidation.require_exact(
            value=self.syntax, expected=RdfSyntax, field="Graph syntax"
        )
        RuntimeTypeValidation.require_exact(value=self.payload, expected=bytes, field="Graph bytes")
        if self.content_hash != Hashing.hash_bytes(content=self.payload):
            raise ValueError("Use the exact digest of the serialized graph")


@dataclass(frozen=True, kw_only=True)
class SemanticOntologyDependency:
    """A formally adopted closure bound to its exact scoped model."""

    model: ModelVersion
    ontology: OntologyClosurePin

    def __post_init__(self) -> None:
        """Require exact model and closure pins."""
        RuntimeTypeValidation.require_exact(
            value=self.model, expected=ModelVersion, field="Ontology owner"
        )
        RuntimeTypeValidation.require_exact(
            value=self.ontology, expected=OntologyClosurePin, field="Ontology dependency"
        )


@dataclass(frozen=True, kw_only=True)
class RdfProjection:
    """Complete mapped RDF roles and selected external source material."""

    model: ModelVersion
    base_iri: Iri
    mapping: MappingDescriptor
    assessment: ProjectionAssessment
    manifest: bytes = field(repr=False)
    documents: Sequence[RdfDocument]
    identities: Sequence[IdentityBinding]
    dependencies: Sequence[ModelVersion]
    issues: Sequence[Issue]
    limitations: Sequence[str]
    ontologies: Sequence[OntologyClosure] = field(default=(), repr=False)
    consumer_obligations: Sequence[ConsumerObligation] = ()
    ontology_dependencies: Sequence[SemanticOntologyDependency] = ()

    @property
    def manifest_hash(self) -> ContentHash:
        """Identify the exact companion to distribute with each role."""
        return Hashing.hash_bytes(content=self.manifest)

    def get_document(self, *, role: RdfGraphRole, model: ModelVersion | None = None) -> RdfDocument:
        """Select exactly one graph by role and full released model pin."""
        RuntimeTypeValidation.require_exact(value=role, expected=RdfGraphRole, field="RDF role")
        owner = self.model if model is None else model
        RuntimeTypeValidation.require_exact(
            value=owner, expected=ModelVersion, field="Released model"
        )
        matches = [item for item in self.documents if item.role is role and item.model == owner]
        if len(matches) != 1:
            raise ValueError("Select exactly one graph for a released model and role")
        return matches[0]

    def get_term_iri(self, *, definition: Definition) -> Iri:
        """Resolve only an existing top-level binding for this exact revision."""
        _require_published_definition(definition=definition)
        matches = [
            item.term_iri
            for item in self.identities
            if not item.local_path
            and item.definition.model.scope == definition.scope
            and item.definition.definition_id == definition.id
            and item.definition.definition_revision == definition.revision
        ]
        if len(matches) != 1:
            raise ValueError("Select exactly one definition revision in this projection")
        return matches[0]

    def __post_init__(self) -> None:
        """Require distinct graph roles for the exact projection closure."""
        RuntimeTypeValidation.require_exact(
            value=self.model, expected=ModelVersion, field="Projection model"
        )
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=MappingDescriptor, field="Projection mapping"
        )
        require_projection_base(value=self.base_iri)
        RuntimeTypeValidation.require_exact(
            value=self.manifest, expected=bytes, field="RDF manifest"
        )
        for name, items, expected in (
            ("documents", self.documents, RdfDocument),
            ("identities", self.identities, IdentityBinding),
            ("dependencies", self.dependencies, ModelVersion),
            ("issues", self.issues, Issue),
            ("limitations", self.limitations, str),
            ("ontologies", self.ontologies, OntologyClosure),
            ("ontology_dependencies", self.ontology_dependencies, SemanticOntologyDependency),
        ):
            object.__setattr__(
                self,
                name,
                SequenceValidation.snapshot_sequence(items=items, item_type=expected, field=name),
            )
        metadata = ProjectionMetadata(consumer_obligations=self.consumer_obligations)
        object.__setattr__(self, "consumer_obligations", metadata.consumer_obligations)
        models = {self.model, *self.dependencies}
        roles = {(document.model, document.role) for document in self.documents}
        if roles != {(model, role) for model in models for role in RdfGraphRole} or len(
            roles
        ) != len(self.documents):
            raise ValueError("Preserve the four graph roles for each exact projected release")
        if len({document.graph_iri for document in self.documents}) != len(self.documents):
            raise ValueError("Use a distinct IRI for each projected graph role")


@dataclass(frozen=True, kw_only=True)
class ValidationGraphs:
    """Deterministic unpublished metadata and separate validation shape roles."""

    candidate: CandidatePin
    mapping: MappingDescriptor
    model_metadata: Sequence[OntologyStatement]
    model_shapes: Sequence[OntologyStatement]
    instance_shapes: Sequence[OntologyStatement]
    locations: Sequence[tuple[Iri, Sequence[str | int]]]
    issues: Sequence[Issue] = ()
    asserted_ontologies: Sequence[Sequence[OntologyStatement]] | None = None
    adopted_ontologies: Sequence[OntologyClosure] = ()

    def __post_init__(self) -> None:
        """Capture the exact candidate graph and declared diagnostic paths."""
        RuntimeTypeValidation.require_exact(
            value=self.candidate, expected=CandidatePin, field="Candidate pin"
        )
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=MappingDescriptor, field="Mapping"
        )
        for field_name in ("model_metadata", "model_shapes", "instance_shapes"):
            rows: Sequence[OntologyStatement] = (
                self.model_metadata
                if field_name == "model_metadata"
                else self.model_shapes
                if field_name == "model_shapes"
                else self.instance_shapes
            )
            object.__setattr__(
                self,
                field_name,
                SequenceValidation.snapshot_sequence(
                    items=rows,
                    item_type=OntologyStatement,
                    field=field_name,
                ),
            )
        if self.asserted_ontologies is not None:
            if not SequenceValidation.is_non_string_sequence(value=self.asserted_ontologies):
                raise TypeError("Supply a sequence of asserted ontology graphs")
            object.__setattr__(
                self,
                "asserted_ontologies",
                tuple(
                    SequenceValidation.snapshot_sequence(
                        items=rows, item_type=OntologyStatement, field="Ontology graph"
                    )
                    for rows in self.asserted_ontologies
                ),
            )
        object.__setattr__(
            self,
            "adopted_ontologies",
            SequenceValidation.snapshot_sequence(
                items=self.adopted_ontologies, item_type=OntologyClosure, field="Adopted ontologies"
            ),
        )
        if not SequenceValidation.is_non_string_sequence(value=self.locations):
            raise TypeError("Supply a sequence of exact diagnostic locations")
        captured: list[tuple[Iri, tuple[str | int, ...]]] = []
        for node, parts in self.locations:
            RuntimeTypeValidation.require_exact(value=node, expected=Iri, field="Diagnostic node")
            if not SequenceValidation.is_non_string_sequence(value=parts) or any(
                type(part) not in (str, int) for part in parts
            ):
                raise TypeError("Supply a sequence of diagnostic path segments")
            captured.append((node, tuple(parts)))
        if len({node for node, _ in captured}) != len(captured):
            raise ValueError("Bind each validation node to one stable diagnostic path")
        object.__setattr__(self, "locations", tuple(captured))
        object.__setattr__(
            self,
            "issues",
            SequenceValidation.snapshot_sequence(
                items=self.issues,
                item_type=Issue,
                field="Shape compilation issues",
            ),
        )
