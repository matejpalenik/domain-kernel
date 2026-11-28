"""Discovery lang graph."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from domain_kernel.discovery.infrastructure.langgraph.builder import _Builder
    from domain_kernel.discovery.infrastructure.langgraph.state import _State


__all__ = ["_LangGraph"]


@runtime_checkable
class _LangGraph(Protocol):
    def StateGraph(self, schema: type[_State], /) -> _Builder:  # noqa: N802 - Match the vendor API.
        """Construct a staged graph constrained to the supplied state schema."""
        ...

    @property
    def START(self) -> str:  # noqa: N802 - Match the vendor API.
        """The graph library's entry node identifier."""
        ...

    @property
    def END(self) -> str:  # noqa: N802 - Match the vendor API.
        """The graph library's terminal node identifier."""
        ...
