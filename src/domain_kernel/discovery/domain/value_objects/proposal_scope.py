"""Immutable SDK-owned scope, separate from the live reader and transport attempts."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.value_objects.competency_question import CompetencyQuestion
from domain_kernel.discovery.domain.value_objects.discovery_context import DiscoveryContext
from domain_kernel.discovery.domain.value_objects.evidence_manifest import EvidenceManifest
from domain_kernel.discovery.domain.value_objects.pipeline_descriptor import PipelineDescriptor
from domain_kernel.discovery.domain.value_objects.proposal_limits import ProposalLimits
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.text_validation import TextValidation


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalScope:
    """Capture intent, approved context and limits independently of the response."""

    manifest: EvidenceManifest
    purpose: str
    questions: tuple[CompetencyQuestion, ...]
    descriptor: PipelineDescriptor
    context: DiscoveryContext
    limits: ProposalLimits

    def __post_init__(self) -> None:
        """Ensure immutable unique question assignments before strategy entry."""
        TextValidation.require_text(value=self.purpose, field="Discovery purpose")
        if (
            type(self.questions) is not tuple
            or any(type(q) is not CompetencyQuestion for q in self.questions)
            or len({q.id for q in self.questions}) != len(self.questions)
        ):
            raise ValueError("Supply unique, typed question assignments.")
        if (
            type(self.context) is not DiscoveryContext
            or type(self.descriptor) is not PipelineDescriptor
            or type(self.limits) is not ProposalLimits
            or type(self.manifest) is not EvidenceManifest
        ):
            raise TypeError("Supply exact SDK scope values.")

    @staticmethod
    def local(*, manifest: EvidenceManifest, key: str) -> DefinitionId:
        """Derive a deterministic nominal ID in the original strategy invocation."""
        TextValidation.require_text(value=key, field="Proposal key")
        token = Hashing.hash_json(value=("proposal", manifest.invocation_id.value, key))
        return DefinitionId(value=f"local:{token.value}")
