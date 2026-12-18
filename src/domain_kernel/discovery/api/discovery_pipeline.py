"""One host-supplied whole discovery operation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.api.discovery_input import DiscoveryInput
    from domain_kernel.discovery.domain.value_objects.pipeline_descriptor import PipelineDescriptor
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch


class DiscoveryPipeline(Protocol):
    """Describe the strategy before entry and return one detached response."""

    @property
    def descriptor(self) -> PipelineDescriptor:
        """Declare the strategy identity, vocabulary and optional safety information."""
        ...

    async def discover(self, *, request: DiscoveryInput) -> ProposalBatch:
        """Read authorized evidence and propose a complete or partial batch."""
        ...
