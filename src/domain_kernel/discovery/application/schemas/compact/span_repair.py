"""Discovery span repair."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.label_edit import _LabelEdit
from domain_kernel.discovery.application.schemas.compact.label_flag import _LabelFlag
from domain_kernel.discovery.application.schemas.compact.span_check import _SpanCheck
from domain_kernel.discovery.application.schemas.compact.span_graph import _SpanGraph
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_SpanRepair"]


class _SpanRepair(_Record):
    """Changes and question checks returned against the issued span frame."""

    drop: list[_Name]
    upsert: _SpanGraph
    checks: list[_SpanCheck]
    label_edits: list[_LabelEdit]
    label_flags: list[_LabelFlag]
