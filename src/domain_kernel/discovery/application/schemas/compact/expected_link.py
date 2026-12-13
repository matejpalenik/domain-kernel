"""Discovery expected link."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.index import _Index
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_ExpectedLink"]


class _ExpectedLink(_Record):
    """A relationship expected by the review, including its conditional slots."""

    name: _Name
    source: _Name
    target: _Name
    condition_slots: list[_Index]
