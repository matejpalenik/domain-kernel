"""Portable LinkML schema documents and immutable import/projection results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, final

from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.interchange import (
    IdentityBinding,
    LinkmlSyntax,
    MappingDescriptor,
    ProjectionAssessment,
)
from domain_kernel.modeling.domain.portable_json import (
    PortableReadError,
    read_portable_value,
    require_portable_depth,
)
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan
from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.projection_metadata import ProjectionMetadata
from domain_kernel.shared.domain.value_objects.schema_origin import SchemaOrigin
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
    from domain_kernel.shared.json_value import JsonValue


@final
class LinkmlAnnotation:
    """Bound each native annotation by its actual UTF-8 bytes in both directions."""

    _MAX_BYTES = 4 * 1024 * 1024
    _MAX_DEPTH = 39  # The original 40-level parser included a one-level wrapper.

    @classmethod
    def encode(cls, *, value: JsonValue) -> str:
        """Check the final value before delivering a schema."""
        require_portable_depth(
            document=value, resource="LinkML annotation", max_depth=cls._MAX_DEPTH
        )
        payload = CanonicalJson.encode(value=value)
        if len(payload) > cls._MAX_BYTES:
            raise PortableReadError(
                code="linkml_annotation_size",
                message="Reduce selection or disclosure to keep each annotation within 4 MiB.",
            )
        return payload.decode("utf-8")

    @classmethod
    def decode(cls, *, value: str) -> JsonValue:
        """Read a single JSON value without counting a synthetic object wrapper."""
        return read_portable_value(
            payload=value,
            expected_hash=None,
            max_bytes=cls._MAX_BYTES,
            max_depth=cls._MAX_DEPTH,
            resource="LinkML annotation",
        )


@dataclass(frozen=True, kw_only=True)
class SchemaDocument:
    """A declared LinkML schema ID, syntax and exact-byte digest."""

    schema_iri: Iri
    syntax: LinkmlSyntax
    payload: bytes = field(repr=False)
    content_hash: ContentHash

    def __post_init__(self) -> None:
        """Verify the transport envelope's nominal fields."""
        RuntimeTypeValidation.require_exact(value=self.schema_iri, expected=Iri, field="Schema IRI")
        RuntimeTypeValidation.require_exact(
            value=self.syntax, expected=LinkmlSyntax, field="LinkML syntax"
        )
        RuntimeTypeValidation.require_exact(
            value=self.payload, expected=bytes, field="Schema bytes"
        )
        RuntimeTypeValidation.require_exact(
            value=self.content_hash, expected=ContentHash, field="Schema digest"
        )


@dataclass(frozen=True, kw_only=True)
class OpenValueSetAnnotation:
    """Known codes and SDK bindings on a permissive named LinkML string type."""

    source: PinnedDefinitionReference
    body: ValueSetDefinition
    version: Literal["1"] = field(default="1", init=False)

    def __post_init__(self) -> None:
        """Require the declared version and an open value-set body."""
        RuntimeTypeValidation.require_exact(
            value=self.source, expected=PinnedDefinitionReference, field="Value-set pin"
        )
        RuntimeTypeValidation.require_exact(
            value=self.body, expected=ValueSetDefinition, field="Open value set"
        )
        RuntimeTypeValidation.require_exact(
            value=self.version, expected=str, field="Open value-set annotation version"
        )
        if self.version != "1" or self.body.membership is not ValueSetMembership.OPEN:
            raise ValueError("Use a supported annotation of an open value set")


@dataclass(frozen=True, kw_only=True)
class LinkmlProjection:
    """A delivered schema and the exact shape selection it represents."""

    model: ModelVersion
    mapping: MappingDescriptor
    assessment: ProjectionAssessment
    schema: SchemaDocument
    dependencies: Sequence[SchemaDocument]
    selected: Sequence[PinnedDefinitionReference]
    excluded_definition_ids: Sequence[DefinitionId]
    identities: Sequence[IdentityBinding]
    issues: Sequence[Issue]
    consumer_obligations: Sequence[ConsumerObligation] = ()

    def __post_init__(self) -> None:
        """Keep exact transport and selection metadata immutable."""
        RuntimeTypeValidation.require_exact(value=self.model, expected=ModelVersion, field="Model")
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=MappingDescriptor, field="Mapping"
        )
        RuntimeTypeValidation.require_exact(
            value=self.schema, expected=SchemaDocument, field="LinkML schema"
        )
        for name, items, kind in (
            ("dependencies", self.dependencies, SchemaDocument),
            ("selected", self.selected, PinnedDefinitionReference),
            ("excluded_definition_ids", self.excluded_definition_ids, DefinitionId),
            ("identities", self.identities, IdentityBinding),
            ("issues", self.issues, Issue),
        ):
            object.__setattr__(
                self,
                name,
                SequenceValidation.snapshot_sequence(items=items, item_type=kind, field=name),
            )
        obligations = ProjectionMetadata(consumer_obligations=self.consumer_obligations)
        object.__setattr__(self, "consumer_obligations", obligations.consumer_obligations)


@dataclass(frozen=True, kw_only=True)
class SchemaImportResult:
    """A proposed authoring plan or explicit diagnostics for an unsupported shape."""

    plan: ModelChangePlan | None
    mapping: MappingDescriptor
    origins: Sequence[SchemaOrigin]
    issues: Sequence[Issue]

    def __post_init__(self) -> None:
        """Detach the analysis and reject a plan with unresolved errors."""
        if self.plan is not None:
            RuntimeTypeValidation.require_exact(
                value=self.plan, expected=ModelChangePlan, field="Import plan"
            )
            if self.issues:
                raise ValueError("Resolve the schema findings before proposing changes")
        RuntimeTypeValidation.require_exact(
            value=self.mapping, expected=MappingDescriptor, field="Mapping"
        )
        object.__setattr__(
            self,
            "origins",
            SequenceValidation.snapshot_sequence(
                items=self.origins, item_type=SchemaOrigin, field="Origins"
            ),
        )
        object.__setattr__(
            self,
            "issues",
            SequenceValidation.snapshot_sequence(
                items=self.issues, item_type=Issue, field="Issues"
            ),
        )
