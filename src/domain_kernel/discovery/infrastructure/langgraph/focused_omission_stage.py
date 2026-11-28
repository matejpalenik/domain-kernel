"""Recover missing claims from selected omission windows."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from time import monotonic
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.errors.truncated_response_error import (
    TruncatedResponseError,
)
from domain_kernel.discovery.application.policies.coverage import (
    focused_omissions_policy as focused_omissions,
)
from domain_kernel.discovery.application.policies.endpoints import (
    held_endpoints_policy as held_endpoints,
)
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.schemas.aggregate.verdicts import (
    Verdicts as AggregateVerificationVerdicts,
)
from domain_kernel.discovery.application.schemas.claims.claims import Claims
from domain_kernel.discovery.application.schemas.omissions.follow_up import FollowUp
from domain_kernel.discovery.application.state.claim_graph import ClaimGraph
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.mappers.discovery_response_mapper import (
    DiscoveryResponseMapper,
)

if TYPE_CHECKING:
    from collections.abc import (
        Mapping,
        Sequence,
    )

    from domain_kernel.discovery.application.schemas.claims.claim import Claim
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState
    from domain_kernel.discovery.infrastructure.langgraph.response_assembly import ResponseAssembly
    from domain_kernel.discovery.infrastructure.langgraph.stage_evidence import StageEvidence
    from domain_kernel.discovery.infrastructure.langgraph.stage_inference import StageInference
    from domain_kernel.discovery.infrastructure.langgraph.state import _State
    from domain_kernel.sources.domain.models import SourceRevision


@final
class FocusedOmissionStage:
    """Recover missing claims from selected omission windows."""

    def __init__(
        self,
        *,
        state: ExecutionState,
        assembly: ResponseAssembly,
        evidence: StageEvidence,
        inference: StageInference,
    ) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state
        self._assembly = assembly
        self._evidence = evidence
        self._inference = inference

    async def recover_focused_omissions(self, state: _State) -> _State:
        """Collect verified additions without feeding them back through baseline assembly."""
        graph, rows, _ = self._assembly.checked_graph(batches=state["batches"])
        names = ClaimGraph.proposal_names(claims=rows)
        held_endpoints.HeldEndpointsPolicy.append_overlay(
            recovery=self._state.held_recovery, rows=rows, names=names, origins=graph.origins
        )
        grouped: dict[SourceRevision, list[int]] = defaultdict(list)
        for index, part in enumerate(self._state.request.inputs, start=1):
            grouped[part.evidence[0].source].append(index)

        for indexes in grouped.values():
            follow_up = FollowUp(
                excerpts=focused_omissions.FocusedOmissionsPolicy.select(
                    inputs=self._state.request.inputs, indexes=indexes, baseline=rows
                )
            )
            self._state.focused_omissions.append(follow_up)
            if follow_up.excerpts:
                await self._focused_source(follow_up=follow_up, rows=rows, names=names)

        return state

    async def _focused_source(
        self,
        *,
        follow_up: FollowUp,
        rows: list[IdentifiedClaim],
        names: dict[str, str],
    ) -> None:
        """Recover additional source-backed claims in one focused source frame."""
        remaining = self._state.request.timeout_seconds - (monotonic() - self._state.started) - 1.0

        try:
            async with asyncio.timeout(min(focused_omissions.TIMEOUT_SECONDS, remaining)):
                additions = await self._focused_claims(follow_up=follow_up, rows=rows, names=names)
        except TruncatedResponseError:
            follow_up.reason = "The focused provider response reached its output limit."
            return
        except TimeoutError:
            follow_up.reason = "The focused recovery deadline expired."
            return
        except InferenceError as error:
            follow_up.reason = (
                error.issue.message
                if error.issue is not None
                else "Focused inference or response validation failed."
            )
            return

        all_rows = list(rows)
        all_names = dict(names)
        focused_omissions.FocusedOmissionsPolicy.append(
            rows=all_rows, names=all_names, origins={}, additions=additions
        )
        limit = self._state.request.discovery_output_bytes
        if (
            limit is not None
            and len(
                json.dumps(
                    DiscoveryResponseMapper.proposal_rows(rows=all_rows, names=all_names)
                ).encode()
            )
            > limit
        ):
            follow_up.reason = "Focused additions exceed the SDK graph byte limit."
            return

        follow_up.additions = all_rows[len(rows) :]
        rows[:] = all_rows
        names.update(all_names)

    async def _focused_claims(
        self,
        *,
        follow_up: FollowUp,
        rows: Sequence[IdentifiedClaim],
        names: Mapping[str, str],
    ) -> list[IdentifiedClaim]:
        """Draft and validate claims against the exact excerpts offered for recovery."""
        windows = follow_up.excerpts
        indexes = [window.citation for window in windows]
        excerpts = [self._state.part(w.citation).text[w.start : w.end] for w in windows]
        inputs = [
            InferenceInput(text=excerpt, evidence=self._state.part(index).evidence)
            for excerpt, index in zip(excerpts, indexes, strict=True)
        ]
        prior = focused_omissions.FocusedOmissionsPolicy.relevant(
            rows=rows, names=names, excerpts=excerpts
        )
        result = await self._inference.call(
            stage=DiscoveryStage.FOCUSED_OMISSIONS,
            schema=Claims,
            prompt=self._state.request.instructions + "\n" + focused_omissions.EXTRACT,
            indexes=indexes,
            inputs=inputs,
            context={
                "focused_phase": "extract",
                "excerpts": [w.model_dump() for w in windows],
                "existing_assertions": prior,
            },
            output_tokens=focused_omissions.MAX_TOKENS,
        )
        claims: list[tuple[Claim, IdentifiedClaim]] = []
        inventory = list(range(1, len(self._state.request.inputs) + 1))
        for local in result.claims[: focused_omissions.MAX_CLAIMS]:
            exact = focused_omissions.FocusedOmissionsPolicy.reanchor(
                claim=local, windows=windows, evidence=excerpts
            )
            if (
                exact is not None
                and (claim := self._evidence.resolve(exact, inventory)) is not None
                and all(
                    a.quote in self._state.part(a.citation).text
                    for piece in (claim, *claim.conditions, *claim.exceptions)
                    for a in piece.evidence
                )
            ):
                claims.append((local, claim))

        follow_up.proposed = [claim for _, claim in claims]
        verified = await self._focused_review(
            claims=claims, inputs=inputs, indexes=indexes, prior=prior, endpoints=False
        )
        follow_up.verified = [claim for _, claim in verified]
        admitted = focused_omissions.FocusedOmissionsPolicy.admit(
            baseline=rows,
            names=names,
            verified=follow_up.verified,
            reserved=set(names.values()) | self._state.approved,
        )
        admitted_ids = {c.claim_id for c in admitted}
        directed = await self._focused_review(
            claims=[
                p for p in verified if p[1].kind == "relationship" and p[1].claim_id in admitted_ids
            ],
            inputs=inputs,
            indexes=indexes,
            prior=prior,
            endpoints=True,
            definitions=[c for c in admitted if c.kind == "concept"],
        )
        passed = {claim.claim_id for _, claim in directed}

        return [c for c in admitted if c.kind == "concept" or c.claim_id in passed]

    async def _focused_review(  # noqa: PLR0913 - Explicit source frames and review phase.
        self,
        *,
        claims: list[tuple[Claim, IdentifiedClaim]],
        inputs: list[InferenceInput],
        indexes: list[int],
        prior: list[dict[str, object]],
        endpoints: bool,
        definitions: Sequence[IdentifiedClaim] = (),
    ) -> list[tuple[Claim, IdentifiedClaim]]:
        """Review potential focused additions before admitting them to the result."""
        if not claims:
            return []

        phase = "endpoints" if endpoints else "verify"
        votes = await self._inference.call(
            stage=DiscoveryStage.FOCUSED_OMISSIONS,
            schema=AggregateVerificationVerdicts,
            prompt=focused_omissions.ENDPOINTS if endpoints else focused_omissions.VERIFY,
            indexes=indexes,
            inputs=inputs,
            context={
                "focused_phase": phase,
                "edges" if endpoints else "claims": [
                    {"index": i, **claim.model_dump()} for i, (claim, _) in enumerate(claims)
                ],
                "existing_assertions": prior,
                "new_concepts": [
                    {"name": c.name, "title": c.title, "meaning": c.meaning} for c in definitions
                ],
            },
            output_tokens=focused_omissions.MAX_TOKENS,
        )
        if sorted(vote.index for vote in votes.verdicts) != list(range(len(claims))):
            raise InferenceError(
                message="The focused verifier did not return one verdict per claim."
            )

        supported = {vote.index for vote in votes.verdicts if vote.status == "supported"}

        return [claim for index, claim in enumerate(claims) if index in supported]
