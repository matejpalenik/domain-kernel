"""Discovery relationship."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.concept import _Concept
from domain_kernel.discovery.application.schemas.evidence.record_link import RecordLink
from domain_kernel.discovery.application.schemas.model.name import _Name

__all__ = ["_Relationship"]


class _Relationship(_Concept):
    """A directed draft relationship with exact endpoint witnesses."""

    source: _Name
    target: _Name
    record_binding: RecordLink | None
