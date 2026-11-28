"""Discovery usage."""

from __future__ import annotations

from domain_kernel.discovery.infrastructure.litellm.completion_tokens import _CompletionTokens
from domain_kernel.discovery.infrastructure.litellm.prompt_tokens import _PromptTokens
from domain_kernel.discovery.infrastructure.litellm.transport_record import _TransportRecord

__all__ = ["_Usage"]


class _Usage(_TransportRecord):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    prompt_tokens_details: _PromptTokens | None = None
    completion_tokens_details: _CompletionTokens | None = None
