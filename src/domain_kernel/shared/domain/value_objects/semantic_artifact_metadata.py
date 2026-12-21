"""Identify a projected graph and the exact dependencies used to render it."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from domain_kernel.shared.domain.enums.semantic_graph_role import RdfGraphRole
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.domain.value_objects.ontology_closure_pin import OntologyClosurePin
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, kw_only=True)
class SemanticArtifactMetadata:
    """Identify a projected graph and the exact dependencies used to render it."""

    model: ModelVersion
    graph_iri: Iri
    role: RdfGraphRole
    mapping_version: str
    assessment_hash: ContentHash | None = None
    manifest: bytes | None = field(default=None, repr=False)
    ontology_dependencies: Sequence[OntologyClosurePin] = ()

    def __post_init__(self) -> None:
        """Validate graph scope and detach imported closure pins."""
        RuntimeTypeValidation.require_exact(
            value=self.model, expected=ModelVersion, field="Source version"
        )
        RuntimeTypeValidation.require_exact(value=self.graph_iri, expected=Iri, field="Graph IRI")
        RuntimeTypeValidation.require_exact(
            value=self.role, expected=RdfGraphRole, field="Graph role"
        )
        if self.assessment_hash is None and self.manifest is None:
            if self.mapping_version != "dk-rdf/1.0":
                raise ValueError("Only historical RDF receipts can omit the assessment")
        else:
            RuntimeTypeValidation.require_exact(
                value=self.assessment_hash, expected=ContentHash, field="Assessment hash"
            )
            RuntimeTypeValidation.require_exact(
                value=self.manifest, expected=bytes, field="RDF manifest"
            )
            if not self.manifest:
                raise ValueError("Include the required RDF manifest")
        TextValidation.require_text(value=self.mapping_version, field="Mapping version")

        object.__setattr__(
            self,
            "ontology_dependencies",
            SequenceValidation.snapshot_sequence(
                items=self.ontology_dependencies,
                item_type=OntologyClosurePin,
                field="Ontology dependencies",
            ),
        )

    @property
    def manifest_hash(self) -> ContentHash:
        """Bind the required companion to its exact portable bytes."""
        if self.manifest is None:
            raise ValueError("This historical graph has no companion manifest")
        return Hashing.hash_bytes(content=self.manifest)

    @property
    def manifest_filename(self) -> str:
        """Locate the immutable companion in the graph's directory."""
        return f"rdf-{self.manifest_hash.value.removeprefix('sha256:')}.manifest.json"
