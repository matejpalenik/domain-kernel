"""Discovery lite llm."""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    Protocol,
    Unpack,
    runtime_checkable,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.infrastructure.litellm.call import _Call


__all__ = ["_LiteLLM"]


@runtime_checkable
class _LiteLLM(Protocol):
    async def acompletion(self, **kwargs: Unpack[_Call]) -> object:
        """Send a completion request through the configured provider transport."""
        ...
