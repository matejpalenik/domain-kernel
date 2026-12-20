"""Copy a published graph with fresh local identities and direct lineage."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING
from uuid import uuid4

from domain_kernel.modeling.domain.enums.definition_origin import DefinitionOrigin
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.shared.domain.policies.local_parts_policy import LocalPartsPolicy

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


def copy_active_definitions(
    *,
    source: DomainModelBundle,
    scope: ModelScope,
) -> tuple[Definition, ...]:
    """Keep published semantics and set independent model ownership."""
    remapping: dict[DefinitionReference, DefinitionReference] = {}
    copied_ids: dict[DefinitionId, DefinitionId] = {}
    for item in source.content.definitions:
        copied_ids[item.id] = DefinitionId(value=uuid4().hex)
        remapping[item.id] = copied_ids[item.id]
    bodies = LocalPartsPolicy.copy_shape_bodies(
        bodies={item.id: item.body for item in source.content.definitions},
        replacements=remapping,
    )
    return tuple(
        replace(
            item,
            id=copied_ids[item.id],
            scope=scope,
            revision=1,
            origin=DefinitionOrigin.BASELINE,
            decision_ids=(),
            support=None,
            rationale=None,
            baseline_definition_id=item.id,
            replacement_ids=(),
            body=bodies[item.id],
        )
        for item in source.content.definitions
    )
