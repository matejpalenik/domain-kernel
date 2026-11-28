"""Discovery plan."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.focus import _Focus
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_Plan"]


class _Plan(_Record):
    """The selected retrieval focus for the issued questions."""

    focus: list[_Focus]
