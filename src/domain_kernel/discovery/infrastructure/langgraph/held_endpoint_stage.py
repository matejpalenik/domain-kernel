"""Recover held relationships when their exact endpoints can be verified."""

from __future__ import annotations

import asyncio
from time import monotonic
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.policies.claims import (
    aggregate_verification_policy as aggregate_verification,
)
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ALIGNED_ENDPOINTS,
)
from domain_kernel.discovery.application.policies.coverage import (
    omission_windows_policy as omission_windows,
)
from domain_kernel.discovery.application.policies.endpoints import (
    held_endpoints_policy as held_endpoints,
)
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.schemas.aggregate.verdicts import (
    Verdicts as AggregateVerificationVerdicts,
)
from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias
from domain_kernel.discovery.application.schemas.held.recovery import Recovery
from domain_kernel.discovery.application.schemas.held.repair_choices import RepairChoices
from domain_kernel.discovery.infrastructure.langgraph.context import _Context
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    StageHelpers,
)

if TYPE_CHECKING:
    from collections.abc import (
        Iterable,
        Mapping,
        Sequence,
    )

    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.held.held_claim import HeldClaim
    from domain_kernel.discovery.application.schemas.held.recovered_edge import RecoveredEdge
    from domain_kernel.discovery.application.state.claim_graph import ClaimGraph
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState
    from domain_kernel.discovery.infrastructure.langgraph.response_assembly import ResponseAssembly
    from domain_kernel.discovery.infrastructure.langgraph.stage_inference import StageInference
    from domain_kernel.discovery.infrastructure.langgraph.state import _State
    from domain_kernel.discovery.infrastructure.langgraph.verification_stages import (
        VerificationStages,
    )


@final
class HeldEndpointStage:
    """Recover held relationships when their exact endpoints can be verified."""

    def __init__(
        self,
        *,
        state: ExecutionState,
        assembly: ResponseAssembly,
        inference: StageInference,
        verification: VerificationStages,
    ) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state
        self._assembly = assembly
        self._inference = inference
        self._verification = verification

    async def recover_held_endpoints(self, state: _State) -> _State:
        """Append an independently verified overlay to the completed baseline graph."""
        graph = self._assembly.assemble(state["batches"])
        held = held_endpoints.HeldEndpointsPolicy.assembly_holds(
            graph=graph, batches=state["batches"]
        )
        ordered = sorted(
            held.values(),
            key=lambda item: (min(a.citation for a in item.claim.evidence), item.claim.claim_id),
        )
        admitted = ordered[: held_endpoints.LIMIT]
        for item in ordered[held_endpoints.LIMIT :]:
            item.reason = "Deferred at the held endpoint recovery limit. " + item.reason

        self._state.held_recovery = Recovery(held=ordered)
        if not admitted:
            return state

        remaining = self._state.request.timeout_seconds - (monotonic() - self._state.started) - 0.5

        try:
            async with asyncio.timeout(min(180.0, remaining)):
                repair_input = (
                    [
                        item.model_copy(
                            update={
                                "claim": held_endpoints.HeldEndpointsPolicy.expand_evidence(
                                    claim=item.claim, inputs=self._state.request.inputs
                                )
                            }
                        )
                        for item in admitted
                    ]
                    if self._state.config.resumable_omissions
                    else admitted
                )
                repaired = await self._repair_held(graph=graph, held=repair_input)
        except (InferenceError, TimeoutError):
            for item in admitted:
                item.reason = "Held endpoint recovery could not be completed. " + item.reason

            return state

        recovered = held_endpoints.HeldEndpointsPolicy.admit(graph=graph, repaired=repaired)
        if recovered and not self._assembly.fits_held_overlay(graph=graph, recovered=recovered):
            for item in admitted:
                item.reason = "Deferred at the discovery output byte budget. " + item.reason

            return state

        resolved = {item.edge.claim_id for item in recovered}
        self._state.held_recovery = Recovery(
            recovered=recovered,
            held=[item for item in ordered if item.claim.claim_id not in resolved],
        )

        return state

    async def _repair_held(
        self, *, graph: ClaimGraph, held: list[HeldClaim]
    ) -> list[RecoveredEdge]:
        """Attempt to recover both endpoints of the selected held occurrence."""
        context = _Context.model_validate_json(self._state.request.context_json or "{}")
        aliases = dict(self._state.request.approved_concept_aliases)
        inventory = held_endpoints.HeldEndpointsPolicy.candidates(
            graph=graph,
            approved=[
                (
                    item.name,
                    self._state.approved_keys[item.name],
                    item.meaning,
                    aliases.get(item.name, ()),
                )
                for item in context.approved_meanings
                if item.name in self._state.approved_keys
            ],
            aliases={
                old: alias.preferred
                for old, alias in self._state.aliases.items()
                if isinstance(alias, VerifiedAlias)
            },
        )
        records = held_endpoints.HeldEndpointsPolicy.resolve(
            held=held, choices=(), inventory=inventory, inputs=self._state.request.inputs
        )
        if unresolved := [item for item in held if item.claim.claim_id not in records]:
            inputs, indexes = self._held_snippets(claims=[item.claim for item in unresolved])
            choices = await self._inference.call(
                stage=DiscoveryStage.HELD_REPAIR,
                schema=RepairChoices,
                prompt=held_endpoints.PROMPT,
                indexes=indexes,
                inputs=inputs,
                context={
                    "held_claims": [
                        self._verification.frame(
                            StageHelpers.local_claim(item.claim, indexes), index=i
                        )
                        for i, item in enumerate(unresolved)
                    ],
                    "candidates": [
                        c.packet()
                        for c in held_endpoints.HeldEndpointsPolicy.relevant(
                            held=unresolved, inventory=inventory
                        )
                    ],
                },
            )
            records.update(
                held_endpoints.HeldEndpointsPolicy.resolve(
                    held=unresolved,
                    choices=choices.choices,
                    inventory=inventory,
                    inputs=self._state.request.inputs,
                )
            )

        return await self._verify_held(
            records=list(records.values()),
            originals={item.claim.claim_id: item.claim for item in held},
        )

    def _held_snippets(
        self, *, claims: Sequence[IdentifiedClaim]
    ) -> tuple[list[InferenceInput], list[int]]:
        """Collect only the passages that can support the held relationship."""
        evidence = [
            a
            for claim in claims
            for q in (claim, *claim.conditions, *claim.exceptions)
            for a in q.evidence
        ]
        indexes = list(dict.fromkeys(a.citation for a in evidence))
        return (
            [
                InferenceInput(
                    text=self._held_excerpt(
                        index=i,
                        quotes=dict.fromkeys(a.quote for a in evidence if a.citation == i),
                    ),
                    evidence=self._state.part(i).evidence,
                )
                for i in indexes
            ],
            indexes,
        )

    def _held_excerpt(self, *, index: int, quotes: Iterable[str]) -> str:
        """Render the exact captured quotations offered for held endpoint recovery."""
        part = self._state.part(index)
        if self._state.config.resumable_omissions and part.is_table:
            return "\n[…]\n".join(
                (omission_windows.OmissionWindowsPolicy.table_header(text=part.text), *quotes)
            )

        return StageHelpers.edge_context(text=part.text, quotes=quotes)

    async def _verify_held(
        self,
        *,
        records: list[RecoveredEdge],
        originals: Mapping[str, IdentifiedClaim],
    ) -> list[RecoveredEdge]:
        """Verify the repaired relationship before merging it into the graph overlay."""
        if not records:
            return []

        inputs, indexes = self._held_snippets(claims=[item.edge for item in records])
        votes = await self._inference.call(
            stage=DiscoveryStage.HELD_VERIFY,
            schema=AggregateVerificationVerdicts,
            prompt=aggregate_verification.CHECK_EDGES + ALIGNED_ENDPOINTS,
            indexes=indexes,
            inputs=inputs,
            context={
                "edges": [
                    StageHelpers.endpoint_packet(
                        claim=item.edge,
                        original=originals[item.edge.claim_id],
                        frame=self._verification.frame(
                            StageHelpers.local_claim(item.edge, indexes), index=i
                        ),
                        meanings={
                            item.edge.source or "": item.source_meaning,
                            item.edge.target or "": item.target_meaning,
                        },
                        original_meanings={},
                    )
                    for i, item in enumerate(records)
                ]
            },
        )

        return [
            item
            for i, item in enumerate(records)
            if aggregate_verification.AggregateVerificationPolicy.assessment(
                claim=item.edge, votes=votes.verdicts, index=i, stage="held_verify"
            ).status
            == "supported"
        ]
