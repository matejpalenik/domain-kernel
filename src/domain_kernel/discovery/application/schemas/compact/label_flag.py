"""Discovery label flag."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.application.schemas.model.name import _Name
from domain_kernel.discovery.application.schemas.model.record import _Record

__all__ = ["_LabelFlag"]


class _LabelFlag(_Record):
    """A label concern that requires review before it can be resolved."""

    name: _Name
    reason: _Text
