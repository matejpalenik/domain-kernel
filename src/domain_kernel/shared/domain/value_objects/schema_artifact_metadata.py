"""Identify the exact released schema selection and mapping."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation


@dataclass(frozen=True, kw_only=True)
class SchemaArtifactMetadata:
    """Identify the exact released schema selection and mapping."""

    model: ModelVersion
    document_iri: Iri
    mapping_version: str
    assessment_hash: ContentHash | None = None
    root: PinnedDefinitionReference | None = None

    def __post_init__(self) -> None:
        """Verify source and mapping identities."""
        RuntimeTypeValidation.require_exact(
            value=self.model, expected=ModelVersion, field="Schema source"
        )
        RuntimeTypeValidation.require_exact(
            value=self.document_iri, expected=Iri, field="Schema document IRI"
        )
        if self.assessment_hash is not None or self.mapping_version != "dk-json-schema/1.0":
            RuntimeTypeValidation.require_exact(
                value=self.assessment_hash, expected=ContentHash, field="Assessment hash"
            )
        TextValidation.require_text(value=self.mapping_version, field="Schema mapping")

        if self.root is not None:
            RuntimeTypeValidation.require_exact(
                value=self.root, expected=PinnedDefinitionReference, field="Schema root"
            )
            if self.root.model.scope.project_id != self.model.scope.project_id:
                raise ValueError("Select a schema root in the publication's project")
