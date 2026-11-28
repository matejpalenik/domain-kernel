"""Discovery relation fields."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.output.draft_fields import _DraftFields
from domain_kernel.discovery.application.schemas.output.lookup_name import _LookupName

__all__ = ["_RelationFields"]


class _RelationFields(_DraftFields):
    """The standalone proposal fields plus two ordered concept endpoints."""

    source: _LookupName
    target: _LookupName
