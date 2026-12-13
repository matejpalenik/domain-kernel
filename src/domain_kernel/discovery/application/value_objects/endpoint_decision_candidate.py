"""Discovery candidate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim


@dataclass(frozen=True, kw_only=True, slots=True)
class EndpointDecisionCandidate:
    """One assertion and both matched endpoint occurrences within its pinned passage."""

    claim: IdentifiedClaim
    source: IdentifiedClaim
    target: IdentifiedClaim
    passage: InferenceInput
    quote: str
    spans: tuple[tuple[int, int], tuple[int, int]]
