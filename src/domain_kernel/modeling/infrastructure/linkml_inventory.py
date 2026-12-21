"""Reconcile each reviewed LinkML document with its native declarations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.interchange import LINKML_MAPPING, require_projection_base
from domain_kernel.modeling.domain.mappers.linkml_document_mapper import LinkmlDocumentMapper
from domain_kernel.modeling.domain.projection_scope import obligation_record
from domain_kernel.modeling.domain.rdf_graphs import definition_iri
from domain_kernel.modeling.infrastructure.linkml_closure import items, record, text
from domain_kernel.modeling.infrastructure.linkml_import_values import annotation_value, wire_object
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
from domain_kernel.shared.domain.value_objects.collection_semantics_obligation import (
    CollectionSemanticsObligation,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.concept_reference_type import ConceptReferenceType
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.key_enforcement_obligation import (
    KeyEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.reference_target_obligation import (
    ReferenceTargetObligation,
)
from domain_kernel.shared.domain.value_objects.relationship_enforcement_obligation import (
    RelationshipEnforcementObligation,
)
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Mapping

    from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
    from domain_kernel.modeling.domain.identifiers.key_id import KeyId
    from domain_kernel.modeling.infrastructure.linkml_closure import Fragment
    from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
    from domain_kernel.shared.domain.value_objects.relationship_cardinality import (
        RelationshipCardinality,
    )
    from domain_kernel.shared.domain.value_objects.structured_value_definition import (
        StructuredValueDefinition,
    )
    from domain_kernel.shared.json_value import JsonValue


_FIELDS = {
    "version",
    "base_iri",
    "adapter_versions",
    "model",
    "mapping",
    "syntax",
    "assessment",
    "selected",
    "excluded_definition_ids",
    "dependencies",
    "obligations",
    "support",
    "discovery_scopes",
    "disclosure",
    "omissions",
    "metadata_hash",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceMembers:
    """Translate fresh proposal IDs back to their annotated source members."""

    attributes: Mapping[AttributeId, AttributeId]
    keys: Mapping[KeyId, KeyId]
    targets: Mapping[DefinitionId, PinnedDefinitionReference]


@final
class LinkmlInventory:
    """Consume each pinned declaration and each reviewed check exactly once."""

    def __init__(self, *, native: JsonValue, fragment: Fragment) -> None:
        """Check the envelope and index the exact source pins and typed duties."""
        entries = record(value=annotation_value(native=native))
        if (
            set(entries) != _FIELDS
            or entries["version"] != "2"
            or entries["mapping"] != LINKML_MAPPING.value
            or entries["syntax"] != fragment.document.syntax.value
        ):
            raise ValueError("Use the complete pinned LinkML projection contract")
        signed = {k: v for k, v in entries.items() if k != "metadata_hash"}
        if Hashing.hash_json(value=signed).value != entries["metadata_hash"]:
            raise ValueError("Restore the exact projection inventory")
        self._base = Iri(value=text(value=entries["base_iri"]))
        require_projection_base(value=self._base)
        model = wire_object(value=entries["model"], kind=ModelVersion)
        if (
            LinkmlDocumentMapper.schema_iri(base=self._base, model=model)
            != fragment.document.schema_iri
        ):
            raise ValueError("Match the schema to its selected model version")
        selected = tuple(
            wire_object(value=item, kind=PinnedDefinitionReference)
            for item in items(value=entries["selected"])
        )
        support = tuple(
            wire_object(value=record(value=item)["owner"], kind=PinnedDefinitionReference)
            for item in items(value=entries["support"])
        )
        dependencies = tuple(
            wire_object(value=item, kind=ModelVersion)
            for item in items(value=entries["dependencies"])
        )
        self._selected = frozenset(selected)
        self._pending = set(selected)
        if (
            selected != support
            or len(self._pending) != len(selected)
            or len(set(dependencies)) != len(dependencies)
            or {pin.model for pin in selected if pin.model != model} != set(dependencies)
        ):
            raise ValueError("Supply the reviewed scope for each selected owner")
        obligations = items(value=entries["obligations"])
        # Byte equality distinguishes JSON true from 1, including nested parameters.
        self._checks = {CanonicalJson.encode(value=item) for item in obligations}
        if len(self._checks) != len(obligations):
            raise ValueError("Declare each reviewed check only once")

    def declare(self, *, pin: PinnedDefinitionReference) -> Iri:
        """Return the reviewed IRI for one selected class, vocabulary or reusable unit."""
        self._pending.remove(pin)
        return definition_iri(base=self._base, identity=pin)

    def check_record(
        self,
        *,
        owner: PinnedDefinitionReference,
        body: ConceptDefinition | StructuredValueDefinition,
        members: SourceMembers,
    ) -> None:
        """Recover the duties from parsed fields and keys using the original IDs."""
        names = {members.attributes[a.id]: a.name for a in body.attributes}
        for field in body.attributes:
            source = members.attributes[field.id]
            if field.collection is CollectionKind.SET:
                self._consume(
                    duty=CollectionSemanticsObligation(
                        owner=owner,
                        attribute=source,
                        required=field.required,
                        minimum=field.min_items.value if field.min_items else 0,
                        maximum=field.max_items.value if field.max_items else None,
                    ),
                    names=names,
                )
            if isinstance(field.value_type, ConceptReferenceType):
                target = field.value_type.concept
                if not isinstance(target, DefinitionId):
                    raise TypeError("Resolve each reference to an imported concept")
                if members.targets[target] not in self._selected:
                    raise ValueError("Include each referenced concept in this selection")
                self._consume(
                    duty=ReferenceTargetObligation(
                        owner=owner, attribute=source, target=members.targets[target]
                    ),
                    names=names,
                )
        if isinstance(body, ConceptDefinition):
            for key in body.keys:
                self._consume(
                    duty=KeyEnforcementObligation(
                        owner=owner,
                        key=members.keys[key.id],
                        attributes=tuple(members.attributes[a] for a in key.attributes),
                    ),
                    names=names,
                )

    def check_relationship(
        self,
        *,
        owner: PinnedDefinitionReference,
        source: PinnedDefinitionReference,
        target: PinnedDefinitionReference,
        cardinality: RelationshipCardinality,
    ) -> None:
        """Check both native directions as a single reviewed relationship."""
        if source not in self._selected or target not in self._selected:
            raise ValueError("Include both relationship endpoints in this selection")
        self._pending.remove(owner)
        self._consume(
            duty=RelationshipEnforcementObligation(
                relationship=owner, source=source, target=target, cardinality=cardinality
            ),
            names={},
        )

    def verify_complete(self) -> None:
        """Reject selected definitions and checks missing from the native schema."""
        if self._pending or self._checks:
            raise ValueError("Restore every reviewed declaration and obligation")

    def _consume(self, *, duty: ConsumerObligation, names: Mapping[AttributeId, str]) -> None:
        expected = obligation_record(duty=duty, names=names)
        self._checks.remove(CanonicalJson.encode(value=expected))
