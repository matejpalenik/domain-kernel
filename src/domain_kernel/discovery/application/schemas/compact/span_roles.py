"""Discovery span roles."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.span_id import _SpanId
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_SpanRoles"]


class _SpanRoles(_Record):
    """Issued span IDs for the record anchor and its two ordered roles."""

    anchor: _SpanId
    source: _SpanId
    target: _SpanId

    def ids(self) -> tuple[str, str, str]:
        """Return issued span IDs for the relationship's left, edge, and right roles."""
        return self.anchor, self.source, self.target
