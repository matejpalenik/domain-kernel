"""Map assessed business shapes to a public JSON Schema document."""

from __future__ import annotations

from typing import TYPE_CHECKING, assert_never, final
from urllib.parse import quote

from domain_kernel.modeling.domain.bundle_shapes import wire_shape
from domain_kernel.modeling.domain.interchange import (
    JSON_SCHEMA_MAPPING,
)
from domain_kernel.modeling.domain.json_schema import JSON_SCHEMA_DIALECT
from domain_kernel.modeling.domain.rdf_graphs import definition_iri, model_iri
from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
from domain_kernel.shared.domain.enums.data_type import DataType
from domain_kernel.shared.domain.enums.nullability import Nullability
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
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.domain.value_objects.value_set_type import ValueSetType

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from domain_kernel.modeling.domain.interchange import ProjectionAssessment
    from domain_kernel.modeling.domain.schema_selection import PublishedShapes, SelectedDefinition
    from domain_kernel.shared.domain.entities.attribute_definition import AttributeDefinition
    from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
        PinnedDefinitionReference,
    )
    from domain_kernel.shared.json_value import JsonValue


@final
class JsonSchemaMapper:
    """Map assessed business shapes to a public JSON Schema document."""

    @staticmethod
    def _key(*, pin: PinnedDefinitionReference) -> str:
        """Build the qualified definition key used in local schema references."""
        return ":".join(
            quote(value, safe="-._")
            for value in (
                pin.model.scope.project_id.value,
                pin.model.scope.model_id.value,
                pin.definition_id.value,
            )
        )

    @staticmethod
    def _reference(*, pin: PinnedDefinitionReference) -> str:
        """Address one mapped definition with a local reference."""
        return f"#/$defs/{quote(JsonSchemaMapper._key(pin=pin), safe=':')}"

    @staticmethod
    def _identity(*, base: Iri, pin: PinnedDefinitionReference) -> dict[str, JsonValue]:
        """Carry the exact model and definition identity."""
        return {
            "@id": {
                "type": "string",
                "format": "iri",
                "pattern": r"^[A-Za-z][A-Za-z0-9+.-]*:[^\s]+$",
            },
            "@type": {"const": definition_iri(base=base, identity=pin).value},
        }

    @staticmethod
    def _envelope(*, base: Iri, pin: PinnedDefinitionReference) -> dict[str, JsonValue]:
        """Constrain an instance to the pinned identity envelope."""
        return {
            "type": "object",
            "properties": JsonSchemaMapper._identity(base=base, pin=pin),
            "required": ["@id", "@type"],
            "additionalProperties": False,
        }

    @staticmethod
    def _value_schema(
        *, index: PublishedShapes, item: SelectedDefinition, field: AttributeDefinition, base: Iri
    ) -> dict[str, JsonValue]:
        """Map the supported value types to their JSON Schema shapes."""
        value = field.value_type
        match value:
            case ScalarValueType():
                return JsonSchemaMapper._scalar(data_type=value.data_type)
            case ConceptReferenceType():
                target = index.resolve(owner=item.pin.model, reference=value.concept)
                return JsonSchemaMapper._envelope(base=base, pin=target.pin)
            case StructuredValueType():
                target = index.resolve(owner=item.pin.model, reference=value.structure)
                return {"$ref": JsonSchemaMapper._reference(pin=target.pin)}
            case ValueSetType():
                target = index.resolve(owner=item.pin.model, reference=value.value_set)
                body = target.definition.body
                if not isinstance(body, ValueSetDefinition):
                    raise TypeError("Resolve the exact published value set")
                shape: dict[str, JsonValue] = {"type": "string"}
                if body.membership is ValueSetMembership.CLOSED:
                    shape["enum"] = [member.code.value for member in body.members]
                return shape
            case _:
                assert_never(value)

    @staticmethod
    def _scalar(*, data_type: DataType) -> dict[str, JsonValue]:
        """Map a scalar data type to its JSON Schema assertions."""
        if data_type is DataType.DECIMAL:
            return {"type": "number"}
        if data_type in (DataType.DATE, DataType.DATETIME):
            return {
                "type": "string",
                "format": "date" if data_type is DataType.DATE else "date-time",
            }
        return {"type": data_type.value}

    @staticmethod
    def _field_shape(
        *, index: PublishedShapes, item: SelectedDefinition, field: AttributeDefinition, base: Iri
    ) -> dict[str, JsonValue]:
        """Carry field presence, cardinality, and value constraints."""
        value = JsonSchemaMapper._value_schema(index=index, item=item, field=field, base=base)
        shape: dict[str, JsonValue] = {"title": field.display_name}
        if field.collection is not CollectionKind.SINGLE:
            shape["type"] = "array"
            shape["items"] = value
            shape["minItems"] = field.min_items.value if field.min_items is not None else 0
            if field.max_items is not None:
                shape["maxItems"] = field.max_items.value
            if field.collection is CollectionKind.SET:
                shape["uniqueItems"] = True
        elif field.nullability is Nullability.ALLOWED:
            shape["anyOf"] = (value, {"type": "null"})
        else:
            shape.update(value)
        return shape

    @staticmethod
    def _relationship_shapes(
        *, index: PublishedShapes, item: SelectedDefinition, base: Iri
    ) -> Iterator[tuple[str, dict[str, JsonValue], bool]]:
        """Map outgoing relationship endpoints to schema properties."""
        handled: set[PinnedDefinitionReference] = set()
        for selected in index.related(item=item):
            body = selected.definition.body
            if not isinstance(body, RelationshipDefinition) or selected.pin in handled:
                continue
            handled.add(selected.pin)
            owner = selected.pin.model
            source = index.resolve(owner=owner, reference=body.source_concept_id)
            target = index.resolve(owner=owner, reference=body.target_concept_id)
            if item.pin == source.pin:
                peer, bounds = target, body.cardinality.outgoing
            else:
                peer, bounds = source, body.cardinality.incoming
            value: dict[str, JsonValue] = {
                "type": "array",
                "items": JsonSchemaMapper._envelope(base=base, pin=peer.pin),
                "uniqueItems": True,
                "minItems": bounds.minimum.value,
            }
            if bounds.maximum is not None:
                value["maxItems"] = bounds.maximum.value
            yield f"rel:{selected.pin.definition_id.value}", value, bounds.minimum.value > 0

    @staticmethod
    def _record(
        *, index: PublishedShapes, item: SelectedDefinition, base: Iri
    ) -> dict[str, JsonValue]:
        """Represent one concept or structured value as a closed object."""
        definition = item.definition
        body = definition.body
        if not isinstance(body, (ConceptDefinition, StructuredValueDefinition)):
            raise TypeError("Render a concept or structured value as a record")
        properties: dict[str, JsonValue] = {}
        required: list[str] = []
        if isinstance(body, ConceptDefinition):
            properties.update(JsonSchemaMapper._identity(base=base, pin=item.pin))
            required.extend(properties)
            for name, value, present in JsonSchemaMapper._relationship_shapes(
                index=index, item=item, base=base
            ):
                properties[name] = value
                if present:
                    required.append(name)
        for field in body.attributes:
            properties[field.name] = JsonSchemaMapper._field_shape(
                index=index, item=item, field=field, base=base
            )
            if field.required:
                required.append(field.name)
        result: dict[str, JsonValue] = {
            "type": "object",
            "title": definition.display_name,
            "description": definition.meaning,
            "properties": properties,
        }
        if required:
            result["required"] = required
        return result

    @staticmethod
    def _wire(*, value: object) -> JsonValue:
        """Encode manifest values using the bundle value contract."""
        return wire_shape(hint=type(value)).render(value)

    @staticmethod
    def _manifest_definition(*, item: SelectedDefinition) -> JsonValue:
        """Record the selected definition in the schema manifest."""
        definition = item.definition
        return {
            "source": JsonSchemaMapper._wire(value=item.pin),
            "name": definition.name,
            "display_name": definition.display_name,
            "meaning": definition.meaning,
            "aliases": list(definition.aliases),
            "terminology": JsonSchemaMapper._wire(value=definition.terminology),
            "body": JsonSchemaMapper._wire(value=definition.body),
        }

    @staticmethod
    def schema_iri(*, base: Iri, owner: PinnedDefinitionReference) -> Iri:
        """Derive the exact versioned schema document identifier."""
        prefix = model_iri(base=base, model=owner.model).value
        release = quote(owner.model.version, safe="")
        identity = quote(owner.definition_id.value, safe="")
        return Iri(value=f"{prefix}versions/{release}/schemas/{identity}")

    @staticmethod
    def from_shapes(
        *,
        index: PublishedShapes,
        root: SelectedDefinition,
        selected: Sequence[SelectedDefinition],
        base: Iri,
        report: ProjectionAssessment,
    ) -> dict[str, JsonValue]:
        """Produce a schema from the same complete selection as its assessment."""
        units, bindings = index.units(selected=selected)
        definitions: dict[str, JsonValue] = {
            JsonSchemaMapper._key(pin=item.pin): JsonSchemaMapper._record(
                index=index, item=item, base=base
            )
            for item in selected
            if isinstance(item.definition.body, (ConceptDefinition, StructuredValueDefinition))
        }
        return {
            "$schema": JSON_SCHEMA_DIALECT,
            "$id": JsonSchemaMapper.schema_iri(base=base, owner=root.pin).value,
            "$ref": JsonSchemaMapper._reference(pin=root.pin),
            "$defs": definitions,
            "x-domain-kernel": {
                "mapping": JSON_SCHEMA_MAPPING.value,
                "model": JsonSchemaMapper._wire(value=report.model),
                "root": JsonSchemaMapper._wire(value=root.pin),
                "assessment": report.content_hash.value,
                "definitions": [
                    JsonSchemaMapper._manifest_definition(item=item) for item in selected
                ],
                "units": [JsonSchemaMapper._wire(value=item) for item in units],
                "unit_bindings": [JsonSchemaMapper._wire(value=item) for item in bindings],
                "consumer_obligations": [
                    JsonSchemaMapper._wire(value=item) for item in report.consumer_obligations
                ],
                "format_assertions": ["iri", "date", "date-time"],
                "parse_decimals_exactly": True,
            },
        }
