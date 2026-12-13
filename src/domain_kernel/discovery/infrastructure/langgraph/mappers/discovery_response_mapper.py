"""Map checked graph claims, receipts, and coverage to the SDK response."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.results.model_response import ModelResponse
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim

if TYPE_CHECKING:
    from collections.abc import (
        Mapping,
        Sequence,
    )

    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.held.held_claims import HeldClaims
    from domain_kernel.discovery.application.schemas.omissions.window_manifest import WindowManifest
    from domain_kernel.discovery.infrastructure.checkpoint.receipt import Receipt


@final
class DiscoveryResponseMapper:
    """Map checked graph claims, receipts, and coverage to the SDK response."""

    @staticmethod
    def proposal_rows(
        *, rows: Sequence[IdentifiedClaim], names: Mapping[str, str]
    ) -> dict[str, list[dict[str, object]]]:
        """Project checked claims to proposal rows with the original citation order."""
        output: dict[str, list[dict[str, object]]] = {"concepts": [], "relationships": []}
        for c in rows:
            if isinstance(c, BoundClaim):
                meaning = evidence_binding.EvidenceBindingPolicy.qualified_meaning(c)
            else:
                meaning = c.meaning
                for label, qualifications in (
                    ("Conditions", c.conditions),
                    ("Exceptions", c.exceptions),
                ):
                    if qualifications:
                        meaning += " " + label + ": " + " ".join(q.text for q in qualifications)

            item: dict[str, object] = {
                "name": names[c.claim_id],
                "display_name": c.title,
                "meaning": meaning,
                "citations": list(
                    dict.fromkeys(
                        a.citation for q in (c, *c.conditions, *c.exceptions) for a in q.evidence
                    )
                ),
                "confidence": None,
            }
            if c.kind == "relationship":
                item.update(source=c.source, target=c.target)

            output["concepts" if c.kind == "concept" else "relationships"].append(item)

        return output

    @staticmethod
    def from_graph(
        *,
        output: dict[str, list[dict[str, object]]],
        binding: str | None,
        receipts: Sequence[Receipt],
        coverage: WindowManifest | None,
        held: HeldClaims | None,
    ) -> ModelResponse:
        """Carry the accepted proposals and aggregate the captured provider receipts."""
        models = sorted({r.model_id for r in receipts})

        return ModelResponse(
            output_json=json.dumps(output),
            model_id=",".join(models) if models else "domain-kernel/stage-without-receipt",
            provider_endpoint=next(
                (r.provider_endpoint for r in receipts if r.provider_endpoint), None
            ),
            input_tokens=sum(r.input_tokens or 0 for r in receipts),
            output_tokens=sum(r.output_tokens or 0 for r in receipts),
            discovery_binding_json=binding,
            discovery_coverage_json=coverage.model_dump_json() if coverage is not None else None,
            discovery_held_json=held.model_dump_json() if held is not None else None,
        )
