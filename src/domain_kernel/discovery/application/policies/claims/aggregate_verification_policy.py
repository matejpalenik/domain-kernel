"""Aggregate verification of complete assertions with positional verdicts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.schemas.claims.assessment import Assessment

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.aggregate.verdict import Verdict
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim

VERIFY = PromptLoader.read(name="aggregate/verify.md")


REPAIR = PromptLoader.read(name="aggregate/repair.md", suffix=" ")


CHECK_EDGES = PromptLoader.read(name="aggregate/verify-endpoints.md", suffix=" ")


class AggregateVerificationPolicy:
    """Combine independent evidence verdicts into one assessment."""

    @staticmethod
    def assessment(
        *, claim: IdentifiedClaim, votes: list[Verdict], index: int, stage: str
    ) -> Assessment:
        """Associate the original positional decision with the SDK's internal claim."""
        matches = [v for v in votes if v.index == index]
        status = "invalid"
        detail = "Missing or ambiguous verdict."
        if len(matches) == 1:
            vote = matches[0]
            status = vote.status
            detail = vote.reason if stage == "endpoints" else f"{vote.status}: {vote.reason}"

        return Assessment(
            stage=stage,
            claim_id=claim.claim_id,
            meaning=claim.meaning,
            verdict=None,
            status=status,
            detail=detail,
        )
