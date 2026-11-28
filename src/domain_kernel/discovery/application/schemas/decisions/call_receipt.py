"""Discovery call receipt."""

from __future__ import annotations

from pydantic import BaseModel


class CallReceipt(BaseModel):
    """Detached usage and timing for one replayable Decisions packet."""

    request_digest: str
    claim_ids: tuple[str, ...]
    status: str
    seconds: float | None = None
    provider_request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
