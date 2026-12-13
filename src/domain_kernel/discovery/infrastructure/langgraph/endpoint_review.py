"""Discovery endpoint review."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput


__all__ = ["_EndpointReview"]


@dataclass(frozen=True, slots=True)
class _EndpointReview:
    snippets: list[InferenceInput]
    instruction: str
