"""Discovery span relationship."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.span_concept import _SpanConcept
from domain_kernel.discovery.application.schemas.compact.span_roles import _SpanRoles
from domain_kernel.discovery.application.schemas.model.name import _Name

__all__ = ["_SpanRelationship"]


class _SpanRelationship(_SpanConcept):
    """A directed link citing issued spans for its meaning and roles."""

    source: _Name
    target: _Name
    record_binding: _SpanRoles | None
