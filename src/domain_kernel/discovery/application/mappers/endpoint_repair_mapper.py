"""Resolve legacy candidate edges against a separate, evidence-backed concept inventory."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.policies.endpoints.endpoint_contract_policy import (
    REPAIR_VERSION,
)
from domain_kernel.discovery.application.results.repair_projection import RepairProjection
from domain_kernel.discovery.application.schemas.endpoints.binding_envelope import BindingEnvelope
from domain_kernel.discovery.application.schemas.endpoints.edge_binding import EdgeBinding
from domain_kernel.discovery.application.schemas.endpoints.endpoint_reference import (
    EndpointReference,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias
    from domain_kernel.discovery.application.state.claim_graph import ClaimGraph
    from domain_kernel.discovery.application.state.endpoint_index import EndpointIndex
    from domain_kernel.discovery.application.value_objects.indexed_concept import _IndexedConcept


@final
class EndpointRepairMapper:
    """Project repaired relationships without changing their exact scope."""

    @staticmethod
    def _key(*, claim: IdentifiedClaim, index: EndpointIndex) -> str:
        """Assign a stable endpoint key using the evidence-backed index."""
        evidence = index.part(claim.evidence[0].citation).evidence[0]
        digest = Hashing.hash_json(
            value=RecordCodec.to_value(value=(evidence.source, claim.name, claim.claim_id))
        )
        return "entity-" + digest.value.removeprefix("sha256:")

    @staticmethod
    def project(  # noqa: PLR0913 - The projection binds the exact graph and capture.
        *,
        graph: ClaimGraph,
        accepted_rows: Sequence[IdentifiedClaim],
        batches: Sequence[BatchResult],
        names: Mapping[str, str],
        index: EndpointIndex,
        aliases: Mapping[str, VerifiedAlias],
    ) -> RepairProjection:
        """Serialize validated concept bindings and retain unresolved action occurrences."""
        originals = {
            claim.claim_id: claim
            for batch in batches
            for claim in (*batch.candidates, *batch.accepted)
        }
        known = index.concepts(
            claims=[claim for claim in originals.values() if claim.kind == "concept"]
        )
        concepts = [claim for claim in accepted_rows if claim.kind == "concept"]
        counts = Counter(claim.name for claim in concepts)
        keys = {
            claim.name: EndpointRepairMapper._key(claim=claim, index=index)
            for claim in concepts
            if counts[claim.name] == 1
        }
        exported = {
            EndpointRepairMapper._key(claim=claim, index=index): names[claim.claim_id]
            for claim in concepts
        }
        claimed: set[str] = set()
        rows = list(concepts)
        edges: list[EdgeBinding] = []
        for claim in accepted_rows:
            if claim.kind != "relationship":
                continue

            origins = graph.origins[claim.claim_id]
            original = originals.get(claim.claim_id, claim)
            edge = EndpointRepairMapper._project_edge(
                claim=claim,
                original=original,
                proposal_name=names[claim.claim_id],
                index=index,
                concepts=known,
                keys=keys,
                aliases=aliases,
                origins=origins,
            )
            edges.append(edge)
            if edge.proposal_name is not None:
                rows.append(claim)

            claimed.update(origins)

        reasons = {finding.claim_id: finding.detail for finding in graph.findings}
        edges.extend(
            EdgeBinding(
                claim_id=claim.claim_id,
                proposal_name=None,
                source=None,
                target=None,
                evidence=claim.evidence,
                identity_evidence=[],
                origin_claim_ids=[claim.claim_id],
                reason=reasons.get(
                    claim.claim_id, "Review the evidence for the proposed directed edge."
                ),
            )
            for claim in originals.values()
            if claim.kind == "relationship" and claim.claim_id not in claimed
        )

        return RepairProjection(
            rows=rows,
            binding=BindingEnvelope(contract=REPAIR_VERSION, concepts=exported, edges=edges),
        )

    @staticmethod
    def _project_edge(  # noqa: PLR0913 - Keep original and canonical endpoints attributable.
        *,
        claim: IdentifiedClaim,
        original: IdentifiedClaim,
        proposal_name: str,
        index: EndpointIndex,
        concepts: Mapping[str, _IndexedConcept],
        keys: Mapping[str, str],
        aliases: Mapping[str, VerifiedAlias],
        origins: list[str],
    ) -> EdgeBinding:
        """Project one checked edge with both endpoints rebound to exact evidence."""
        identity: list[Anchor] = []

        def endpoint(*, observed: str | None, canonical: str | None) -> EndpointReference | None:
            """Build the projected reference for one bound relationship endpoint."""
            if canonical is None or observed is None:
                return None

            concept = concepts.get(observed)
            if (
                concept is None
                or (occurrence := index.mention(concept=concept, evidence=original.evidence))
                is None
            ):
                return None

            if occurrence.identity_witness is not None:
                identity.append(occurrence.identity_witness)

            if observed != canonical and (alias := aliases.get(observed)) is not None:
                identity.append(alias.identity_witness)

            return EndpointReference(occurrence=occurrence, concept_key=keys.get(canonical))

        source = endpoint(observed=original.source, canonical=claim.source)
        target = endpoint(observed=original.target, canonical=claim.target)
        resolved = all(
            endpoint is not None and endpoint.concept_key for endpoint in (source, target)
        )

        return EdgeBinding(
            claim_id=claim.claim_id,
            proposal_name=proposal_name if resolved else None,
            source=source,
            target=target,
            evidence=claim.evidence,
            identity_evidence=identity,
            origin_claim_ids=origins,
            reason=None
            if resolved
            else "The exact endpoint occurrence or concept could not be resolved.",
        )
