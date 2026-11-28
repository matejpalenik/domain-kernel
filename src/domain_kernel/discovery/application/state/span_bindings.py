"""Discovery span bindings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.evidence import (
    schema_spans_policy as schema_spans,
)
from domain_kernel.discovery.application.schemas.compact.clarification import _Clarification
from domain_kernel.discovery.application.schemas.compact.concept import _Concept
from domain_kernel.discovery.application.schemas.compact.relationship import _Relationship
from domain_kernel.discovery.application.schemas.compact.span_concept import _SpanConcept
from domain_kernel.discovery.application.schemas.compact.span_relationship import _SpanRelationship
from domain_kernel.discovery.application.schemas.evidence.witness import Witness
from domain_kernel.discovery.application.value_objects.verified_spans import _VerifiedSpans

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.compact.binding_reason import _BindingReason
    from domain_kernel.discovery.application.schemas.compact.entry import _Entry
    from domain_kernel.discovery.application.schemas.compact.span_entry import _SpanEntry
    from domain_kernel.discovery.application.schemas.compact.span_graph import _SpanGraph
    from domain_kernel.discovery.application.value_objects.inventory import Inventory
    from domain_kernel.discovery.application.value_objects.span import Span


__all__ = ["_SpanBindings"]


@dataclass(kw_only=True)
class _SpanBindings:
    """Retain the raw pending rows and the grounded graph before endpoint admission."""

    bound: dict[str, _Entry]
    pending: dict[str, tuple[_SpanEntry, _BindingReason]]

    @classmethod
    def collect(
        cls, *, raw: _SpanGraph, inventory: Inventory, questions: set[str]
    ) -> _SpanBindings:
        """Resolve proposed witness references against the issued inventory."""
        batch = cls(bound={}, pending={})
        for row in raw.entries():
            result = _SpanBindings._bind_span(row=row, inventory=inventory, questions=questions)
            if isinstance(result, str):
                batch.pending[row.name] = (row, result)
            else:
                batch.bound[row.name] = result

        return batch

    def rejections(self, *, approved: set[str]) -> dict[str, dict[str, object]]:
        """Explain omitted rows whose evidence or endpoint bindings could not be admitted."""
        endpoints = approved | {
            row.name
            for row in self.bound.values()
            if isinstance(row, _Concept) and not isinstance(row, _Relationship)
        }
        return {
            **{
                name: {"reason": reason}
                for name, (_, reason) in self.pending.items()
                if name not in approved
            },
            **{
                row.name: {
                    "reason": "blocked_endpoint",
                    "missing_endpoints": sorted({row.source, row.target} - endpoints),
                }
                for row in self.bound.values()
                if isinstance(row, _Relationship) and not {row.source, row.target} <= endpoints
            },
        }

    @staticmethod
    def span_witness(*, span: Span, citation: int | None = None) -> Witness:
        """Turn an issued span into an exact quote for the selected passage number."""
        return Witness(citation=citation or span.passage, quote=span.quote)

    @staticmethod
    def _bind_span(
        *, row: _SpanEntry, inventory: Inventory, questions: set[str]
    ) -> _Entry | _BindingReason:
        """Resolve a proposal's issued spans or return its specific binding rejection."""
        if not set(row.question_ids) <= questions:
            return "invalid_questions"

        if not row.witnesses:
            return "no_span"

        if not set(row.witnesses) <= inventory.spans.keys():
            return "unissued_span"

        spans = tuple(inventory.spans[key] for key in dict.fromkeys(row.witnesses))
        witnesses = [_SpanBindings.span_witness(span=item) for item in spans]
        roles = row.record_binding if isinstance(row, _SpanRelationship) else None
        record = None
        if roles is not None:
            if not set(roles.ids()) <= set(row.witnesses):
                return "invalid_record_roles"

            anchor, source, target = (inventory.spans[key] for key in roles.ids())
            record = schema_spans.SchemaSpansPolicy.bind_record(
                anchor=anchor, source=source, target=target
            )
            if record is None:
                return "record_scope"

        fields = {
            **row.model_dump(exclude={"witnesses", "record_binding"}),
            "witnesses": witnesses,
        }
        bound: _Entry
        if isinstance(row, _SpanRelationship):
            bound = _Relationship.model_validate({**fields, "record_binding": None})
        elif isinstance(row, _SpanConcept):
            bound = _Concept.model_validate(fields)
        else:
            bound = _Clarification.model_validate(fields)

        bound.attach_spans(verified=_VerifiedSpans(witnesses=spans, roles=roles, record=record))

        return bound
