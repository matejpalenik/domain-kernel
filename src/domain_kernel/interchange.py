"""Standalone projections of exact published bundles."""

from __future__ import annotations

from typing import TYPE_CHECKING, assert_never, final

from domain_kernel.modeling.application.json_schema_projection import JsonSchemaExporter
from domain_kernel.modeling.application.linkml_projection import (
    LinkmlProjectionService,
)
from domain_kernel.modeling.application.ontology_validation import ReasoningValidation
from domain_kernel.modeling.application.rdf_projection import RdfProjectionService
from domain_kernel.modeling.domain.interchange import (
    LINKML_MAPPING,
    RDF_MAPPING,
    JsonSchemaProjectionRequest,
    LinkmlProjectionRequest,
    LinkmlSyntax,
    RdfProjectionRequest,
    RdfSyntax,
    require_projection_request,
)
from domain_kernel.reconciliation.domain.identifiers.mapping_id import MappingId

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.application.interchange import SemanticProjector
    from domain_kernel.modeling.application.ontology import OntologyReasoner, RdfRenderer
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.modeling.domain.interchange import (
        ProjectionAssessment,
        ProjectionRequest,
        SemanticProjection,
    )
    from domain_kernel.modeling.domain.linkml import (
        LinkmlProjection,
        SchemaDocument,
        SchemaImportResult,
    )
    from domain_kernel.modeling.domain.models import ModelInfo
    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
    from domain_kernel.modeling.domain.semantics import ReasoningRequest
    from domain_kernel.shared.domain.value_objects.iri import Iri
    from domain_kernel.shared.domain.value_objects.ontology_limits import OntologyLimits


def _renderer() -> RdfRenderer:
    from domain_kernel.modeling.infrastructure.rdflib_adapter import RdfLibAdapter  # noqa: PLC0415 - lazy composition

    return RdfLibAdapter()


def _linkml() -> LinkmlProjectionService:
    from domain_kernel.modeling.infrastructure.linkml_adapter import NativeLinkmlAdapter  # noqa: PLC0415 - lazy composition

    return LinkmlProjectionService(adapter=NativeLinkmlAdapter())


def rdf_projector() -> SemanticProjector:
    """Compose the same lazy renderer for assessment, validation and delivery."""
    return RdfProjectionService(renderer=_renderer)


@final
class ReasoningModelValidator(ReasoningValidation):
    """Require a consistent asserted ontology and optionally satisfiable named classes."""

    def __init__(
        self,
        *,
        projector: SemanticProjector,
        reasoner: OntologyReasoner,
        request: ReasoningRequest,
        limits: OntologyLimits | None = None,
    ) -> None:
        """Bind lazy graph rendering to the provided semantic capabilities."""
        super().__init__(
            renderer=_renderer,
            projector=projector,
            reasoner=reasoner,
            request=request,
            limits=limits,
        )


def assess_projection(
    *,
    bundle: DomainModelBundle,
    request: ProjectionRequest,
) -> ProjectionAssessment:
    """Explain mapping requirements for the exact requested projection."""
    require_projection_request(request=request)
    match request:
        case JsonSchemaProjectionRequest():
            return JsonSchemaExporter().assess(bundle=bundle, request=request)
        case RdfProjectionRequest():
            return rdf_projector().assess(bundle=bundle, request=request)
        case LinkmlProjectionRequest():
            return _linkml().assess(bundle=bundle, request=request)
        case _:
            assert_never(request)


def project_semantics(
    *,
    bundle: DomainModelBundle,
    base_iri: Iri,
    syntax: RdfSyntax = RdfSyntax.TURTLE,
    mapping_version: str = RDF_MAPPING.value,
) -> SemanticProjection:
    """Project the exact published graph closure into separate RDF graph roles."""
    return rdf_projector().project(
        bundle=bundle,
        request=RdfProjectionRequest(
            base_iri=base_iri, syntax=syntax, mapping=MappingId(value=mapping_version)
        ),
    )


def project_linkml(
    *,
    bundle: DomainModelBundle,
    base_iri: Iri,
    definition_ids: Sequence[DefinitionId] | None = None,
    syntax: LinkmlSyntax = LinkmlSyntax.YAML,
    mapping_version: str = LINKML_MAPPING.value,
) -> LinkmlProjection:
    """Map the exact published selection to a portable standalone LinkML document."""
    return _linkml().project(
        bundle=bundle,
        base_iri=base_iri,
        definition_ids=definition_ids,
        syntax=syntax,
        mapping_version=mapping_version,
    )


def load_linkml(  # noqa: PLR0913 - Keep supplied dependencies and inspected target explicit.
    *,
    document: SchemaDocument,
    model_info: ModelInfo,
    reason: str,
    dependencies: Sequence[SchemaDocument] = (),
    mapping_version: str = LINKML_MAPPING.value,
    max_bytes: int = 64 * 1024 * 1024,
) -> SchemaImportResult:
    """Build a review plan from supplied schema bytes without reading the workspace."""
    return _linkml().load(
        document=document,
        dependencies=dependencies,
        model_info=model_info,
        reason=reason,
        mapping_version=mapping_version,
        max_bytes=max_bytes,
    )
