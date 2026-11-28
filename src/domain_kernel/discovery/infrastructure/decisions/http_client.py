"""Discovery http client."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.infrastructure.decisions.http_response import _HTTPResponse


__all__ = ["_HTTPClient"]


class _HTTPClient(Protocol):
    async def post(self, url: str, /, *, content: bytes, headers: dict[str, str]) -> _HTTPResponse:
        """Send the scoped provider request with the supplied headers and body."""
        ...
