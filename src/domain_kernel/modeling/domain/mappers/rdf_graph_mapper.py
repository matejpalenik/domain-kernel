"""Map exact model snapshots and dependencies to portable RDF graph roles."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.mappers._rdf_graph_builder import RdfGraphBuilder
from domain_kernel.modeling.domain.rdf_graphs import (
    RdfModelGraphs,
    _DefinitionKey,
    _Index,
    candidate_pin,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.interchange import ProjectionDisclosure
    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
    from domain_kernel.modeling.domain.snapshots import Candidate
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.iri import Iri


@final
class RdfGraphMapper:
    """Map exact model snapshots and dependencies to portable RDF graph roles."""

    @staticmethod
    def from_bundle(
        *,
        bundle: DomainModelBundle,
        archives: Sequence[DomainModelBundle],
        base: Iri,
        disclosure: ProjectionDisclosure | None = None,
    ) -> RdfModelGraphs:
        """Map all graph roles for one release using the exact materialized closure."""
        definitions: dict[_DefinitionKey, Definition] = {
            (archive.model_version, definition.id): definition
            for archive in archives
            for definition in archive.content.definitions
        }
        return RdfGraphBuilder(
            index=_Index(base=base, definitions=definitions), source=bundle, disclosure=disclosure
        ).map()

    @staticmethod
    def from_candidate(
        *,
        candidate: Candidate,
        archives: Sequence[DomainModelBundle],
        base: Iri,
    ) -> RdfModelGraphs:
        """Use the shared mapping for an unpublished candidate and exact dependencies."""
        root = candidate_pin(candidate=candidate)
        definitions: dict[_DefinitionKey, Definition] = {
            (root, definition.id): definition for definition in candidate.content.definitions
        }
        definitions.update(
            {
                (archive.model_version, definition.id): definition
                for archive in archives
                for definition in archive.content.definitions
            }
        )
        return RdfGraphBuilder(
            index=_Index(base=base, definitions=definitions), source=candidate
        ).map()
