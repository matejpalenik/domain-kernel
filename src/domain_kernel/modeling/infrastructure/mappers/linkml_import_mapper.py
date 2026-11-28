"""Map a verified LinkML schema closure to a proposed SDK model change."""

from __future__ import annotations

from typing import TYPE_CHECKING, final
from uuid import uuid4

from domain_kernel.modeling.domain.linkml import SchemaImportResult
from domain_kernel.modeling.infrastructure.linkml_import import LinkmlDefinitionBuilder
from domain_kernel.review.domain.identifiers.change_plan_id import ChangePlanId
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.interchange import MappingDescriptor
    from domain_kernel.modeling.domain.models import ModelInfo
    from domain_kernel.modeling.infrastructure.linkml_closure import SchemaClosure
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference


@final
class LinkmlImportMapper:
    """Map a verified LinkML schema closure to a proposed SDK model change."""

    @staticmethod
    def from_closure(
        *,
        closure: SchemaClosure,
        model_info: ModelInfo,
        reason: str,
        mapping: MappingDescriptor,
    ) -> SchemaImportResult:
        """Build a fresh plan with no access to the receiving workspace."""
        try:
            proposals = LinkmlDefinitionBuilder(closure=closure, reason=reason).operations()
            bodies: dict[DefinitionReference, DefinitionBody] = {
                item.definition_id: item.content.body for item in proposals
            }
            issues = ShapeGraphValidationPolicy.validate_body_graph(bodies=bodies)
        except (KeyError, ValueError, TypeError, RecursionError):
            return SchemaImportResult(
                plan=None,
                mapping=mapping,
                origins=(),
                issues=(
                    Issue(
                        code="unsupported_linkml_shape",
                        path=("schema",),
                        message="Check the supported declarations, bounds and SDK annotations.",
                    ),
                ),
            )
        if not proposals:
            issues = (
                Issue(
                    code="empty_linkml_schema",
                    path=("schema",),
                    message="Supply at least one supported shape declaration.",
                ),
            )
        origins = tuple(
            origin for proposal in proposals for origin in proposal.content.schema_origins
        )
        plan = (
            None
            if issues
            else ModelChangePlan(
                id=ChangePlanId(value=uuid4().hex),
                scope=model_info.scope,
                expected_workspace_revision=model_info.revision,
                reason=reason,
                bindings=(),
                operations=proposals,
            )
        )
        return SchemaImportResult(plan=plan, mapping=mapping, origins=origins, issues=issues)
