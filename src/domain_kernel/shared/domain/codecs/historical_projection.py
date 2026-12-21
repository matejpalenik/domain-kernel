"""Reproduce the original WS-1 projection receipt for canonical byte checks."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from domain_kernel.shared.domain.codecs.record_projection import RecordProjection
from domain_kernel.shared.domain.enums.semantic_graph_role import RdfGraphRole
from domain_kernel.shared.domain.value_objects.collection_semantics_obligation import (
    CollectionSemanticsObligation,
)
from domain_kernel.shared.domain.value_objects.effective_interval_obligation import (
    EffectiveIntervalObligation,
)
from domain_kernel.shared.domain.value_objects.key_enforcement_obligation import (
    KeyEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.reference_target_obligation import (
    ReferenceTargetObligation,
)
from domain_kernel.shared.domain.value_objects.relationship_enforcement_obligation import (
    RelationshipEnforcementObligation,
)

if TYPE_CHECKING:
    from domain_kernel.shared.json_value import JsonValue


@final
class HistoricalProjection(RecordProjection):
    """Keep the original graph tag and unresolved duty shapes confined to old receipts."""

    @override
    def project(
        self, *, value: object, utc_times: bool, root_type: type[object] | None = None
    ) -> JsonValue:
        if isinstance(value, RdfGraphRole):
            return {"enum": "SemanticGraphRole", "value": value.value}
        if (
            isinstance(value, EffectiveIntervalObligation)
            or (isinstance(value, KeyEnforcementObligation) and value.attributes)
            or (isinstance(value, ReferenceTargetObligation) and value.target is not None)
            or (isinstance(value, RelationshipEnforcementObligation) and value.source is not None)
        ):
            raise ValueError("An unassessed receipt cannot contain assessed duties")
        if isinstance(value, CollectionSemanticsObligation):
            if value.required or value.minimum or value.maximum is not None:
                raise ValueError("An unassessed receipt cannot contain collection parameters")
            return {
                "record": "CollectionSemanticsObligation",
                "fields": {
                    "owner": self.project(value=value.owner, utc_times=utc_times),
                    "attribute": self.project(value=value.attribute, utc_times=utc_times),
                    "kind": value.kind,
                },
            }
        return super().project(value=value, root_type=root_type, utc_times=utc_times)
