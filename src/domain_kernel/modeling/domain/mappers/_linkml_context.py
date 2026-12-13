"""Hold the inputs shared across one LinkML mapping."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.rdf_graphs import definition_iri

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.schema_selection import PublishedShapes, SelectedDefinition
    from domain_kernel.shared.domain.value_objects.iri import Iri
    from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
        PinnedDefinitionReference,
    )

__all__ = ["_Context"]


@dataclass(frozen=True, kw_only=True)
class _Context:
    """Carry indexes and names for one LinkML projection."""

    index: PublishedShapes
    names: dict[PinnedDefinitionReference, str]
    base: Iri

    def iri(self, *, item: SelectedDefinition) -> Iri:
        """Resolve the published IRI of a selected definition."""
        return definition_iri(base=self.base, identity=item.pin)
