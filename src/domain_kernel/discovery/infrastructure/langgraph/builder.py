"""Discovery builder."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import (
        Awaitable,
        Callable,
    )

    from domain_kernel.discovery.infrastructure.langgraph.runnable import _Runnable
    from domain_kernel.discovery.infrastructure.langgraph.state import _State


__all__ = ["_Builder"]


class _Builder(Protocol):
    def add_node(self, name: str, node: Callable[[_State], Awaitable[_State]], /) -> object:
        """Register the named stage handler with the graph builder."""
        ...

    def add_edge(self, start: str, end: str, /) -> object:
        """Connect two graph nodes in the captured execution order."""
        ...

    def compile(self) -> _Runnable:
        """Build the runnable graph from the registered stages."""
        ...
