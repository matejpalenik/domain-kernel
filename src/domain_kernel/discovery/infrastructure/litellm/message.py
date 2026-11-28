"""Discovery message."""

from __future__ import annotations

from domain_kernel.discovery.infrastructure.litellm.transport_record import _TransportRecord

__all__ = ["_Message"]


class _Message(_TransportRecord):
    content: str | None = None
