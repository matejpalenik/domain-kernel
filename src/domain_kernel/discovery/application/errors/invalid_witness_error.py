"""Preserve an indexed refusal without returning the rejected evidence."""

from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError


class InvalidWitnessError(EvidenceReadError):
    """Report the original request offset to the SDK owner."""

    def __init__(
        self, *, index: int, reason: EvidenceReadReason = EvidenceReadReason.INVALID_RANGE
    ) -> None:
        """Keep the original evidence refusal code."""
        self.index: int = index
        super().__init__(reason=reason)
