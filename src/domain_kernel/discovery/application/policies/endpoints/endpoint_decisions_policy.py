"""Conservative occurrence proof and routing for Decisions endpoint checks."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import TYPE_CHECKING

from pydantic import ValidationError

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.claims import scope_shadow_policy as scope_shadow
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.policies.endpoints import (
    held_endpoints_policy as held_endpoints,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.decisions.audit import Audit
from domain_kernel.discovery.application.schemas.decisions.choice import _Choice
from domain_kernel.discovery.application.schemas.decisions.route import Route
from domain_kernel.discovery.application.settings.endpoint_decision_settings import MODEL, THRESHOLD
from domain_kernel.discovery.application.value_objects.endpoint_decision_candidate import (
    EndpointDecisionCandidate,
)
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.json_value import JsonValue  # noqa: TC001 - Pydantic resolves Reply.

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.decisions.reply import Reply
    from domain_kernel.discovery.application.state.claim_graph import ClaimGraph


LABELS = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE")
_ROUNDING = 0.015001
_MAX_SENTENCE_BYTES = 512
_SCOPE_WORDS = [
    "no",
    "not",
    "never",
    "unless",
    "except",
    "if",
    "when",
    "only",
    "may",
    "might",
    "could",
    "should",
    "must",
    "would",
    "can",
    "shall",
    "will",
    "and",
    "or",
    "both",
    "all",
    "every",
    "some",
    "during",
    "before",
    "after",
    "although",
    "despite",
]
_QUALIFIED = re.compile(rf"\b(?:{'|'.join(_SCOPE_WORDS)})\b", re.IGNORECASE)
_ARTICLE = r"(?:(?:the|a|an)\s+)?"
_VERB = r"(?P<verb>[^\W\d_]+)"
_NON_ACTION = frozenset(
    {"is", "are", "was", "were", "be", "been", "of", "in", "with", "to", "for", "from", "by", "as"}
)


class EndpointDecisionsPolicy:
    """Plan and decode decisions for exact endpoint occurrences."""

    @staticmethod
    def _bare(text: str) -> str:
        """Normalize a designation before testing the exact occurrence."""
        return ClaimExtractionPolicy.normalized(text).rstrip(".").casefold()

    @staticmethod
    def _mention(name: str) -> str:
        """Build the quoted designation used in an endpoint check."""
        return r"\s+".join(map(re.escape, name.split("-")))

    @staticmethod
    def _simple_roles(*, claim: IdentifiedClaim, quote: str) -> re.Match[str] | None:
        """Match the supported subject and object roles in one cited sentence."""
        if claim.source is None or claim.target is None or claim.source == claim.target:
            return None

        source, target = (
            EndpointDecisionsPolicy._mention(claim.source),
            EndpointDecisionsPolicy._mention(claim.target),
        )
        match = re.fullmatch(
            rf"{_ARTICLE}(?P<actor>{source})\s+{_VERB}\s+{_ARTICLE}(?P<object>{target})\.?",
            quote,
            flags=re.IGNORECASE,
        )
        if match is None or match["verb"].casefold() in _NON_ACTION:
            return None

        if EndpointDecisionsPolicy._bare(claim.title) not in {
            match["verb"].casefold(),
            EndpointDecisionsPolicy._bare(quote),
        }:
            return None

        if any(
            len(re.findall(rf"(?<!\w){term}(?!\w)", quote, re.IGNORECASE)) != 1
            for term in (source, target)
        ):
            return None

        return match

    @staticmethod
    def _definition_witness(
        *, concept: IdentifiedClaim, citation: int, span: tuple[int, int], text: str, quote: str
    ) -> bool:
        # A richer or separately scoped definition requires interpretation by the endpoint verifier.
        """Identify the exact definition evidence used to justify a participant."""
        if concept.conditions or concept.exceptions or _QUALIFIED.search(concept.meaning):
            return False

        label = rf"{_ARTICLE}{EndpointDecisionsPolicy._mention(concept.name)}"
        if re.fullmatch(label, EndpointDecisionsPolicy._bare(concept.title)) is None:
            return False

        if (
            EndpointDecisionsPolicy._bare(concept.meaning) != EndpointDecisionsPolicy._bare(quote)
            and re.fullmatch(label, EndpointDecisionsPolicy._bare(concept.meaning)) is None
        ):
            return False

        for anchor in concept.evidence:
            if anchor.citation != citation:
                continue

            exact = evidence_binding.EvidenceBindingPolicy.exact_quote(
                text=text, quote=anchor.quote
            )
            if exact is not None and (start := text.find(exact)) <= span[0] < span[
                1
            ] <= start + len(exact):
                return True

        return False

    @staticmethod
    def _candidate(
        *,
        claim: IdentifiedClaim,
        inputs: Sequence[InferenceInput],
        concepts: dict[str, IdentifiedClaim],
    ) -> EndpointDecisionCandidate | None:
        """Build a decision candidate only when its source occurrence is unambiguous."""
        if len(claim.evidence) != 1 or not claim.source or not claim.target:
            return None

        source, target = concepts.get(claim.source), concepts.get(claim.target)
        anchor = claim.evidence[0]
        if source is None or target is None or not 1 <= anchor.citation <= len(inputs):
            return None

        part = inputs[anchor.citation - 1]
        exact = (
            None
            if part.is_table
            else held_endpoints.HeldEndpointsPolicy.containing_span(
                text=part.text, quote=anchor.quote, row=False
            )
        )
        if (
            exact is None
            or len(exact.encode()) > _MAX_SENTENCE_BYTES
            or _QUALIFIED.search(exact)
            or EndpointDecisionsPolicy._bare(claim.meaning) != EndpointDecisionsPolicy._bare(exact)
        ):
            return None

        match = EndpointDecisionsPolicy._simple_roles(claim=claim, quote=exact)
        if match is None:
            return None

        start = part.text.index(exact)
        left = (start + match.start("actor"), start + match.end("actor"))
        right = (start + match.start("object"), start + match.end("object"))
        if not all(
            EndpointDecisionsPolicy._definition_witness(
                concept=concept, citation=anchor.citation, span=span, text=part.text, quote=exact
            )
            for concept, span in ((source, left), (target, right))
        ):
            return None

        return EndpointDecisionCandidate(
            claim=claim,
            source=source,
            target=target,
            quote=exact,
            passage=part,
            spans=(left, right),
        )

    @staticmethod
    def plan(
        *,
        graph: ClaimGraph,
        batches: Sequence[BatchResult],
        inputs: Sequence[InferenceInput],
        blocked_names: set[str],
    ) -> tuple[Audit, list[EndpointDecisionCandidate]]:
        """Select only unchanged aggregate claims with independently pinned endpoint definitions."""
        accepted = {row.claim_id: row for batch in batches for row in batch.accepted}
        repaired = {
            a.claim_id for batch in batches for a in batch.assessments if a.stage == "repair"
        }
        named = Counter(row.name for row in graph.claims if row.kind == "concept")
        concepts = {
            row.name: row
            for row in graph.claims
            if row.kind == "concept"
            and named[row.name] == 1
            and row.claim_id not in repaired
            and len(graph.origins[row.claim_id]) == 1
            and not isinstance(row, BoundClaim)
        }
        routes: list[Route] = []
        candidates: list[EndpointDecisionCandidate] = []
        for row in graph.claims:
            if row.kind != "relationship":
                continue

            candidate = None
            if (
                row.claim_id in repaired
                or len(graph.origins[row.claim_id]) != 1
                or row != accepted[row.claim_id]
            ):
                reason = "changed_or_repaired"
            elif (
                isinstance(row, BoundClaim)
                or row.conditions
                or row.exceptions
                or _QUALIFIED.search(row.meaning)
            ):
                reason = "qualified_or_specialized"
            elif row.source in blocked_names or row.target in blocked_names:
                reason = "alias_or_external_endpoint"
            elif scope_shadow.ScopeShadowPolicy.inspect(rows=[row], inputs=inputs).findings:
                reason = "scope_finding"
            else:
                candidate = EndpointDecisionsPolicy._candidate(
                    claim=row, inputs=inputs, concepts=concepts
                )
                reason = "endpoint_proof_required" if candidate is None else "eligible"

            routes.append(
                EndpointDecisionsPolicy._route(
                    claim=row, inputs=inputs, reason=reason, candidate=candidate
                )
            )
            if candidate is not None:
                candidates.append(candidate)

        return Audit(routes=routes), candidates

    @staticmethod
    def _route(
        *,
        claim: IdentifiedClaim,
        inputs: Sequence[InferenceInput],
        reason: str,
        candidate: EndpointDecisionCandidate | None,
    ) -> Route:
        """Record which endpoint decision path applies to the exact occurrence."""
        ids = tuple(
            dict.fromkeys(
                item.id.value
                for anchor in claim.evidence
                if 1 <= anchor.citation <= len(inputs)
                for item in inputs[anchor.citation - 1].evidence
            )
        )
        return Route(
            claim_id=claim.claim_id,
            evidence_ids=ids,
            reason=reason,
            citation=None if candidate is None else candidate.claim.evidence[0].citation,
            quote_digest=None
            if candidate is None
            else Hashing.hash_bytes(content=candidate.quote.encode()).value,
            endpoint_claim_ids=None
            if candidate is None
            else (candidate.source.claim_id, candidate.target.claim_id),
            endpoint_spans=None if candidate is None else candidate.spans,
        )

    @staticmethod
    def body(candidates: Sequence[EndpointDecisionCandidate], /) -> dict[str, JsonValue]:
        """Build the tested per-ID choice template over deduplicated source quotes."""
        quotes: dict[str, str] = {}
        passages: dict[str, JsonValue] = {}
        claims: dict[str, JsonValue] = {}
        questions: list[JsonValue] = []
        for candidate in candidates:
            row = candidate.claim
            reference = quotes.setdefault(candidate.quote, f"p{len(quotes) + 1}")
            passages[reference] = candidate.quote
            claims[row.claim_id] = {
                "subject": row.source,
                "predicate": row.title,
                "object": row.target,
                "qualifiers": [],
                "evidence": [reference],
            }
            questions.append(
                {
                    "type": "choice",
                    "name": row.claim_id,
                    "instructions": PromptLoader.render(
                        name="endpoints/decision.md",
                        values={"claim_id": row.claim_id, "statement": row.meaning},
                    ),
                    "choices": [{"value": label} for label in LABELS],
                }
            )

        return {
            "model": MODEL,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_json", "data": {"passages": passages, "claims": claims}}
                    ],
                }
            ],
            "questions": questions,
        }

    @staticmethod
    def outcomes(*, reply: Reply, ids: Sequence[str]) -> dict[str, tuple[str, float | None]]:
        """Never infer support from a missing, malformed or non-supporting answer."""
        if reply.status != "ok":
            return dict.fromkeys(ids, (reply.status, None))

        indexed: dict[str, list[JsonValue]] = defaultdict(list)
        for answer in reply.answers:
            if isinstance(answer, dict) and isinstance(name := answer.get("name"), str):
                indexed[name].append(answer)

        return {claim_id: EndpointDecisionsPolicy._outcome(indexed[claim_id]) for claim_id in ids}

    @staticmethod
    def _outcome(answers: list[JsonValue], /) -> tuple[str, float | None]:
        """Decode one label and its confidence from the provider decision."""
        if len(answers) != 1:
            return ("ambiguous_answer" if answers else "missing_answer"), None

        answer = answers[0]
        if isinstance(answer, dict) and answer.get("type") == "refusal":
            return "refused", None

        try:
            choice = _Choice.model_validate(answer)
        except ValidationError:
            return "malformed_answer", None

        distribution = {p.value: p.probability for p in choice.probabilities}
        if (
            Counter(p.value for p in choice.probabilities) != Counter(LABELS)
            or abs(sum(distribution.values()) - 1) > _ROUNDING
        ):
            return "malformed_answer", None

        score = distribution["SUPPORTED"]
        if choice.choice != "SUPPORTED":
            return "non_supporting_choice", score

        return ("supported" if score >= THRESHOLD else "below_threshold"), score
