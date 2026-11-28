"""Discovery receipt."""

from __future__ import annotations

from pydantic import BaseModel


class Receipt(BaseModel):
    """Provider metadata retained independently of untrusted response content."""

    model_id: str
    provider_endpoint: str | None
    input_tokens: int | None
    output_tokens: int | None
    stage: str | None = None
    profile: str | None = None
