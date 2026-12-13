"""Discovery clarification."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.entry import _Entry
from domain_kernel.discovery.application.schemas.compact.text import _Text

__all__ = ["_Clarification"]


class _Clarification(_Entry):
    """A question left open by the grounded draft, with its exact witnesses."""

    text: _Text
