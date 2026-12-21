"""Verify exact releases, analyze shared RDF coverage and render every graph role."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, final, override
from urllib.parse import quote

from domain_kernel.bundles import require_valid_bundle
from domain_kernel.modeling.application.contracts.export_payload import ExportPayload
from domain_kernel.modeling.application.errors.missing_dependency_error import (
    MissingDependencyError,
)
from domain_kernel.modeling.application.interchange import SemanticProjector
from domain_kernel.modeling.application.shacl_shapes import compile_shacl
from domain_kernel.modeling.domain.dependencies import dependency_closure
from domain_kernel.modeling.domain.errors.projection_blocked_error import ProjectionBlockedError
from domain_kernel.modeling.domain.interchange import (
    RDF_MAPPING,
    RDF_VOCABULARY,
    MappingDescriptor,
    ProjectionAvailability,
    ProjectionDisclosure,
    ProjectionRemedy,
    RdfDocument,
    RdfProjection,
    RdfProjectionFormat,
    SemanticOntologyDependency,
    ValidationGraphs,
)
from domain_kernel.modeling.domain.mappers.rdf_graph_mapper import RdfGraphMapper
from domain_kernel.modeling.domain.projection_analysis import make_assessment
from domain_kernel.modeling.domain.projection_scope import assess_selection, portable_metadata, wire
from domain_kernel.modeling.domain.rdf_analysis import rdf_findings
from domain_kernel.modeling.domain.rdf_graphs import (
    RdfModelGraphs,
    candidate_pin,
    graph_iri,
    model_iri,
)
from domain_kernel.modeling.domain.schema_selection import SelectedDefinition
from domain_kernel.modeling.domain.snapshot_integrity import candidate_digest
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.enums.semantic_graph_role import RdfGraphRole
from domain_kernel.shared.domain.errors.invalid_ontology_error import InvalidOntologyError
from domain_kernel.shared.domain.policies.shape_ontology_policy import ShapeOntologyPolicy
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.ontology_limits import OntologyLimits
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.semantic_artifact_metadata import (
    SemanticArtifactMetadata,
)
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.errors.unsupported_capability_error import (
    UnsupportedCapabilityError,
)
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation

if TYPE_CHECKING:
    from collections.abc import Callable

    from domain_kernel.modeling.application.ontology import RdfRenderer
    from domain_kernel.modeling.domain.interchange import ProjectionAssessment
    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
    from domain_kernel.modeling.domain.snapshots import Candidate
    from domain_kernel.reference_packs.api.packs import ReferencePack


_LIMITATIONS = (
    "Published definitions and asserted axioms describe meanings and projected shapes.",
    "Instance shapes require separately populated business data.",
    "Processes, decisions and textual rules remain descriptive.",
    "Use the complete bundle for SDK interchange and exact review history.",
)


@dataclass(frozen=True, kw_only=True)
class _Analysis:
    assessment: ProjectionAssessment
    archives: tuple[DomainModelBundle, ...] = ()
    adapter: RdfRenderer | None = None
    graph_sets: tuple[tuple[DomainModelBundle, RdfModelGraphs], ...] = ()


def _unavailable(
    *,
    bundle: DomainModelBundle,
    request: RdfProjectionFormat,
    availability: ProjectionAvailability,
    remedy: ProjectionRemedy,
    message: str,
) -> _Analysis:
    return _Analysis(
        assessment=make_assessment(
            model=bundle.model_version,
            request=request,
            availability=availability,
            issues=(Issue(code=availability.value, path=("mapping",), message=message),),
            remedies=(remedy,),
        )
    )


def _mapping(*, adapter: RdfRenderer) -> MappingDescriptor:
    return MappingDescriptor(
        id=RDF_MAPPING,
        vocabulary_iri=RDF_VOCABULARY,
        supported_capabilities=("formal-assertions", "model-provenance", "shacl-core-subset"),
        adapter_versions=((adapter.capabilities.adapter_id, adapter.capabilities.adapter_version),),
    )


def _archive_roles(
    *,
    archive: DomainModelBundle,
    archives: tuple[DomainModelBundle, ...],
    base: Iri,
    disclosure: ProjectionDisclosure,
) -> tuple[RdfModelGraphs, tuple[Issue, ...]]:
    graph_set = RdfGraphMapper.from_bundle(
        bundle=archive, archives=archives, base=base, disclosure=disclosure
    )
    intrinsic = dict(graph_set.documents)
    shapes = compile_shacl(
        definitions=archive.content.definitions,
        base=model_iri(base=base, model=archive.model_version),
        graphs=graph_set,
    )
    intrinsic[RdfGraphRole.MODEL_SHAPES] = (
        *intrinsic[RdfGraphRole.MODEL_SHAPES],
        *shapes.model,
    )
    intrinsic[RdfGraphRole.INSTANCE_SHAPES] = (
        *intrinsic[RdfGraphRole.INSTANCE_SHAPES],
        *shapes.instance,
    )
    return replace(graph_set, documents=tuple(intrinsic.items())), (
        *graph_set.issues,
        *shapes.issues,
    )


@final
class RdfProjectionService(SemanticProjector):
    """Use one graph analysis for read-only assessment and portable rendering."""

    def __init__(self, *, renderer: Callable[[], RdfRenderer]) -> None:
        """Delay optional runtime checks until a supported mapping is selected."""
        self._renderer = renderer

    def _analyze(self, *, bundle: DomainModelBundle, request: RdfProjectionFormat) -> _Analysis:
        require_valid_bundle(bundle=bundle)
        RuntimeTypeValidation.require_exact(
            value=request, expected=RdfProjectionFormat, field="RDF projection request"
        )
        if request.mapping != RDF_MAPPING:
            return _unavailable(
                bundle=bundle,
                request=request,
                availability=ProjectionAvailability.UNSUPPORTED_MAPPING,
                remedy=ProjectionRemedy.SELECT_SUPPORTED_MAPPING,
                message="Select dk-rdf/1.0 for this RDF projection.",
            )
        try:
            adapter = self._renderer()
        except MissingDependencyError:
            return _unavailable(
                bundle=bundle,
                request=request,
                availability=ProjectionAvailability.MISSING_DEPENDENCY,
                remedy=ProjectionRemedy.INSTALL_OPTIONAL_DEPENDENCY,
                message="Install the SDK's ontology extra.",
            )
        archives = (
            bundle,
            *dependency_closure(
                scope=bundle.scope,
                bundles=bundle.publication.candidate.dependency_bundles,
            ),
        )
        mapped = tuple(
            (
                archive,
                *_archive_roles(
                    archive=archive,
                    archives=archives,
                    base=request.base_iri,
                    disclosure=request.disclosure if archive is bundle else ProjectionDisclosure(),
                ),
            )
            for archive in archives
        )
        return _Analysis(
            assessment=assess_selection(
                bundle=bundle,
                archives=archives,
                selected=tuple(
                    SelectedDefinition(
                        pin=PinnedDefinitionReference(
                            model=archive.model_version,
                            definition_id=item.id,
                            definition_revision=item.revision,
                        ),
                        definition=item,
                    )
                    for archive in archives
                    for item in archive.content.definitions
                ),
                request=request,
                mapping=_mapping(adapter=adapter),
                findings=rdf_findings(bundles=archives),
                issues=tuple(issue for _, _, issues in mapped for issue in issues),
            ),
            archives=archives,
            adapter=adapter,
            graph_sets=tuple((archive, graphs) for archive, graphs, _ in mapped),
        )

    @override
    def validation_graphs(
        self,
        *,
        candidate: Candidate,
        reference_pack: ReferencePack | None,
        mapping_version: str,
    ) -> ValidationGraphs:
        if mapping_version != RDF_MAPPING.value:
            raise UnsupportedCapabilityError(message="Select dk-rdf/1.0 for candidate validation.")
        if candidate.content_hash != candidate_digest(
            candidate=candidate
        ) or candidate.reference_pack != (None if reference_pack is None else reference_pack.pin):
            raise StaleStateError(message="Use the exact candidate and selected reference pack.")
        base = Iri(
            value=(
                "https://domain-kernel.invalid/validation/"
                + quote(candidate.content_hash.value, safe="")
                + "/"
            )
        )
        archives = dependency_closure(scope=candidate.scope, bundles=candidate.dependency_bundles)
        intrinsic = RdfGraphMapper.from_candidate(candidate=candidate, archives=archives, base=base)
        roles = dict(intrinsic.documents)
        embedded = [
            dict(RdfGraphMapper.from_bundle(bundle=archive, archives=archives, base=base).documents)
            for archive in archives
        ]
        for role in (RdfGraphRole.MODEL_METADATA, RdfGraphRole.INSTANCE_SHAPES):
            roles[role] = tuple(
                dict.fromkeys(
                    (*roles[role], *(row for graph in embedded for row in graph[role])),
                )
            )
        authored = compile_shacl(
            definitions=candidate.content.definitions,
            base=base,
            graphs=replace(intrinsic, documents=tuple(roles.items())),
        )
        return ValidationGraphs(
            candidate=candidate_pin(candidate=candidate),
            mapping=_mapping(adapter=self._renderer()),
            model_metadata=roles[RdfGraphRole.MODEL_METADATA],
            model_shapes=(*roles[RdfGraphRole.MODEL_SHAPES], *authored.model),
            instance_shapes=(*roles[RdfGraphRole.INSTANCE_SHAPES], *authored.instance),
            locations=(*intrinsic.locations, *authored.locations),
            issues=(*intrinsic.issues, *authored.issues),
            asserted_ontologies=(
                roles[RdfGraphRole.ONTOLOGY],
                *(graph[RdfGraphRole.ONTOLOGY] for graph in embedded),
            ),
            adopted_ontologies=ShapeOntologyPolicy.adopted_ontologies(
                bodies=(
                    definition.body
                    for snapshot in (
                        candidate,
                        *(archive.publication.candidate for archive in archives),
                    )
                    for definition in snapshot.content.definitions
                )
            ),
        )

    @override
    def assess(
        self,
        *,
        bundle: DomainModelBundle,
        request: RdfProjectionFormat,
    ) -> ProjectionAssessment:
        """Assess the exact full closure before selecting any role."""
        return self._analyze(bundle=bundle, request=request).assessment

    @override
    def project(
        self,
        *,
        bundle: DomainModelBundle,
        request: RdfProjectionFormat,
    ) -> RdfProjection:
        """Render all four roles for every verified source release."""
        result = self._analyze(bundle=bundle, request=request)
        if not result.assessment.exportable:
            raise ProjectionBlockedError(assessment=result.assessment)
        adapter, mapping = result.adapter, result.assessment.mapping
        if adapter is None or mapping is None:
            raise ValueError("Select one available RDF mapping and renderer")
        base = request.base_iri
        graph_sets = result.graph_sets
        rows = tuple(
            (archive, role, graph)
            for archive, graphs in graph_sets
            for role, graph in graphs.documents
        )
        try:
            payloads = adapter.render(
                statements=tuple(graph for _, _, graph in rows),
                syntax=request.syntax,
                limits=OntologyLimits(),
            )
        except (InvalidOntologyError, ResourceLimitError, MissingDependencyError):
            failed = _unavailable(
                bundle=bundle,
                request=request,
                availability=ProjectionAvailability.FAILED,
                remedy=ProjectionRemedy.INSPECT_DIAGNOSTICS,
                message="Use the complete bundle or a projection within the RDF renderer's limits.",
            )
            raise ProjectionBlockedError(assessment=failed.assessment) from None
        documents = tuple(
            RdfDocument(
                model=archive.model_version,
                role=role,
                graph_iri=graph_iri(base=base, model=archive.model_version, role=role),
                syntax=request.syntax,
                payload=payload,
                content_hash=Hashing.hash_bytes(content=payload),
            )
            for (archive, role, _), payload in zip(rows, payloads, strict=True)
        )
        adopted = {
            archive.model_version: ShapeOntologyPolicy.adopted_ontologies(
                bodies=(item.body for item in archive.content.definitions)
            )
            for archive in result.archives
        }
        original_resources = tuple(
            dict.fromkeys(
                (
                    *(value for values in adopted.values() for value in values),
                    *(
                        closure
                        for archive in result.archives
                        if archive.publication.reference_pack is not None
                        for closure in archive.publication.reference_pack.ontologies
                    ),
                )
            )
        )
        dependencies = tuple(
            SemanticOntologyDependency(model=model, ontology=value.pin)
            for model, values in adopted.items()
            for value in values
        )
        manifest = CanonicalJson.encode(
            value=portable_metadata(
                result.assessment,
                details={
                    "version": "dk-rdf-manifest/1",
                    "documents": [
                        {
                            "model": wire(doc.model),
                            "role": doc.role.value,
                            "syntax": doc.syntax.value,
                            "graph_iri": doc.graph_iri.value,
                            "filename": doc.suggested_filename,
                            "media_type": doc.media_type,
                            "content_hash": doc.content_hash.value,
                        }
                        for doc in documents
                    ],
                    "required_companions": [doc.content_hash.value for doc in documents],
                    "ontology_pins": [
                        {"model": wire(dep.model), "pin": wire(dep.ontology)}
                        for dep in dependencies
                    ],
                },
            )
        )
        return RdfProjection(
            assessment=result.assessment,
            manifest=manifest,
            model=bundle.model_version,
            base_iri=base,
            mapping=mapping,
            documents=documents,
            identities=tuple(
                identity for _, graphs in graph_sets for identity in graphs.identities
            ),
            dependencies=tuple(archive.model_version for archive in result.archives[1:]),
            issues=result.assessment.issues,
            limitations=_LIMITATIONS,
            consumer_obligations=result.assessment.consumer_obligations,
            ontologies=original_resources,
            ontology_dependencies=dependencies,
        )


def rdf_payload(
    *,
    projector: SemanticProjector,
    bundle: DomainModelBundle,
    request: RdfProjectionFormat,
    role: RdfGraphRole,
) -> ExportPayload:
    """Select the root document only after full semantic analysis and rendering."""
    projection = projector.project(bundle=bundle, request=request)
    document = projection.get_document(role=role)
    ontology_pins = tuple(dict.fromkeys(item.ontology for item in projection.ontology_dependencies))
    return ExportPayload(
        media_type=document.media_type,
        content_hash=document.content_hash,
        chunks=(document.payload,),
        projection_limits=projection.limitations,
        semantic=SemanticArtifactMetadata(
            assessment_hash=projection.assessment.content_hash,
            manifest=projection.manifest,
            model=bundle.model_version,
            graph_iri=document.graph_iri,
            role=role,
            mapping_version=projection.mapping.id.value,
            ontology_dependencies=ontology_pins,
        ),
        consumer_obligations=projection.consumer_obligations,
    )
