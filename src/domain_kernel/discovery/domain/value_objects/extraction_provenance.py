"""Discovery extraction provenance."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ExtractionProvenance:
    """Compiler and provider evidence independent of the original request transport."""

    processing_fingerprint: str
    extractor_id: str
    extractor_version: str
    provider_model_id: str | None = None
    provider_endpoint: str | None = None
    provider_request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
