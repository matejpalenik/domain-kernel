"""Discovery http response."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = ["_HTTPResponse"]


class _HTTPResponse(Protocol):
    @property
    def status_code(self) -> int:
        """The HTTP status observed for the provider response."""
        ...

    @property
    def headers(self) -> Mapping[str, str]:
        """The headers returned by the provider."""
        ...

    def json(self) -> object:
        """Decode the provider response body without interpreting its schema."""
        ...
