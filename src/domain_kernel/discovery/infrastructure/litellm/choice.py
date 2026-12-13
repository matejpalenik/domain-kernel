"""Discovery choice."""

from __future__ import annotations

from domain_kernel.discovery.infrastructure.litellm.message import _Message
from domain_kernel.discovery.infrastructure.litellm.transport_record import _TransportRecord

__all__ = ["_Choice"]


class _Choice(_TransportRecord):
    message: _Message
    finish_reason: str | None = None
