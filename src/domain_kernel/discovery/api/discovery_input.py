"""An SDK-issued request. The deadline uses the running event loop clock."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.value_objects.proposal_member import ProposalMember
from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope

if TYPE_CHECKING:
    from domain_kernel.discovery.api.evidence_reader import EvidenceReader
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import (
        StrategyInvocationId,
    )
    from domain_kernel.discovery.domain.value_objects.competency_question import CompetencyQuestion
    from domain_kernel.discovery.domain.value_objects.discovery_context import DiscoveryContext
    from domain_kernel.discovery.domain.value_objects.evidence_manifest import EvidenceManifest
    from domain_kernel.discovery.domain.value_objects.pipeline_descriptor import PipelineDescriptor
    from domain_kernel.discovery.domain.value_objects.proposal_limits import ProposalLimits
    from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.shared.domain.value_objects.attribution_selector import AttributionPart


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryInput:
    """An SDK-issued request. The deadline uses the running event loop clock."""

    purpose: str
    questions: tuple[CompetencyQuestion, ...]
    manifest: EvidenceManifest
    reader: EvidenceReader
    context: DiscoveryContext
    limits: ProposalLimits
    deadline: float
    descriptor: PipelineDescriptor

    @property
    def invocation_id(self) -> StrategyInvocationId:
        """Identify the namespace shared by all requests in this invocation."""
        return self.manifest.invocation_id

    @property
    def run_id(self) -> DiscoveryRunId:
        """Identify the owning discovery intent."""
        return self.manifest.run_id

    def local(self, *, key: str) -> DefinitionId:
        """Derive a forward reference to a proposal with this key."""
        return ProposalScope.local(manifest=self.manifest, key=key)

    def member(
        self,
        *,
        owner_key: str,
        part: AttributionPart,
        key: str,
        attribute_id: AttributeId | None = None,
    ) -> ProposalMember:
        """Scope an existing constructor ID or natural key to its proposed owner and role."""
        return ProposalMember(
            owner=self.local(key=owner_key), part=part, key=key, attribute_id=attribute_id
        )
