"""Map RDFLib terms and graphs to and from detached ontology statements."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from rdflib import BNode, Dataset, Graph, Literal, URIRef

from domain_kernel.shared.domain.errors.invalid_ontology_error import InvalidOntologyError
from domain_kernel.shared.domain.value_objects.blank_node import BlankNode
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.ontology_statement import OntologyStatement
from domain_kernel.shared.domain.value_objects.rdf_literal import RdfLiteral

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.infrastructure.rdf_messages import ShaclResult


_SH = "http://www.w3.org/ns/shacl#"


@final
class RdfLibStatementMapper:
    """Map RDFLib terms and graphs to and from detached ontology statements."""

    @staticmethod
    def resource_from_term(*, node: object) -> Iri | BlankNode:
        """Restore an RDF resource or blank node from the native term."""
        if isinstance(node, URIRef):
            return Iri(value=str(node))
        if isinstance(node, BNode):
            return BlankNode(id=str(node))
        raise InvalidOntologyError(message="Use RDF 1.1 resource and blank-node identifiers.")

    @staticmethod
    def object_from_term(*, node: object) -> Iri | BlankNode | RdfLiteral:
        """Preserve the native literal lexical form, datatype, and language."""
        if isinstance(node, Literal):
            return RdfLiteral(
                value=str(node),
                datatype=Iri(value=str(node.datatype))
                if node.datatype is not None and node.language is None
                else None,
                language=node.language,
            )
        return RdfLibStatementMapper.resource_from_term(node=node)

    @staticmethod
    def resource_to_term(*, node: Iri | BlankNode) -> URIRef | BNode:
        """Map a detached resource to the corresponding RDFLib node."""
        return URIRef(node.value) if isinstance(node, Iri) else BNode(node.id)

    @staticmethod
    def object_to_term(*, node: Iri | BlankNode | RdfLiteral) -> URIRef | BNode | Literal:
        """Create an RDFLib object without normalizing lexical forms."""
        if isinstance(node, RdfLiteral):
            datatype = URIRef(node.datatype.value) if node.datatype is not None else None
            return Literal(node.value, lang=node.language, datatype=datatype, normalize=False)
        return RdfLibStatementMapper.resource_to_term(node=node)

    @staticmethod
    def to_graph(*, rows: Sequence[OntologyStatement]) -> Graph:
        """Build a native RDFLib graph from one detached statement inventory."""
        graph = Graph()
        for assertion in rows:
            _ = graph.add(
                (
                    RdfLibStatementMapper.resource_to_term(node=assertion.subject),
                    URIRef(assertion.predicate.value),
                    RdfLibStatementMapper.object_to_term(node=assertion.object),
                )
            )
        return graph

    @staticmethod
    def shacl_results(
        *, result: tuple[object, object, object], code: str
    ) -> tuple[ShaclResult, ...]:
        """Map the stable locations in a controlled SHACL report."""
        match result:
            case (True, Graph(), _):
                return ()
            case (False, Graph() as report, _):
                pass
            case _:
                raise InvalidOntologyError(message="Use a well-formed controlled SHACL report.")
        rows: list[ShaclResult] = []
        for row in report.subjects(
            predicate=URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type"),
            object=URIRef(f"{_SH}ValidationResult"),
        ):
            locations: list[Iri | None] = []
            for name in ("focusNode", "sourceShape", "resultPath"):
                value = report.value(subject=row, predicate=URIRef(f"{_SH}{name}"))
                locations.append(Iri(value=str(value)) if isinstance(value, URIRef) else None)
            rows.append((code, locations[0], locations[1], locations[2]))
        return tuple(rows) or ((code, None, None, None),)

    @staticmethod
    def from_dataset(*, dataset: Dataset) -> tuple[OntologyStatement, ...]:
        """Restore statements and preserve named graphs, omitting the native default graph ID."""
        return tuple(
            OntologyStatement(
                subject=RdfLibStatementMapper.resource_from_term(node=subject),
                predicate=Iri(value=str(predicate)),
                object=RdfLibStatementMapper.object_from_term(node=obj),
                graph=None
                if graph is None or graph == dataset.default_graph.identifier
                else RdfLibStatementMapper.resource_from_term(node=graph),
            )
            for subject, predicate, obj, graph in dataset.quads((None, None, None, None))
        )
