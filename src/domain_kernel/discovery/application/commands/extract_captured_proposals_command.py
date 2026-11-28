"""Execute or replay a request whose instructions and source inputs are already pinned."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.extraction_request import ExtractionRequest


@dataclass(frozen=True, kw_only=True)
class ExtractCapturedProposalsCommand:
    """Execute or replay a request whose instructions and source inputs are already pinned."""

    actor: str
    idempotency_key: str | None
    request: ExtractionRequest
