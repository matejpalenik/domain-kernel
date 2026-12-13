"""Discovery http."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager

    from domain_kernel.discovery.infrastructure.decisions.http_client import _HTTPClient


__all__ = ["_HTTP"]


@runtime_checkable
class _HTTP(Protocol):
    TimeoutException: type[Exception]

    def AsyncClient(  # noqa: N802 - Match the vendor API.
        self, *, timeout: float, follow_redirects: bool, trust_env: bool
    ) -> AbstractAsyncContextManager[_HTTPClient]:
        """Open a provider client with the supplied request deadline."""
        ...
