"""Project just the approved immutable request and bounded read handle."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.api.discovery_input import DiscoveryInput
from domain_kernel.discovery.api.evidence_reader import EvidenceReader
from domain_kernel.discovery.application.policies.proposal_context_policy import (
    ProposalContextPolicy,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.application.services.proposal_service import ProposalService


class ProposalInvocation:
    """SDK-owned request factory, deliberately absent from the public root."""

    @staticmethod
    def request(*, owner: ProposalService) -> DiscoveryInput:
        """Issue no persistence, review or publication capability."""
        scope = owner.scope
        return DiscoveryInput(
            purpose=scope.purpose,
            questions=scope.questions,
            manifest=scope.manifest,
            context=ProposalContextPolicy.project(scope=scope),
            limits=scope.limits,
            descriptor=scope.descriptor,
            reader=EvidenceReader(service=owner.reader),
            deadline=owner.reader.deadline,
        )
