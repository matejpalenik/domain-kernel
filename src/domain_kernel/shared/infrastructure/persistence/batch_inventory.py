"""Account for proposal batches without retaining their proposals or intent bytes."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.infrastructure.persistence.batched_draft import _BatchedDraft
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch

if TYPE_CHECKING:
    from domain_kernel.diagnostics import DatabaseCompatibilityError


@dataclass(frozen=True, slots=True, kw_only=True)
class BatchPart:
    """One header or child of an exact, copied extraction intent."""

    intent: bytes
    proposals: int
    ordinal: int | None = None
    batches: int | None = None

    @staticmethod
    def capture(*, value: object, intent: bytes | None) -> BatchPart | None:
        """Keep only the verified coordinates necessary for a complete inventory."""
        if intent is None:
            return None
        if isinstance(value, _BatchedDraft):
            if value.batch_count < 1 or value.count < value.batch_count or value.draft.proposals:
                raise ValueError("Invalid proposal batch header")
            return BatchPart(
                intent=hashlib.sha256(intent).digest(),
                batches=value.batch_count,
                proposals=value.count,
            )
        if isinstance(value, _ProposalBatch):
            return BatchPart(
                intent=hashlib.sha256(intent).digest(),
                ordinal=value.ordinal,
                proposals=len(value.proposals),
            )
        return None


@final
@dataclass(slots=True, kw_only=True)
class BatchInventory:
    """Count distinct ordinal rows, whose derived identities are unique in the catalog."""

    failure: DatabaseCompatibilityError
    expected: BatchPart | None = None
    batches: int = 0
    proposals: int = 0
    maximum: int = -1

    def add(self, *, part: BatchPart, failure: DatabaseCompatibilityError) -> None:
        """Keep the header diagnostic when available, independent of row order."""
        if part.ordinal is None:
            if self.expected is not None:
                raise failure
            self.failure = failure
            self.expected = part
        else:
            self.batches += 1
            self.maximum = max(self.maximum, part.ordinal)
            self.proposals += part.proposals

    def check(self) -> None:
        """Reject missing headers, skipped ordinals and incomplete proposal counts."""
        if (
            self.expected is None
            or self.maximum != self.batches - 1
            or self.batches != self.expected.batches
            or self.proposals != self.expected.proposals
        ):
            raise self.failure
