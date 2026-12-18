"""A closed projection of approved definitions and permitted resources."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.value_objects.context_definition import ContextDefinition
from domain_kernel.modeling.domain.models import ReferencePackPin
from domain_kernel.shared.domain.value_objects.ontology_closure import OntologyClosure
from domain_kernel.shared.domain.value_objects.relation_type_ref import RelationTypeRef


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryContext:
    """A closed projection of approved definitions and permitted resources."""

    definitions: tuple[ContextDefinition, ...] = ()
    ontologies: tuple[OntologyClosure, ...] = ()
    relation_types: tuple[RelationTypeRef, ...] = ()
    reference_pack: ReferencePackPin | None = None

    def __post_init__(self) -> None:
        """Reject mutable context inventories and untyped pins."""
        for items, expected in (
            (self.definitions, ContextDefinition),
            (self.ontologies, OntologyClosure),
            (self.relation_types, RelationTypeRef),
        ):
            if type(items) is not tuple or any(type(item) is not expected for item in items):
                raise TypeError("Use immutable inventories of exact context values.")
        if self.reference_pack is not None and type(self.reference_pack) is not ReferencePackPin:
            raise TypeError("Use a verified reference pack pin.")
