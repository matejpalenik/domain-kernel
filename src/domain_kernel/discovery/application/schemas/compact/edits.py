"""Discovery edits."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.draft import _Draft
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_Edits"]


class _Edits(_Record):
    """The definitions to remove or replace during repair."""

    drop: list[_Name]
    upsert: _Draft
