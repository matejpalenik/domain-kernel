"""Verify and repair extracted claims against the issued evidence."""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import partial
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.errors.truncated_response_error import (
    TruncatedResponseError,
)
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.claims import (
    aggregate_verification_policy as aggregate_verification,
)
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    CHECK_EDGES,
    EXTRACT,
    REPAIR,
    VERIFY,
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.policies.claims.field_verification_policy import (
    FieldVerificationPolicy,
)
from domain_kernel.discovery.application.policies.endpoints import (
    endpoint_contract_policy as endpoint_contract,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.policies.evidence.passage_ranking_policy import (
    PassageRankingPolicy,
)
from domain_kernel.discovery.application.schemas.aggregate.verdicts import (
    Verdicts as AggregateVerificationVerdicts,
)
from domain_kernel.discovery.application.schemas.claims.assessment import Assessment
from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.claims.bound_repairs import BoundRepairs
from domain_kernel.discovery.application.schemas.claims.finding import Finding
from domain_kernel.discovery.application.schemas.claims.repairs import Repairs
from domain_kernel.discovery.application.schemas.claims.verdicts import Verdicts
from domain_kernel.discovery.application.schemas.endpoints.endpoint_verdicts import EndpointVerdicts
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    _CONTEXT_PASSAGES,
    _RECOVERY_VERIFICATION_GROUP,
    _VERIFICATION_GROUP,
    StageHelpers,
)
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.parsed import DocumentSpan

if TYPE_CHECKING:
    from collections.abc import (
        Callable,
        Sequence,
    )

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.endpoints.endpoint_verdict import (
        EndpointVerdict,
    )
    from domain_kernel.discovery.infrastructure.langgraph.endpoint_review import _EndpointReview
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState
    from domain_kernel.discovery.infrastructure.langgraph.stage_evidence import StageEvidence
    from domain_kernel.discovery.infrastructure.langgraph.stage_inference import StageInference
    from domain_kernel.discovery.infrastructure.langgraph.state import _State


@final
class VerificationStages:
    """Verify and repair extracted claims against the issued evidence."""

    def __init__(
        self, *, state: ExecutionState, evidence: StageEvidence, inference: StageInference
    ) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state
        self._evidence = evidence
        self._inference = inference

    async def verify(self, state: _State) -> _State:
        """Check existing batches against the captured verification profile."""
        return {
            "batches": await StageHelpers.complete_batches(
                self.check(batch, i) for i, batch in enumerate(state["batches"])
            )
        }

    def verification_passages(self, batch: BatchResult) -> list[int]:
        """Select issued passages containing the exact referenced evidence."""
        anchors = [
            a
            for claim in batch.candidates
            for qualified in (claim, *claim.conditions, *claim.exceptions)
            for a in qualified.evidence
        ]
        if not anchors:
            return list(batch.passages)

        indexes = list(dict.fromkeys(a.citation for a in anchors))
        references: dict[object, set[str]] = defaultdict(set)
        for anchor in anchors:
            revision = self._state.part(anchor.citation).evidence[0].source
            references[revision].update(ClaimExtractionPolicy.cross_references(text=anchor.quote))
            if self._state.uses_mention_table:
                references[revision].update(
                    evidence_binding.EvidenceBindingPolicy.annex_references(anchor.quote)
                )

        referenced = [
            i
            for i, part in enumerate(self._state.request.inputs, 1)
            if i not in indexes
            and (wanted := references.get(part.evidence[0].source))
            and any(
                line.strip().casefold().rstrip(".:") in wanted for line in part.text.splitlines()
            )
        ]
        located = {self._state.part(i).evidence[0].source for i in referenced}
        if self._state.uses_mention_table:
            referenced.extend(self._reference_continuations(indexes=indexes, referenced=referenced))

        candidates = [
            i
            for i in batch.passages
            if i not in indexes
            and i not in referenced
            and self._state.part(i).evidence[0].source in references
            and self._state.part(i).evidence[0].source not in located
        ]
        ranked = PassageRankingPolicy.rank_passages(
            query=" ".join(c.meaning for c in batch.candidates),
            passages=[self._state.part(i).text for i in candidates],
            limit=_CONTEXT_PASSAGES,
        )
        remaining = self._state.config.batch_bytes - sum(
            len(self._state.part(i).text.encode()) for i in indexes
        )
        added = 0
        for i in [*referenced, *(candidates[pos] for pos in ranked)]:
            size = len(self._state.part(i).text.encode())
            if size <= remaining:
                indexes.append(i)
                remaining -= size
                added += 1
                if added == _CONTEXT_PASSAGES:
                    break

        return indexes

    def _reference_continuations(self, *, indexes: list[int], referenced: list[int]) -> list[int]:
        """Find adjacent source passages needed to verify a cited continuation."""
        seen = {*indexes, *referenced}
        result: list[int] = []
        for index in referenced:
            evidence = self._state.part(index).evidence[0]
            locator = evidence.locator
            if isinstance(locator, DocumentSpan) and locator.page is not None:
                adjacent = self._state.pages.get((evidence.source, locator.page + 1))
                if adjacent is not None and adjacent not in seen:
                    result.append(adjacent)
                    seen.add(adjacent)

        return result

    async def check(self, batch: BatchResult, number: int, *, stage: str = "verify") -> BatchResult:
        """Validate one batch and record the admissible claims and findings."""
        if not batch.candidates:
            return batch

        result = batch.model_copy(deep=True)
        indexes = self.verification_passages(batch)
        claims = [StageHelpers.local_claim(claim, indexes) for claim in batch.candidates]
        size = _VERIFICATION_GROUP if self._state.config.verification == "fields" else len(claims)
        if self._state.config.targeted_recovery:
            size = min(size, _RECOVERY_VERIFICATION_GROUP)

        for start in range(0, len(claims), size):
            group = claims[start : start + size]
            assessments, protocol_findings = await self._grade_claims(
                group, indexes=indexes, stage=stage
            )
            result.findings.extend(protocol_findings)
            for candidate, assessment in zip(
                result.candidates[start : start + size], assessments, strict=True
            ):
                result.assessments.append(assessment)
                if assessment.status == "supported":
                    result.accepted.append(candidate)
                else:
                    result.findings.append(
                        Finding(
                            stage="semantic",
                            batch=number,
                            name=candidate.name,
                            claim_id=candidate.claim_id,
                            detail=assessment.detail,
                        )
                    )

        return result

    async def _grade_claims(
        self,
        claims: list[IdentifiedClaim],
        *,
        indexes: list[int],
        stage: str,
        retry_unattributed: bool = True,
    ) -> tuple[list[Assessment], list[Finding]]:
        """Collect field or aggregate verification for the selected claims."""
        try:
            assessments, findings = await self.grade(
                claims,
                indexes=indexes,
                stage=stage,
                context={"claims": [self.frame(c, index=i) for i, c in enumerate(claims)]},
            )
        except TruncatedResponseError:
            if len(claims) == 1:
                raise

            reason = "Split a truncated verifier batch and rechecked every claim."
        else:
            if not (
                retry_unattributed
                and self._state.config.verification == "aggregate"
                and len(claims) > 1
                and all(a.status == "invalid" for a in assessments)
            ):
                return assessments, findings

            reason = "Split a verifier batch with no attributable verdicts for one bounded retry."
            retry_unattributed = False

        split = len(claims) // 2
        left, left_findings = await self._grade_claims(
            claims[:split], indexes=indexes, stage=stage, retry_unattributed=retry_unattributed
        )
        right, right_findings = await self._grade_claims(
            claims[split:], indexes=indexes, stage=stage, retry_unattributed=retry_unattributed
        )

        return [*left, *right], [
            Finding(stage=stage, detail=reason),
            *left_findings,
            *right_findings,
        ]

    def frame(self, claim: IdentifiedClaim, *, index: int | None = None) -> dict[str, object]:
        """Render one identified claim for verification in its issued evidence frame."""
        framed = claim.model_dump(
            exclude={"claim_id"} if self._state.config.verification == "aggregate" else set()
        )

        if self._state.config.verification == "aggregate" and index is not None:
            framed["index"] = index

        return framed

    async def grade(
        self,
        claims: list[IdentifiedClaim],
        *,
        indexes: list[int],
        stage: str,
        context: dict[str, object],
        endpoints: _EndpointReview | None = None,
    ) -> tuple[list[Assessment], list[Finding]]:
        """Classify the evidence supporting a bounded set of claims."""
        snippets = endpoints.snippets if endpoints else None
        endpoint_instruction = endpoints.instruction if endpoints else ""
        inference_stage = DiscoveryStage.VERIFY if endpoints is None else DiscoveryStage.ENDPOINTS
        if endpoints is not None and self._state.stable_binding:
            return await self._grade_stable_endpoints(
                claims=claims, indexes=indexes, context=context, review=endpoints
            )

        if self._state.config.verification == "aggregate":
            prompt = (
                aggregate_verification.CHECK_EDGES + endpoint_instruction
                if snippets is not None
                else aggregate_verification.VERIFY
            )
            grades = await self._inference.call(
                stage=inference_stage,
                schema=AggregateVerificationVerdicts,
                prompt=prompt + (evidence_binding.CHECK if self._state.uses_mention_table else ""),
                indexes=indexes,
                inputs=snippets,
                context=context,
            )
            return [
                aggregate_verification.AggregateVerificationPolicy.assessment(
                    claim=c, votes=grades.verdicts, index=i, stage=stage
                )
                for i, c in enumerate(claims)
            ], []

        votes = await self._inference.call(
            stage=inference_stage,
            schema=Verdicts,
            prompt=CHECK_EDGES + endpoint_instruction if snippets is not None else VERIFY,
            indexes=indexes,
            inputs=snippets,
            context=context,
        )
        findings: list[Finding] = []
        expected = {c.claim_id for c in claims}
        if any(v.claim_id not in expected for v in votes.verdicts):
            findings.append(Finding(stage="protocol", detail="Unknown verdict ID."))

        resolve: Callable[[Anchor], Anchor | None] = (
            (lambda anchor: self._evidence.anchor(anchor=anchor, indexes=indexes))
            if snippets is None
            else partial(self._evidence.snippet_anchor, indexes=indexes, inputs=snippets)
        )

        return [
            FieldVerificationPolicy.assess(
                claim=c, votes=votes.verdicts, stage=stage, resolve=resolve
            )
            for c in claims
        ], findings

    def binding_key(self, *, claim: IdentifiedClaim) -> str:
        """Derive the stable verification key for the exact endpoint binding."""
        if not isinstance(claim, BoundClaim) or claim.subject is None or claim.object is None:
            raise InferenceError(message="Use a directed claim with two exact participants.")

        return Hashing.hash_json(
            value=(
                endpoint_contract.VERSION,
                claim.claim_id,
                self._state.approved_keys.get(claim.source or "", claim.source),
                self._state.approved_keys.get(claim.target or "", claim.target),
                claim.subject.id,
                claim.object.id,
                claim.meaning,
                claim.modality,
                evidence_binding.EvidenceBindingPolicy.qualifier_paths(claim.qualifiers),
            )
        ).value

    async def _grade_stable_endpoints(
        self,
        *,
        claims: list[IdentifiedClaim],
        indexes: list[int],
        context: dict[str, object],
        review: _EndpointReview,
    ) -> tuple[list[Assessment], list[Finding]]:
        """Verify endpoint identities and roles against the captured binding contract."""
        result = await self._inference.call(
            stage=DiscoveryStage.ENDPOINTS,
            schema=EndpointVerdicts,
            prompt=aggregate_verification.CHECK_EDGES
            + review.instruction
            + evidence_binding.CHECK
            + endpoint_contract.VERIFY_ENDPOINTS,
            indexes=indexes,
            inputs=review.snippets,
            context=context,
        )
        by_claim: dict[str, list[EndpointVerdict]] = defaultdict(list)
        for verdict in result.verdicts:
            by_claim[verdict.claim_id].append(verdict)

        expected = {claim.claim_id for claim in claims}
        findings = (
            [Finding(stage="protocol", detail="Unknown endpoint verdict claim ID.")]
            if by_claim.keys() - expected
            else []
        )

        return [
            self._assess_stable_endpoint(
                claim=claim,
                votes=by_claim[claim.claim_id],
                indexes=indexes,
                snippets=review.snippets,
            )
            for claim in claims
        ], findings

    def _assess_stable_endpoint(
        self,
        *,
        claim: IdentifiedClaim,
        votes: Sequence[EndpointVerdict],
        indexes: list[int],
        snippets: list[InferenceInput],
    ) -> Assessment:
        """Combine the proposed endpoint findings with the exact retained evidence."""
        assessment = Assessment(
            stage="endpoints",
            claim_id=claim.claim_id,
            meaning=claim.meaning,
            verdict=None,
            status="invalid",
            detail="The endpoint verdict is missing, duplicated, or identifies an earlier binding.",
        )
        if len(votes) != 1 or votes[0].binding_key != self.binding_key(claim=claim):
            return assessment

        vote = votes[0]
        if vote.status != "supported":
            assessment.status = vote.status
            assessment.detail = "The directed endpoint check did not support this relationship."
            return assessment

        resolved = [
            self._evidence.snippet_anchor(anchor, indexes, snippets) for anchor in vote.evidence
        ]
        evidence = [anchor for anchor in resolved if anchor is not None]
        if (
            len(evidence) != len(resolved)
            or not isinstance(claim, BoundClaim)
            or not self._evidence.supports_participants(claim=claim, evidence=evidence)
        ):
            assessment.detail = (
                "The verdict did not cite exact evidence for both bound participants."
            )
            return assessment

        self._state.endpoint_evidence[claim.claim_id] = evidence
        assessment.status = "supported"
        assessment.detail = "The cited source supports the verified directed binding."

        return assessment

    async def repair(self, state: _State) -> _State:
        """Verify corrections for batches with insufficient evidence or mismatched roles."""
        return {
            "batches": await StageHelpers.complete_batches(
                self.repair_batch(batch, i) for i, batch in enumerate(state["batches"])
            )
        }

    async def repair_batch(self, batch: BatchResult, number: int) -> BatchResult:
        """Repair one batch without dropping its admitted evidence."""
        disputed = {f.claim_id: f.detail for f in batch.findings if f.stage == "semantic"}
        originals = {c.claim_id: c for c in batch.candidates if c.claim_id in disputed}
        if not originals:
            return batch

        result = batch.model_copy(deep=True)
        repairs = await self._repairs(result, originals, disputed)
        if not repairs:
            return result

        checked = await self.check(
            BatchResult(passages=batch.passages, candidates=repairs), number, stage="repair"
        )
        result.candidates.extend(repairs)
        result.accepted.extend(checked.accepted)
        result.findings.extend(checked.findings)
        result.assessments.extend(checked.assessments)

        return result

    async def _repairs(
        self,
        batch: BatchResult,
        originals: dict[str, IdentifiedClaim],
        disputed: dict[str | None, str],
    ) -> list[IdentifiedClaim]:
        # Candidate citations use the global inventory. Frame every anchor for this request.
        """Apply and verify the provider's bounded set of proposed repairs."""
        indexes = list(
            dict.fromkeys(
                [
                    *(
                        self.verification_passages(batch)
                        if self._state.uses_mention_table
                        else batch.passages
                    ),
                    *(
                        a.citation
                        for c in originals.values()
                        for q in (c, *c.conditions, *c.exceptions)
                        for a in q.evidence
                    ),
                ]
            )
        )
        local_claims = [StageHelpers.local_claim(claim, indexes) for claim in originals.values()]
        repairs: list[IdentifiedClaim] = []
        for start in range(0, len(local_claims), _VERIFICATION_GROUP):
            group = local_claims[start : start + _VERIFICATION_GROUP]
            context: dict[str, object] = {
                "disputed_claims": [
                    {"claim": c.model_dump(), "finding": disputed[c.claim_id]} for c in group
                ]
            }
            if self._state.uses_mention_table:
                instructions = evidence_binding.MINING
                if self._state.stable_binding:
                    instructions += endpoint_contract.MINING

                rows_bound = await self._inference.call(
                    stage=DiscoveryStage.REPAIR,
                    schema=BoundRepairs,
                    prompt=REPAIR
                    + EXTRACT
                    + instructions
                    + PromptLoader.read(name="fragments/repair-identity.md"),
                    indexes=indexes,
                    context=context,
                )
                counts = Counter(row.claim_id for row in rows_bound.claims)
                requested = {row.claim_id: row for row in group}
                for row, (_, bound, detail) in zip(
                    rows_bound.claims,
                    self._evidence.bind(rows=rows_bound, indexes=indexes),
                    strict=True,
                ):
                    prior = requested.get(row.claim_id)
                    if (
                        bound is None
                        or detail is not None
                        or prior is None
                        or counts[row.claim_id] != 1
                        or (bound.kind, bound.name) != (prior.kind, prior.name)
                    ):
                        batch.findings.append(
                            Finding(
                                stage="repair",
                                claim_id=row.claim_id if prior is not None else None,
                                detail="Unattributable repair or unresolved source occurrence.",
                            )
                        )
                    else:
                        repairs.append(bound)
                continue

            rows = await self._inference.call(
                stage=DiscoveryStage.REPAIR,
                schema=Repairs,
                prompt=REPAIR + EXTRACT,
                indexes=indexes,
                context=context,
            )
            for original in group:
                matches = [row for row in rows.claims if row.claim_id == original.claim_id]
                if len(matches) == 1 and (matches[0].kind, matches[0].name) == (
                    original.kind,
                    original.name,
                ):
                    resolved = self._evidence.resolve(matches[0], indexes)
                    if resolved is not None:
                        repairs.append(resolved)

        return repairs
