"""Provide RDF graph primitives and versioned resource identities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, final
from urllib.parse import quote

from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.interchange import RDF_VOCABULARY, IdentityBinding
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.enums.label_role import LabelRole
from domain_kernel.shared.domain.policies.rdf_order_policy import RdfOrderPolicy
from domain_kernel.shared.domain.value_objects.blank_node import BlankNode
from domain_kernel.shared.domain.value_objects.candidate_pin import CandidatePin
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.ontology_statement import OntologyStatement
from domain_kernel.shared.domain.value_objects.ontology_term_reference import OntologyTermReference
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.rdf_literal import RdfLiteral
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from domain_kernel.modeling.domain.snapshots import Candidate
    from domain_kernel.shared.diagnostics.issue import Issue
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.enums.semantic_graph_role import SemanticGraphRole
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.types.semantic_term import SemanticTerm
    from domain_kernel.shared.domain.types.snapshot_reference import SnapshotReference
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion

DK = RDF_VOCABULARY.value
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
XSD = "http://www.w3.org/2001/XMLSchema#"
SH = "http://www.w3.org/ns/shacl#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
PROV = "http://www.w3.org/ns/prov#"
_UNSPECIFIED = Iri(value=f"{DK}Unspecified")


def _append(*, owner: Iri, segments: tuple[str, ...]) -> Iri:
    parts = (
        part.replace(".", "%2E") if part in (".", "..") else quote(part, safe="")
        for part in segments
    )
    return Iri(value=f"{owner.value.rstrip('/')}/" + "/".join(parts))


def model_iri(*, base: Iri, model: SnapshotReference) -> Iri:
    """Derive a stable model resource from opaque scope IDs only."""
    if isinstance(model, CandidatePin):
        return base
    location = _append(
        owner=base,
        segments=(
            "projects",
            model.scope.project_id.value,
            "models",
            model.scope.model_id.value,
        ),
    )
    return Iri(value=location.value + "/")


def definition_iri(*, base: Iri, identity: PinnedDefinitionReference) -> Iri:
    """Derive a stable term whose IRI does not contain a version or display label."""
    return _definition_resource(base=base, model=identity.model, identity=identity.definition_id)


def _definition_resource(
    *,
    base: Iri,
    model: SnapshotReference,
    identity: DefinitionId,
) -> Iri:
    return _append(
        owner=model_iri(base=base, model=model),
        segments=("definitions", identity.value),
    )


def graph_iri(*, base: Iri, model: ModelVersion, role: SemanticGraphRole) -> Iri:
    """Bind an exact published snapshot and graph role."""
    return _append(
        owner=model_iri(base=base, model=model), segments=("versions", model.version, role.value)
    )


def owner_pin(*, model: ModelVersion, definition: Definition) -> PinnedDefinitionReference:
    """Pin one member of the exact active graph."""
    return PinnedDefinitionReference(
        model=model,
        definition_id=definition.id,
        definition_revision=definition.revision,
    )


def _lit(*, value: str | int | bool, language: str | None = None) -> RdfLiteral:
    if isinstance(value, bool):
        return RdfLiteral(value="true" if value else "false", datatype=Iri(value=f"{XSD}boolean"))
    if isinstance(value, int):
        return RdfLiteral(value=str(value), datatype=Iri(value=f"{XSD}integer"))
    return RdfLiteral(value=value, language=language)


def _wire(*, value: object) -> RdfLiteral:
    return _lit(
        value=CanonicalJson.encode(value=RecordCodec.to_value(value=value, utc_times=True)).decode(
            "utf-8"
        )
    )


type _Resource = Iri | BlankNode
type _Value = Iri | BlankNode | RdfLiteral


@final
class _Graph:
    def __init__(self) -> None:
        self._triples: set[OntologyStatement] = set()

    def add(self, *, subject: _Resource, predicate: str, target: _Value) -> None:
        self._triples.add(
            OntologyStatement(subject=subject, predicate=Iri(value=predicate), object=target)
        )

    def edge(self, *, subject: _Resource, predicate: str, target: str) -> None:
        self.add(subject=subject, predicate=predicate, target=Iri(value=target))

    def text(
        self,
        *,
        subject: _Resource,
        predicate: str,
        value: str | int | bool,
        language: str | None = None,
    ) -> None:
        self.add(subject=subject, predicate=predicate, target=_lit(value=value, language=language))

    def kind(self, *, subject: _Resource, category: str) -> None:
        self.edge(subject=subject, predicate=f"{RDF}type", target=category)

    def freeze(self) -> tuple[OntologyStatement, ...]:
        return tuple(
            sorted(self._triples, key=lambda item: RdfOrderPolicy.statement_key(statement=item))
        )

    def sequence(self, *, owner: Iri, values: Sequence[_Value]) -> _Resource:
        nil = Iri(value=f"{RDF}nil")
        if not values:
            return nil
        prefix = Hashing.hash_json(value=owner.value).value.removeprefix("sha256:")
        nodes = tuple(BlankNode(id=f"list{prefix}_{index}") for index in range(len(values)))
        for node, value, following in zip(nodes, values, (*nodes[1:], nil), strict=True):
            self.add(subject=node, predicate=f"{RDF}first", target=value)
            self.add(subject=node, predicate=f"{RDF}rest", target=following)
        return nodes[0]


@dataclass(frozen=True, kw_only=True)
class RdfModelGraphs:
    """Pure mapping result for one exact release and its scoped graph names."""

    documents: Sequence[tuple[SemanticGraphRole, Sequence[OntologyStatement]]]
    identities: Sequence[IdentityBinding]
    locations: Sequence[tuple[Iri, tuple[str | int, ...]]]
    issues: tuple[Issue, ...] = ()


type _DefinitionKey = tuple[SnapshotReference, DefinitionId]


@final
class _Index:
    def __init__(self, *, base: Iri, definitions: Mapping[_DefinitionKey, Definition]) -> None:
        self.base = base
        self.definitions = definitions

    def resolve(self, *, owner: SnapshotReference, target: DefinitionReference) -> _DefinitionKey:
        if isinstance(target, DefinitionId):
            return owner, target
        if isinstance(target, PinnedDefinitionReference):
            key = (target.model, target.definition_id)
            if (
                key in self.definitions
                and self.definitions[key].revision == target.definition_revision
            ):
                return key
        raise ValueError("Resolve an exact active reference before RDF projection")

    def iri(self, *, owner: SnapshotReference, target: DefinitionReference) -> Iri:
        model, identity = self.resolve(owner=owner, target=target)
        return _definition_resource(base=self.base, model=model, identity=identity)

    def semantic(self, *, owner: SnapshotReference, target: SemanticTerm) -> Iri:
        if isinstance(target, OntologyTermReference):
            return target.term_iri
        resource = self.iri(owner=owner, target=target.definition)
        return (
            _append(owner=resource, segments=tuple(target.local_path))
            if target.local_path
            else resource
        )


def _labels(*, graph: _Graph, resource: Iri, definition: Definition) -> None:
    graph.text(subject=resource, predicate=f"{RDFS}label", value=definition.display_name)
    graph.text(subject=resource, predicate=f"{RDFS}comment", value=definition.meaning)
    for alias in definition.aliases:
        graph.text(subject=resource, predicate=f"{SKOS}altLabel", value=alias)
    predicates = {
        LabelRole.PREFERRED: "prefLabel",
        LabelRole.ALTERNATIVE: "altLabel",
        LabelRole.HIDDEN: "hiddenLabel",
    }
    for entry in definition.terminology.labels:
        graph.text(
            subject=resource,
            predicate=f"{SKOS}{predicates[entry.role]}",
            value=entry.text.value,
            language=entry.language.value,
        )
    for description in definition.terminology.descriptions:
        graph.text(
            subject=resource,
            predicate=f"{SKOS}definition",
            value=description.text.value,
            language=description.language.value,
        )


def candidate_pin(*, candidate: Candidate) -> CandidatePin:
    """Identify one exact unpublished validation input."""
    return CandidatePin(
        scope=candidate.scope, candidate_id=candidate.id, content_hash=candidate.content_hash
    )


__all__ = [
    "_UNSPECIFIED",
    "_DefinitionKey",
    "_Graph",
    "_Index",
    "_Resource",
    "_Value",
    "_append",
    "_definition_resource",
    "_labels",
    "_lit",
    "_wire",
]
