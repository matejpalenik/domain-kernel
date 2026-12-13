"""Discovery prompt tokens."""

from __future__ import annotations

from domain_kernel.discovery.infrastructure.litellm.transport_record import _TransportRecord

__all__ = ["_PromptTokens"]


class _PromptTokens(_TransportRecord):
    cached_tokens: int | None = None
    cache_write_tokens: int | None = None
