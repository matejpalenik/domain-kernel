"""Discovery bound proposal input."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import NAMESPACE_URL, uuid5

from domain_kernel.discovery.application.policies.evidence.quoted_input_policy import (
    QuotedInputPolicy,
)
from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.discovery.domain.value_objects.endpoint_binding import EndpointBinding
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.shared.canonical_json import CanonicalJson

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.endpoints.endpoint_reference import (
        EndpointReference,
    )
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.value_objects.extraction_provenance import (
        ExtractionProvenance,
    )
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, kw_only=True)
class BoundProposalInput:
    """The admitted source passages and pinned workspace for a versioned handoff."""

    context: InterpretationContext
    inputs: Sequence[InferenceInput]
    provenance: ExtractionProvenance
    run_id: DiscoveryRunId
    max_proposals: int

    def identity(self, *, key: str, kind: str) -> DefinitionId:
        """Allocate the same proposed definition identity on an exact run replay."""
        scope = self.context.scope
        name = CanonicalJson.encode(
            value=(
                "discovery-definition-v2",
                scope.project_id.value,
                scope.model_id.value,
                self.run_id.value,
                kind,
                key,
            )
        ).decode()
        return DefinitionId(value=uuid5(NAMESPACE_URL, name).hex)

    def evidence(self, *, anchor: Anchor) -> Evidence:
        """Check the handoff quotation against the original request inventory."""
        return QuotedInputPolicy.resolve(inputs=self.inputs, anchor=anchor).evidence[0]

    def endpoint(
        self, *, reference: EndpointReference | None, concepts: dict[str, Definition]
    ) -> EndpointBinding | None:
        """Bind only the span and internal concept key carried by the staged adapter."""
        if reference is None:
            return None

        mention = reference.occurrence
        anchor = self.evidence(anchor=mention.anchor)
        text = self.inputs[mention.anchor.citation - 1].text
        if not (0 <= mention.start < mention.end <= len(text)) or (
            text[mention.start : mention.end] != mention.anchor.quote
        ):
            raise ValueError("Use the exact character span of the participant.")

        concept = concepts.get(reference.concept_key or "")

        return EndpointBinding(
            mention_id=mention.id,
            evidence=anchor,
            start=mention.start,
            end=mention.end,
            quote=mention.anchor.quote,
            definition_id=concept.id if concept else None,
            definition_revision=concept.revision if concept else None,
        )

    def witnesses(self, *, anchors: Sequence[Anchor]) -> tuple[BindingWitness, ...]:
        """Retain both the exact issued citation and the verified wording."""
        return tuple(
            dict.fromkeys(
                BindingWitness(evidence=self.evidence(anchor=anchor), quote=anchor.quote)
                for anchor in anchors
            )
        )
