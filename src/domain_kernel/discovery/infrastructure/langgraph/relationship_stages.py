"""Reconcile aliases and verify the relationships selected for the graph."""

from __future__ import annotations

from itertools import batched
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.truncated_response_error import (
    TruncatedResponseError,
)
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ALIGNED_ENDPOINTS,
    COLLAPSED_ENDPOINTS,
    CONFIRM_SELF_ACTION,
    RECONCILE,
    VERIFY_ALIAS_IDENTITY,
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.policies.endpoints import (
    endpoint_decisions_policy as endpoint_decisions,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.schemas.claims.action_confirmations import (
    ActionConfirmations,
)
from domain_kernel.discovery.application.schemas.claims.alias_identity_witness import (
    AliasIdentityWitness,
)
from domain_kernel.discovery.application.schemas.claims.aliases import Aliases
from domain_kernel.discovery.application.schemas.claims.assessment import Assessment
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.claims.finding import Finding
from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias
from domain_kernel.discovery.application.settings import endpoint_decision_settings
from domain_kernel.discovery.application.state.claim_graph import ClaimGraph
from domain_kernel.discovery.infrastructure import openai_decisions
from domain_kernel.discovery.infrastructure.checkpoint.receipt import Receipt
from domain_kernel.discovery.infrastructure.errors.stage_frame_limit_error import (
    _StageFrameLimitError,
)
from domain_kernel.discovery.infrastructure.langgraph.context import _Context
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.endpoint_review import _EndpointReview
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    _VERIFICATION_GROUP,
    StageHelpers,
)

if TYPE_CHECKING:
    from collections.abc import (
        Mapping,
    )

    from domain_kernel.discovery.application.schemas.claims.alias import Alias
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
    from domain_kernel.discovery.application.schemas.claims.claim import Claim
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState
    from domain_kernel.discovery.infrastructure.langgraph.response_assembly import ResponseAssembly
    from domain_kernel.discovery.infrastructure.langgraph.stage_evidence import StageEvidence
    from domain_kernel.discovery.infrastructure.langgraph.stage_inference import StageInference
    from domain_kernel.discovery.infrastructure.langgraph.state import _State
    from domain_kernel.discovery.infrastructure.langgraph.verification_stages import (
        VerificationStages,
    )


@final
class RelationshipStages:
    """Reconcile aliases and verify the relationships selected for the graph."""

    def __init__(
        self,
        *,
        state: ExecutionState,
        assembly: ResponseAssembly,
        evidence: StageEvidence,
        inference: StageInference,
        verification: VerificationStages,
    ) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state
        self._assembly = assembly
        self._evidence = evidence
        self._inference = inference
        self._verification = verification

    async def reconcile(self, state: _State) -> _State:
        """Resolve grounded aliases and align the checked claim batches."""
        candidates = [c for b in state["batches"] for c in b.accepted if c.kind == "concept"]
        ambiguous = ClaimGraph.ambiguous_concept_names(occurrences=candidates)
        concepts = {c.name: c for c in candidates if c.name not in ambiguous}
        if self._state.alias_index is not None:
            self._state.aliases.update(
                self._state.alias_index.aliases(
                    claims=list(concepts.values()),
                    asserted_only=bool(self._state.source_identity_policy),
                )
            )
            return state

        checked: set[frozenset[str]] = set()
        for rows in StageHelpers.alias_groups(concepts):
            inputs = [
                InferenceInput(
                    text=c.evidence[0].quote,
                    evidence=self._state.part(c.evidence[0].citation).evidence,
                )
                for c in rows
            ]
            result = await self._inference.call(
                stage=DiscoveryStage.RECONCILE,
                schema=Aliases,
                prompt=RECONCILE,
                indexes=[],
                inputs=inputs,
                context={
                    "concepts": [
                        {
                            "name": c.name,
                            "meaning": c.meaning,
                            "quote": c.evidence[0].quote,
                            **(
                                {"title": c.title, "role": c.mention.role if c.mention else None}
                                if isinstance(c, BoundClaim)
                                else {}
                            ),
                        }
                        for c in rows
                    ]
                },
            )
            visible = {c.name: c for c in rows}
            for alias in result.aliases:
                if not self.valid_alias(alias, visible):
                    continue

                pair = frozenset((alias.alternate, alias.preferred))
                if pair in checked:
                    continue

                checked.add(pair)
                witness = await self._alias_identity_witness(
                    alternate=visible[alias.alternate], preferred=visible[alias.preferred]
                )
                if witness is None:
                    state["batches"][0].findings.append(
                        Finding(
                            stage="reconcile",
                            name=alias.alternate,
                            detail=(
                                f"Review identity with {alias.preferred}. "
                                "No explicit source witness."
                            ),
                        )
                    )
                    continue

                self._state.aliases[alias.alternate] = VerifiedAlias(
                    alternate=alias.alternate,
                    preferred=alias.preferred,
                    alternate_quote=alias.alternate_quote,
                    preferred_quote=alias.preferred_quote,
                    reason=alias.reason,
                    identity_witness=witness,
                )

        return state

    async def _alias_identity_witness(self, *, alternate: Claim, preferred: Claim) -> Anchor | None:
        """Verify that two names identify the same referent in the exact cited evidence."""
        anchors = [alternate.evidence[0], preferred.evidence[0]]
        indexes = list(dict.fromkeys(a.citation for a in anchors))
        snippets = [
            InferenceInput(
                text=StageHelpers.edge_context(
                    text=self._state.part(index).text,
                    quotes=(a.quote for a in anchors if a.citation == index),
                ),
                evidence=self._state.part(index).evidence,
            )
            for index in indexes
        ]
        first, second = (
            StageHelpers.designations(claim=alternate),
            StageHelpers.designations(claim=preferred),
        )
        if self._state.stable_binding and not any(
            clause
            for snippet in snippets
            for clause in evidence_binding.EvidenceBindingPolicy.identity_clauses(
                quote=snippet.text, first=first, second=second
            )
        ):
            return None

        try:
            result = await self._inference.call(
                stage=DiscoveryStage.ALIAS_PROOF,
                schema=AliasIdentityWitness,
                prompt=VERIFY_ALIAS_IDENTITY,
                indexes=indexes,
                inputs=snippets,
                context={
                    "designations": [
                        {"name": c.name, "title": c.title} for c in (alternate, preferred)
                    ]
                },
            )
        except (_StageFrameLimitError, TruncatedResponseError):
            return None

        if result.identity_witness is None:
            return None

        witness = self._evidence.snippet_anchor(result.identity_witness, indexes, snippets)
        if witness is None:
            return None

        supported = (
            any(
                evidence_binding.EvidenceBindingPolicy.identity_clauses(
                    quote=witness.quote, first=first, second=second
                )
            )
            if self._state.stable_binding
            else StageHelpers.distinct_designations(
                first=alternate, second=preferred, quote=witness.quote
            )
        )

        return witness if supported else None

    def valid_alias(self, alias: Alias, visible: dict[str, Claim]) -> bool:
        """Check that the selected alias is compatible with the visible claims."""
        old, new = visible.get(alias.alternate), visible.get(alias.preferred)
        if (
            old is None
            or new is None
            or old.name == new.name
            or old.name in self._state.aliases
            or new.name in self._state.aliases
        ):
            return False

        if any(a.preferred == old.name for a in self._state.aliases.values()):
            return False

        return (
            old.conditions == new.conditions
            and old.exceptions == new.exceptions
            and old.evidence[0].quote == alias.alternate_quote
            and new.evidence[0].quote == alias.preferred_quote
        )

    async def check_edges(self, state: _State) -> _State:
        """Verify relationship role and endpoint evidence before final assembly."""
        graph = self._assembly.assemble(state["batches"])
        rows = graph.claims
        context = _Context.model_validate_json(self._state.request.context_json or "{}")
        meanings = {item.name: item.meaning for item in context.approved_meanings}
        meanings.update({name: value[1] for name, value in self._state.pending_concepts.items()})
        meanings.update({c.name: c.meaning for c in rows if c.kind == "concept"})
        originals = {c.claim_id: c for b in state["batches"] for c in b.accepted}
        original_meanings = {c.name: c.meaning for c in originals.values() if c.kind == "concept"}
        edges = [c for c in rows if c.kind == "relationship"]
        if self._state.decisions_gate is not None:
            bypassed = await self._classify_edges(graph=graph, batches=state["batches"])
            edges = [edge for edge in edges if edge.claim_id not in bypassed]

        size = _VERIFICATION_GROUP if self._state.config.verification == "fields" else 8
        groups = StageHelpers.endpoint_groups(
            edges,
            originals=originals,
            size=size,
            fields=self._state.config.verification == "fields",
        )
        for wave in batched(groups, self._state.config.endpoint_concurrency, strict=False):
            decisions = await StageHelpers.complete_batches(
                self._check_edge_group(
                    collapsed=collapsed,
                    group=group,
                    originals=originals,
                    meanings=meanings,
                    original_meanings=original_meanings,
                )
                for collapsed, group in wave
            )
            for (_, group), (assessments, protocol_findings) in zip(wave, decisions, strict=True):
                state["batches"][0].findings.extend(protocol_findings)
                for c, assessment in zip(group, assessments, strict=True):
                    owner = next(
                        batch
                        for batch in state["batches"]
                        if any(row.claim_id == c.claim_id for row in batch.accepted)
                    )
                    owner.assessments.append(assessment)
                    if assessment.status != "supported":
                        self._state.edge_findings[c.claim_id] = Finding(
                            stage="endpoints",
                            name=c.name,
                            claim_id=c.claim_id,
                            detail=assessment.detail,
                        )

        return state

    async def _classify_edges(self, *, graph: ClaimGraph, batches: list[BatchResult]) -> set[str]:
        """Collect checked relationship findings using the selected decision route."""
        gate = self._state.decisions_gate
        if gate is None:
            return set()

        alias_names = set(self._state.aliases) | {
            alias.preferred for alias in self._state.aliases.values()
        }
        alias_names.update(
            ClaimExtractionPolicy.normalized(alias).casefold().replace(" ", "-")
            for _, alternatives in self._state.request.approved_concept_aliases
            for alias in alternatives
        )
        audit, candidates = endpoint_decisions.EndpointDecisionsPolicy.plan(
            graph=graph,
            batches=batches,
            inputs=self._state.request.inputs,
            blocked_names=alias_names | self._state.approved | self._state.pending_concepts.keys(),
        )
        bypassed = await gate.route(
            request=self._state.request,
            audit=audit,
            candidates=candidates,
            started=self._state.started,
        )
        self._state.decisions_audit = audit
        for receipt in audit.calls:
            if receipt.input_tokens is not None or receipt.output_tokens is not None:
                self._state.receipts.append(
                    Receipt(
                        model_id=endpoint_decision_settings.MODEL,
                        provider_endpoint=openai_decisions.URL,
                        input_tokens=receipt.input_tokens,
                        output_tokens=receipt.output_tokens,
                        stage="endpoint-decisions",
                        profile=openai_decisions.PROFILE,
                    )
                )

        for batch in batches:
            batch.assessments.extend(
                Assessment(
                    stage="endpoints",
                    claim_id=claim.claim_id,
                    meaning=claim.meaning,
                    verdict=None,
                    status="supported",
                    detail="Decisions supported the exact directed claim.",
                )
                for claim in batch.accepted
                if claim.claim_id in bypassed
            )

        return bypassed

    async def _check_edge_group(
        self,
        *,
        collapsed: bool,
        group: list[IdentifiedClaim],
        originals: Mapping[str, IdentifiedClaim],
        meanings: Mapping[str, str],
        original_meanings: Mapping[str, str],
    ) -> tuple[list[Assessment], list[Finding]]:
        """Verify one bounded group of relationships in the issued evidence frame."""
        evidence = [a for c in group for q in (c, *c.conditions, *c.exceptions) for a in q.evidence]
        indexes = list(dict.fromkeys(a.citation for a in evidence))
        snippets = [
            InferenceInput(
                text=StageHelpers.edge_context(
                    text=self._state.part(i).text,
                    quotes=dict.fromkeys(a.quote for a in evidence if a.citation == i),
                ),
                evidence=self._state.part(i).evidence,
            )
            for i in indexes
        ]
        inspect: list[dict[str, object]] = []
        for index, claim in enumerate(group):
            original = originals[claim.claim_id]
            frame = self._verification.frame(StageHelpers.local_claim(claim, indexes), index=index)
            packet = StageHelpers.endpoint_packet(
                claim=claim,
                original=original,
                frame=frame,
                meanings=meanings,
                original_meanings=original_meanings,
            )
            if self._state.stable_binding:
                frame["claim_id"] = claim.claim_id
                packet["binding_key"] = self._verification.binding_key(claim=claim)

            inspect.append(packet)

        instruction = (
            ALIGNED_ENDPOINTS
            if any("source_wording_before_reconciliation" in p for p in inspect)
            else ""
        )
        if collapsed:
            instruction += COLLAPSED_ENDPOINTS

        assessments, protocol_findings = await self._verification.grade(
            group,
            stage="endpoints",
            indexes=indexes,
            endpoints=_EndpointReview(snippets=snippets, instruction=instruction),
            context={"edges": inspect},
        )
        if self._state.config.verification == "aggregate":
            pending = {
                i: (frame, originals[claim.claim_id])
                for i, (claim, frame, assessment) in enumerate(
                    zip(group, inspect, assessments, strict=True)
                )
                if assessment.status == "supported"
                and claim.source == claim.target
                and originals[claim.claim_id].source != originals[claim.claim_id].target
            }
            await self._confirm_self_actions(
                pending=pending, assessments=assessments, indexes=indexes, snippets=snippets
            )

        return assessments, protocol_findings

    async def _confirm_self_actions(
        self,
        *,
        pending: dict[int, tuple[dict[str, object], IdentifiedClaim]],
        assessments: list[Assessment],
        indexes: list[int],
        snippets: list[InferenceInput],
    ) -> None:
        """Confirm or reject relationships that resolve to the same endpoint."""
        if not pending:
            return

        response = await self._inference.call(
            stage=DiscoveryStage.SELF_ACTION,
            schema=ActionConfirmations,
            prompt=CONFIRM_SELF_ACTION,
            indexes=indexes,
            inputs=snippets,
            context={"edges": [{"index": i, **frame} for i, (frame, _) in pending.items()]},
        )
        for i, (_, original) in pending.items():
            rows = [p.action for p in response.confirmations if p.index == i]
            action = (
                self._evidence.snippet_anchor(rows[0], indexes, snippets)
                if len(rows) == 1 and rows[0]
                else None
            )
            if action is not None and any(
                a.citation == action.citation
                and ClaimExtractionPolicy.normalized(action.quote)
                in ClaimExtractionPolicy.normalized(a.quote)
                for a in original.evidence
            ):
                if (
                    self._state.stable_binding
                    and action not in self._state.endpoint_evidence[original.claim_id]
                ):
                    self._state.endpoint_evidence[original.claim_id].append(action)
                continue

            assessments[i].status = "insufficient"
            assessments[i].detail = (
                "Review whether the source establishes the claimed action on the same participant "
                "in addition to identifying their two designations."
            )
