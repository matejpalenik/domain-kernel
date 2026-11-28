"""Discovery span draft."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.index import _Index
from domain_kernel.discovery.application.schemas.compact.span_graph import _SpanGraph

__all__ = ["_SpanDraft"]


class _SpanDraft(_SpanGraph):
    """A provider draft that identifies the questions still missing support."""

    unresolved_facets: list[_Index]
