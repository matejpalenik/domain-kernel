"""Discovery window manifest."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.omissions.window_receipt import WindowReceipt


class WindowManifest(ClosedRecord):
    """Detached coverage handoff from the staged discovery gateway."""

    windows: list[WindowReceipt]
