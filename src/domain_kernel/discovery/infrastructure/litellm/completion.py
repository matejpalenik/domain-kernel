"""Discovery completion."""

from __future__ import annotations

from domain_kernel.discovery.infrastructure.litellm.choice import _Choice
from domain_kernel.discovery.infrastructure.litellm.transport_record import _TransportRecord
from domain_kernel.discovery.infrastructure.litellm.usage import _Usage

__all__ = ["_Completion"]


class _Completion(_TransportRecord):
    id: str | None = None
    model: str
    choices: list[_Choice]
    usage: _Usage | None = None
