"""Discovery http failure."""

from __future__ import annotations

from typing import (
    Protocol,
    runtime_checkable,
)

__all__ = ["_HttpFailure"]


@runtime_checkable
class _HttpFailure(Protocol):
    @property
    def status_code(self) -> int:
        """The HTTP status observed for the provider response."""
        ...
