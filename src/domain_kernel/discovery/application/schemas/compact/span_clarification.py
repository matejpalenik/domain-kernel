"""Discovery span clarification."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.span_entry import _SpanEntry
from domain_kernel.discovery.application.schemas.compact.text import _Text

__all__ = ["_SpanClarification"]


class _SpanClarification(_SpanEntry):
    """An open question linked to the issued evidence spans it concerns."""

    text: _Text
