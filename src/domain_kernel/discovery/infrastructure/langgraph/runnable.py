"""Discovery runnable."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.infrastructure.langgraph.state import _State


__all__ = ["_Runnable"]


class _Runnable(Protocol):
    async def ainvoke(self, state: _State, /) -> object:
        """Run the compiled graph on the supplied starting state."""
        ...
