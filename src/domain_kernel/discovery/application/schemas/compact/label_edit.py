"""Discovery label edit."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_LabelEdit"]


class _LabelEdit(_Record):
    """A display label correction for an existing lookup name."""

    name: _Name
    display_name: _Text
