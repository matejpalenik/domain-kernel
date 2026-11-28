"""Map assessed business shapes to a closed LinkML document."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, assert_never, final
from urllib.parse import quote

from domain_kernel.modeling.domain.bundle_shapes import wire_shape
from domain_kernel.modeling.domain.interchange import IdentityBinding
from domain_kernel.modeling.domain.linkml import OpenValueSetAnnotation
from domain_kernel.modeling.domain.mappers._linkml_context import _Context
from domain_kernel.modeling.domain.rdf_graphs import model_iri
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.concept_reference_type import ConceptReferenceType
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.scalar_value_type import ScalarValueType
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.structured_value_type import StructuredValueType
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.domain.value_objects.value_set_type import ValueSetType

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.modeling.domain.interchange import ProjectionAssessment
    from domain_kernel.modeling.domain.schema_selection import PublishedShapes, SelectedDefinition
    from domain_kernel.shared.domain.entities.attribute_definition import AttributeDefinition
    from domain_kernel.shared.domain.value_objects.cardinality_bounds import CardinalityBounds
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
        PinnedDefinitionReference,
    )
    from domain_kernel.shared.domain.value_objects.value_set_member import ValueSetMember
    from domain_kernel.shared.json_value import JsonValue


@final
class LinkmlDocumentMapper:
    """Map assessed business shapes to a closed LinkML document."""

    @staticmethod
    def _wire(*, value: object) -> JsonValue:
        """Reuse the complete bundle's ordinary versioned value encodings."""
        return wire_shape(hint=type(value)).render(value)

    @staticmethod
    def _annotation(*, value: JsonValue) -> str:
        """Store an exact JSON value in a native LinkML annotation string."""
        return CanonicalJson.encode(value=value).decode("utf-8")

    @staticmethod
    def schema_iri(*, base: Iri, model: ModelVersion) -> Iri:
        """Address the selected schema's published model version."""
        prefix = model_iri(base=base, model=model).value
        return Iri(value=f"{prefix}versions/{quote(model.version, safe='')}/linkml")

    @staticmethod
    def _names(*, selected: Sequence[SelectedDefinition]) -> dict[PinnedDefinitionReference, str]:
        """Derive stable, collision-free names for the selected definitions."""
        counts = Counter(item.definition.name for item in selected)
        used: set[str] = set()
        names: dict[PinnedDefinitionReference, str] = {}
        for item in selected:
            label = item.definition.name
            if counts[label] > 1:
                label = f"{label}--{item.pin.model.scope.model_id.value.encode().hex()}"
            if label in used:
                label += f"--{item.pin.definition_id.value.encode().hex()}"
            used.add(label)
            names[item.pin] = label
        return names

    @staticmethod
    def _metadata(*, item: SelectedDefinition) -> dict[str, JsonValue]:
        """Carry definition metadata into LinkML annotations."""
        definition = item.definition
        return {
            "dk:definition": LinkmlDocumentMapper._annotation(
                value={
                    "version": "1",
                    "name": definition.name,
                    "source": LinkmlDocumentMapper._wire(value=item.pin),
                    "kind": definition.kind.value,
                    "terminology": LinkmlDocumentMapper._wire(value=definition.terminology),
                }
            )
        }

    @staticmethod
    def _member_meaning(
        *, context: _Context, owner: ModelVersion, item: ValueSetMember
    ) -> str | None:
        """Resolve a vocabulary member semantic resource."""
        if item.unit is not None:
            return context.iri(item=context.index.resolve(owner=owner, reference=item.unit)).value
        return None if item.ontology_term is None else item.ontology_term.term_iri.value

    @staticmethod
    def _vocabulary(
        *, context: _Context, item: SelectedDefinition, body: ValueSetDefinition
    ) -> dict[str, JsonValue]:
        """Represent a closed set as an enum and an open set as a type."""
        meta = LinkmlDocumentMapper._metadata(item=item)
        common: dict[str, JsonValue] = {
            "title": item.definition.display_name,
            "description": item.definition.meaning,
            "aliases": list(item.definition.aliases),
            "annotations": meta,
        }
        if body.membership is ValueSetMembership.OPEN:
            common["typeof"] = "string"
            common["uri"] = context.iri(item=item).value
            meta["dk:open_value_set"] = LinkmlDocumentMapper._annotation(
                value=LinkmlDocumentMapper._wire(
                    value=OpenValueSetAnnotation(source=item.pin, body=body)
                )
            )
            return common
        common["enum_uri"] = context.iri(item=item).value
        codes: dict[str, JsonValue] = {}
        for member in body.members:
            code: dict[str, JsonValue] = {
                "title": member.label.value,
                "description": member.meaning.value,
            }
            meaning = LinkmlDocumentMapper._member_meaning(
                context=context, owner=item.pin.model, item=member
            )
            if meaning is not None:
                code["meaning"] = meaning
            codes[member.code.value] = code
        common["permissible_values"] = codes
        meta["dk:closed_value_set"] = LinkmlDocumentMapper._annotation(
            value=LinkmlDocumentMapper._wire(value=body)
        )
        return common

    @staticmethod
    def _range(*, context: _Context, item: SelectedDefinition, field: AttributeDefinition) -> str:
        """Resolve a field range to a LinkML name."""
        value = field.value_type
        match value:
            case ScalarValueType():
                return value.data_type.value
            case (
                ConceptReferenceType(concept=target)
                | StructuredValueType(structure=target)
                | ValueSetType(value_set=target)
            ):
                return context.names[
                    context.index.resolve(owner=item.pin.model, reference=target).pin
                ]
            case _:
                assert_never(value)

    @staticmethod
    def _local_iri(*, parent: Iri, segment: str, identifier: str) -> Iri:
        """Address a local field or relationship slot."""
        return Iri(value=f"{parent.value}/{segment}/{quote(identifier, safe='')}")

    @staticmethod
    def _field(
        *, context: _Context, item: SelectedDefinition, field: AttributeDefinition
    ) -> tuple[dict[str, JsonValue], IdentityBinding]:
        """Map a field and its provenance to a LinkML attribute."""
        iri = LinkmlDocumentMapper._local_iri(
            parent=context.iri(item=item), segment="attributes", identifier=field.id.value
        )
        native: dict[str, JsonValue] = {
            "title": field.display_name,
            "slot_uri": iri.value,
            "range": LinkmlDocumentMapper._range(context=context, item=item, field=field),
            "required": field.required,
            "annotations": {
                "dk:attribute": LinkmlDocumentMapper._annotation(
                    value={
                        "version": "1",
                        "source": field.id.value,
                        "terminology": LinkmlDocumentMapper._wire(value=field.terminology),
                    }
                )
            },
        }
        if isinstance(field.value_type, (StructuredValueType, ConceptReferenceType)):
            native["inlined"] = isinstance(field.value_type, StructuredValueType)
        if field.collection is CollectionKind.SET:
            native["multivalued"] = True
            native["list_elements_unique"] = True
            native["list_elements_ordered"] = False
            native["minimum_cardinality"] = 0 if field.min_items is None else field.min_items.value
            if field.max_items is not None:
                native["maximum_cardinality"] = field.max_items.value
        return native, IdentityBinding(
            definition=item.pin, term_iri=iri, local_path=("attributes", field.id.value)
        )

    @staticmethod
    def _class(
        *,
        context: _Context,
        item: SelectedDefinition,
        body: ConceptDefinition | StructuredValueDefinition,
    ) -> tuple[dict[str, JsonValue], tuple[IdentityBinding, ...]]:
        """Describe one concept or structured value and its attribute identities."""
        meta = LinkmlDocumentMapper._metadata(item=item)
        slots: dict[str, JsonValue] = {}
        identities: list[IdentityBinding] = []
        record: dict[str, JsonValue] = {
            "title": item.definition.display_name,
            "description": item.definition.meaning,
            "class_uri": context.iri(item=item).value,
            "aliases": list(item.definition.aliases),
            "annotations": meta,
            "attributes": slots,
        }
        for field in body.attributes:
            slots[field.name], binding = LinkmlDocumentMapper._field(
                context=context, item=item, field=field
            )
            identities.append(binding)
        meta["dk:field_order"] = LinkmlDocumentMapper._annotation(
            value=[field.name for field in body.attributes]
        )
        if isinstance(body, ConceptDefinition) and body.keys:
            by_id = {field.id: field.name for field in body.attributes}
            keys: dict[str, JsonValue] = {}
            for key in body.keys:
                keys[key.name] = {"unique_key_slots": [by_id[field] for field in key.attributes]}
                identities.append(
                    IdentityBinding(
                        definition=item.pin,
                        term_iri=LinkmlDocumentMapper._local_iri(
                            parent=context.iri(item=item), segment="keys", identifier=key.id.value
                        ),
                        local_path=("keys", key.id.value),
                    )
                )
            record["unique_keys"] = keys
            meta["dk:key_labels"] = LinkmlDocumentMapper._annotation(
                value=[{"name": key.name, "title": key.display_name} for key in body.keys]
            )
        if isinstance(body, StructuredValueDefinition) and body.quantity is not None:
            meta["dk:quantity"] = LinkmlDocumentMapper._annotation(
                value=LinkmlDocumentMapper._wire(value=body.quantity)
            )
        return record, tuple(identities)

    @staticmethod
    def _relationship_slot(  # noqa: PLR0913 - Pin both directions and their scoped identity.
        *,
        peer: str,
        inverse: str,
        iri: Iri,
        bounds: CardinalityBounds,
        definition: SelectedDefinition,
        direction: str,
    ) -> dict[str, JsonValue]:
        """Map one directed edge to its native LinkML slot."""
        annotations = LinkmlDocumentMapper._metadata(item=definition)
        annotations["dk:direction"] = direction
        native: dict[str, JsonValue] = {
            "title": definition.definition.display_name,
            "description": definition.definition.meaning,
            "aliases": list(definition.definition.aliases),
            "slot_uri": iri.value,
            "range": peer,
            "inverse": inverse,
            "inlined": False,
            "multivalued": True,
            "list_elements_unique": True,
            "list_elements_ordered": False,
            "required": bounds.minimum.value > 0,
            "minimum_cardinality": bounds.minimum.value,
            "annotations": annotations,
        }
        if bounds.maximum is not None:
            native["maximum_cardinality"] = bounds.maximum.value
        return native

    @staticmethod
    def _relationships(
        *,
        context: _Context,
        items: Sequence[SelectedDefinition],
        classes: dict[str, dict[str, JsonValue]],
    ) -> tuple[dict[str, JsonValue], tuple[IdentityBinding, ...]]:
        """Attach relationship slots and inverse directions to classes."""
        slots: dict[str, JsonValue] = {}
        identities: list[IdentityBinding] = []
        class_slots: dict[str, list[str]] = {}
        for item in items:
            body = item.definition.body
            if not isinstance(body, RelationshipDefinition):
                continue
            source = context.index.resolve(owner=item.pin.model, reference=body.source_concept_id)
            target = context.index.resolve(owner=item.pin.model, reference=body.target_concept_id)
            source_name, target_name = context.names[source.pin], context.names[target.pin]
            identity = context.iri(item=item)
            scope = item.pin.model.scope.model_id.value.encode().hex()
            name = f"dk--{scope}--{item.pin.definition_id.value.encode().hex()}"
            forward, inverse = name + "--forward", name + "--inverse"
            class_slots.setdefault(source_name, []).append(forward)
            class_slots.setdefault(target_name, []).append(inverse)
            for direction, key, other, peer, bounds in (
                ("outgoing", forward, inverse, target_name, body.cardinality.outgoing),
                ("incoming", inverse, forward, source_name, body.cardinality.incoming),
            ):
                term = LinkmlDocumentMapper._local_iri(
                    parent=identity, segment="slots", identifier=direction
                )
                slots[key] = LinkmlDocumentMapper._relationship_slot(
                    peer=peer,
                    inverse=other,
                    iri=term,
                    bounds=bounds,
                    definition=item,
                    direction=direction,
                )
                identities.append(
                    IdentityBinding(definition=item.pin, term_iri=term, local_path=(direction,))
                )
        for name, keys in class_slots.items():
            classes[name]["slots"] = keys
        return slots, tuple(identities)

    @staticmethod
    def from_shapes(
        *,
        index: PublishedShapes,
        selected: Sequence[SelectedDefinition],
        excluded: Sequence[DefinitionId],
        base: Iri,
        report: ProjectionAssessment,
    ) -> tuple[dict[str, JsonValue], tuple[IdentityBinding, ...]]:
        """Build a closed flat schema with all members and exact provenance."""
        context = _Context(
            index=index, names=LinkmlDocumentMapper._names(selected=selected), base=base
        )
        classes: dict[str, dict[str, JsonValue]] = {}
        enums: dict[str, JsonValue] = {}
        types: dict[str, JsonValue] = {}
        identities: list[IdentityBinding] = []
        for item in selected:
            name, body = context.names[item.pin], item.definition.body
            if isinstance(body, (ConceptDefinition, StructuredValueDefinition)):
                classes[name], fields = LinkmlDocumentMapper._class(
                    context=context, item=item, body=body
                )
                identities.extend(fields)
            elif isinstance(body, ValueSetDefinition):
                destination = enums if body.membership is ValueSetMembership.CLOSED else types
                destination[name] = LinkmlDocumentMapper._vocabulary(
                    context=context, item=item, body=body
                )
            elif not isinstance(body, (RelationshipDefinition, UnitDefinition)):
                raise TypeError("Select only supported shape definitions")
            identities.append(IdentityBinding(definition=item.pin, term_iri=context.iri(item=item)))
        slots, directions = LinkmlDocumentMapper._relationships(
            context=context, items=selected, classes=classes
        )
        units, bindings = index.units(selected=selected)
        iri = LinkmlDocumentMapper.schema_iri(base=base, model=report.model)
        class_records: dict[str, JsonValue] = dict(classes.items())
        schema: dict[str, JsonValue] = {
            "id": iri.value,
            "name": "domain-kernel-shapes",
            "title": "Published business shapes",
            "default_prefix": "dk_project",
            "prefixes": {
                "dk_project": iri.value + "/",
                "linkml": "https://w3id.org/linkml/",
                "dk": "https://domain-kernel.invalid/vocabulary/dk-linkml/1.0#",
            },
            "imports": ["linkml:types"],
            "classes": class_records,
            "slots": slots,
            "enums": enums,
            "types": types,
            "annotations": {
                "dk:units": LinkmlDocumentMapper._annotation(
                    value=[LinkmlDocumentMapper._wire(value=item) for item in units]
                ),
                "dk:unit_bindings": LinkmlDocumentMapper._annotation(
                    value=[LinkmlDocumentMapper._wire(value=item) for item in bindings]
                ),
                "dk:projection": LinkmlDocumentMapper._annotation(
                    value={
                        "version": "1",
                        "base_iri": base.value,
                        "model": LinkmlDocumentMapper._wire(value=report.model),
                        "mapping": report.mapping.id.value if report.mapping else None,
                        "assessment": report.content_hash.value,
                        "selected": [
                            LinkmlDocumentMapper._wire(value=item.pin) for item in selected
                        ],
                        "excluded_definition_ids": [item.value for item in excluded],
                        "dependency_models": [
                            LinkmlDocumentMapper._wire(value=model)
                            for model in dict.fromkeys(
                                item.pin.model
                                for item in selected
                                if item.pin.model != report.model
                            )
                        ],
                        "obligations": [
                            LinkmlDocumentMapper._wire(value=item)
                            for item in report.consumer_obligations
                        ],
                    }
                ),
            },
        }
        return schema, (*identities, *directions)
