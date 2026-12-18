"""Restrict a strategy to a closed projection of approved model context."""

from __future__ import annotations

from dataclasses import replace
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.reference_packs.domain.identifiers.reference_definition_id import (
    ReferenceDefinitionId,
)
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.value_objects.authored_content import AuthoredContent
from domain_kernel.shared.domain.value_objects.ontology_closure import OntologyClosure
from domain_kernel.shared.domain.value_objects.ontology_module_definition import (
    OntologyModuleDefinition,
)
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.context_definition import ContextDefinition
    from domain_kernel.discovery.domain.value_objects.discovery_context import DiscoveryContext
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


class ProposalContextPolicy:
    """Issue fresh aliases without revealing an authoritative local definition handle."""

    @staticmethod
    def project(*, scope: ProposalScope) -> DiscoveryContext:
        """Verify approved dependencies, then remap only the host model's local references."""
        context = scope.context
        refs = {item.reference: item.content.body for item in context.definitions}
        if len(refs) != len(context.definitions):
            raise ProposalContextPolicy._error()
        ProposalContextPolicy._dependencies(context=context)
        closures = tuple(
            RecordCodec.decode(content=RecordCodec.encode(value=c), expected=OntologyClosure)
            for c in context.ontologies
        )
        if ShapeGraphValidationPolicy.validate_body_graph(bodies=refs, ontologies=closures):
            raise ProposalContextPolicy._error()
        aliases: dict[DefinitionReference, DefinitionReference] = {}
        for item in context.definitions:
            ref = item.reference
            if type(item.revision) is not int or item.revision < 1 or item.content.schema_origins:
                raise ProposalContextPolicy._error()
            if (
                isinstance(item.content.body, OntologyModuleDefinition)
                and item.content.body.ontology not in closures
            ):
                raise ProposalContextPolicy._error()
            if isinstance(ref, DefinitionId):
                token = Hashing.hash_json(
                    value=("alias", scope.manifest.invocation_id.value, ref.value, item.revision)
                )
                aliases[ref] = DefinitionId(value=f"context:{token.value}")
            elif isinstance(ref, ReferenceDefinitionId) and context.reference_pack is None:
                raise ProposalContextPolicy._error()
        projected: list[ContextDefinition] = []
        for item in context.definitions:
            content = RecordCodec.decode(
                content=RecordCodec.encode(value=item.content), expected=AuthoredContent
            )
            if isinstance(item.reference, DefinitionId):
                content = replace(
                    content,
                    body=ShapeTraversalPolicy.remap_shape(body=content.body, replacements=aliases),
                )
            projected.append(
                replace(
                    item, reference=aliases.get(item.reference, item.reference), content=content
                )
            )
        return replace(context, definitions=tuple(projected), ontologies=closures)

    @staticmethod
    def _dependencies(*, context: DiscoveryContext) -> None:
        """Permit one exact version per model and no cycle between model dependencies."""
        versions: dict[ModelScope, ModelVersion] = {}
        definitions: set[tuple[ModelVersion, DefinitionId]] = set()
        graph: TopologicalSorter[ModelScope] = TopologicalSorter()
        for item in context.definitions:
            ref = item.reference
            if isinstance(ref, PinnedDefinitionReference):
                model = ref.model
                if (
                    (model, ref.definition_id) in definitions
                    or item.revision != ref.definition_revision
                    or versions.setdefault(model.scope, model) != model
                ):
                    raise ProposalContextPolicy._error()
                definitions.add((model, ref.definition_id))
                for edge in ShapeTraversalPolicy.shape_references(body=item.content.body):
                    target = edge.target
                    if isinstance(target, PinnedDefinitionReference):
                        graph.add(model.scope, target.model.scope)
        try:
            graph.prepare()
        except CycleError:
            raise ProposalContextPolicy._error() from None

    @staticmethod
    def _error() -> ProposalValidationError:
        """Reject ambiguous, unapproved or stale context before strategy entry."""
        return ProposalValidationError(
            issue=Issue(
                code="invalid_discovery_context",
                path=("context",),
                message="Supply a closed approved context with unique exact pins.",
            )
        )
