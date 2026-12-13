"""Definitions for quoted input."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ClaimExtractionPolicy,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor


class QuotedInputPolicy:
    """Resolve a quotation against the corresponding issued passage."""

    @staticmethod
    def resolve(*, inputs: Sequence[InferenceInput], anchor: Anchor) -> InferenceInput:
        """Return the issued passage containing the exact cited quotation."""
        if not 1 <= anchor.citation <= len(inputs):
            raise ValueError("Use an issued citation.")

        passage = inputs[anchor.citation - 1]
        if not ClaimExtractionPolicy.normalized(anchor.quote) or ClaimExtractionPolicy.normalized(
            anchor.quote
        ) not in ClaimExtractionPolicy.normalized(passage.text):
            raise ValueError("Use a quotation from the exact passage.")

        return passage
