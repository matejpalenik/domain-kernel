"""Discovery completion tokens."""

from __future__ import annotations

from domain_kernel.discovery.infrastructure.litellm.transport_record import _TransportRecord

__all__ = ["_CompletionTokens"]


class _CompletionTokens(_TransportRecord):
    reasoning_tokens: int | None = None
