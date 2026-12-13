"""Discovery completion transport."""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    Protocol,
    Unpack,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.infrastructure.litellm.call import _Call


class CompletionTransport(Protocol):
    """The limited async completion interface used by this adapter."""

    async def __call__(self, **kwargs: Unpack[_Call]) -> object:
        """Send one provider completion request."""
        ...
