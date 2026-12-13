"""Discovery window receipt."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.omissions.window import Window


class WindowReceipt(Window):
    """Outcome of processing a source span."""

    reason: str | None = None
