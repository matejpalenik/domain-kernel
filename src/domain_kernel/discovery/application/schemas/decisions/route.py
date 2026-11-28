"""Discovery route."""

from __future__ import annotations

from pydantic import BaseModel


class Route(BaseModel):
    """Reopenable gate outcome for one relationship in the assembled graph."""

    claim_id: str
    evidence_ids: tuple[str, ...]
    reason: str
    support: float | None = None
    citation: int | None = None
    quote_digest: str | None = None
    endpoint_claim_ids: tuple[str, str] | None = None
    endpoint_spans: tuple[tuple[int, int], tuple[int, int]] | None = None
