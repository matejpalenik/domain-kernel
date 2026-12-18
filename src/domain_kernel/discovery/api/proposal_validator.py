"""One SDK-owned boundary for the result of a controlled invocation."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from domain_kernel.discovery.application.results.validated_batch import ValidatedBatch
    from domain_kernel.discovery.application.services.proposal_service import ProposalService
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch


@final
class ProposalValidator:
    """SDK-issued handle for the host, separate from the strategy's request."""

    def __init__(self, *, service: ProposalService) -> None:
        """Bind an already authorized strategy invocation."""
        self._service = service

    async def validate(self, *, batch: ProposalBatch) -> ValidatedBatch:
        """Close the reader and validate one detached response without admitting it.

        Raises:
            ProposalValidationError: The entire batch failed a contract check.
            EvidenceReadError: The invocation or evidence is no longer available.
        """
        return await self._service.capture(batch=batch)
