"""Run the same exact analysis for read-only JSON Schema preflight and delivery."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, final

from domain_kernel.bundles import require_valid_bundle
from domain_kernel.modeling.application.contracts.export_payload import ExportPayload
from domain_kernel.modeling.domain.errors.projection_blocked_error import ProjectionBlockedError
from domain_kernel.modeling.domain.interchange import (
    JSON_SCHEMA_MAPPING,
    JsonSchemaDocument,
    JsonSchemaProjection,
    ProjectionAvailability,
    ProjectionRemedy,
)
from domain_kernel.modeling.domain.json_schema import (
    MAPPING,
    json_findings,
)
from domain_kernel.modeling.domain.mappers.json_schema_mapper import JsonSchemaMapper
from domain_kernel.modeling.domain.projection_analysis import make_assessment
from domain_kernel.modeling.domain.projection_scope import assess_selection
from domain_kernel.modeling.domain.schema_selection import PublishedShapes
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.value_objects.schema_artifact_metadata import (
    SchemaArtifactMetadata,
)
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.interchange import (
        JsonSchemaProjectionFormat,
        ProjectionAssessment,
    )
    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle


@dataclass(frozen=True, kw_only=True)
class _Analysis:
    assessment: ProjectionAssessment
    payload: ExportPayload | None = None


@final
class JsonSchemaExporter:
    """Assess a selected root and deliver the schema from those same inputs."""

    def assess(
        self, *, bundle: DomainModelBundle, request: JsonSchemaProjectionFormat
    ) -> ProjectionAssessment:
        """Explain support and obligations without opening an artifact store."""
        return self._analyze(bundle=bundle, request=request).assessment

    def project(
        self, *, bundle: DomainModelBundle, request: JsonSchemaProjectionFormat
    ) -> JsonSchemaProjection:
        """Expose the exact document that managed delivery writes."""
        result = self._analyze(bundle=bundle, request=request)
        if result.payload is None or result.payload.schema is None:
            raise ProjectionBlockedError(assessment=result.assessment)
        return JsonSchemaProjection(
            assessment=result.assessment,
            schema=JsonSchemaDocument(
                document_iri=result.payload.schema.document_iri,
                payload=b"".join(result.payload.chunks),
            ),
        )

    def export(
        self, *, bundle: DomainModelBundle, request: JsonSchemaProjectionFormat
    ) -> ExportPayload:
        """Produce bytes only after running the same complete analysis."""
        result = self._analyze(bundle=bundle, request=request)
        if result.payload is None:
            raise ProjectionBlockedError(assessment=result.assessment)
        return result.payload

    def _analyze(
        self, *, bundle: DomainModelBundle, request: JsonSchemaProjectionFormat
    ) -> _Analysis:
        require_valid_bundle(bundle=bundle)
        index = PublishedShapes(bundle=bundle)
        root = index.root(request=request)
        normalized = replace(request, root=root.pin)
        try:
            selected = index.closure(roots=(root,), include_model_semantics=True)
            report = assess_selection(
                bundle=bundle,
                archives=index.archives,
                selected=selected,
                request=normalized,
                mapping=MAPPING,
                findings=json_findings(selected=selected),
            )
            if not report.exportable:
                return _Analysis(assessment=report)
            content = CanonicalJson.encode(
                value=JsonSchemaMapper.from_shapes(
                    index=index,
                    root=root,
                    selected=selected,
                    base=request.base_iri,
                    report=report,
                )
            )
        except (ValueError, TypeError, ResourceLimitError, RecursionError):
            return _Analysis(
                assessment=make_assessment(
                    model=bundle.model_version,
                    request=normalized,
                    availability=ProjectionAvailability.FAILED,
                    mapping=MAPPING,
                    issues=(
                        Issue(
                            code="schema_analysis_failed",
                            path=("root",),
                            message="Inspect the selected shape or choose a smaller projection.",
                        ),
                    ),
                    remedies=(ProjectionRemedy.INSPECT_DIAGNOSTICS,),
                )
            )
        return _Analysis(
            assessment=report,
            payload=ExportPayload(
                media_type="application/schema+json",
                content_hash=Hashing.hash_bytes(content=content),
                chunks=(content,),
                consumer_obligations=report.consumer_obligations,
                schema=SchemaArtifactMetadata(
                    assessment_hash=report.content_hash,
                    model=bundle.model_version,
                    document_iri=JsonSchemaMapper.schema_iri(base=request.base_iri, owner=root.pin),
                    mapping_version=JSON_SCHEMA_MAPPING.value,
                    root=root.pin,
                ),
            ),
        )
