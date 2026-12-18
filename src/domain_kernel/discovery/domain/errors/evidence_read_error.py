"""An evidence request failed with no new page or witness issuance."""

from typing import ClassVar

from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.shared.errors.coded_domain_error import CodedDomainError


class EvidenceReadError(CodedDomainError):
    """An evidence request failed with no new page or witness issuance."""

    _error_code: ClassVar[str] = "evidence_read_refused"
    reason: EvidenceReadReason
    limit: int | None
    required: int | None

    def __init__(
        self, *, reason: EvidenceReadReason, limit: int | None = None, required: int | None = None
    ) -> None:
        """Expose safe numerical details for applicable authorized requests."""
        self.reason = reason
        self.limit = limit
        self.required = required
        super().__init__(
            message=f"Evidence read refused ({reason.value}).",
            retryable=reason is EvidenceReadReason.CONCURRENT_READ_LIMIT,
        )
