"""Recover only previously held aggregate relationships from their pinned evidence."""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.policies.coverage.omission_windows_policy import (
    OmissionWindowsPolicy,
)
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
from domain_kernel.discovery.application.schemas.held.held_claim import HeldClaim
from domain_kernel.discovery.application.schemas.held.recovered_edge import RecoveredEdge
from domain_kernel.discovery.application.schemas.omissions.window import Window
from domain_kernel.discovery.application.state.claim_graph import AMBIGUOUS_ENDPOINT, ClaimGraph
from domain_kernel.discovery.application.value_objects.endpoint import _Endpoint
from domain_kernel.discovery.application.value_objects.held_endpoint_candidate import (
    HeldEndpointCandidate,
)
from domain_kernel.shared.domain.policies.lookup_naming_policy import LOOKUP_NAME_PATTERN
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
    from domain_kernel.discovery.application.schemas.held.endpoint_choice import EndpointChoice
    from domain_kernel.discovery.application.schemas.held.recovery import Recovery
    from domain_kernel.discovery.application.schemas.held.repair_choice import RepairChoice


VERSION = "held-endpoint-repair-v2"
LIMIT = 8
OUTPUT_TOKENS = 8192
PROMPT = PromptLoader.read(name="endpoints/repair-held.md")

HOLD_REASONS = frozenset(
    {
        AMBIGUOUS_ENDPOINT,
        "Unresolved endpoint; keep for review.",
    }
)


_MAX_ROW_EXCERPT = 2048
_MAX_SENTENCE_EXCERPT = 1024


class HeldEndpointsPolicy:
    """Track and recover claims whose endpoints need more evidence."""

    @staticmethod
    def assembly_holds(
        *, graph: ClaimGraph, batches: Iterable[BatchResult]
    ) -> dict[str, HeldClaim]:
        """Collect verified relationships excluded for unresolved endpoint choices."""
        accepted = {claim.claim_id: claim for batch in batches for claim in batch.accepted}
        return {
            finding.claim_id: HeldClaim(claim=accepted[finding.claim_id], reason=finding.detail)
            for finding in graph.findings
            if finding.detail in HOLD_REASONS
            and finding.claim_id in accepted
            and accepted[finding.claim_id].kind == "relationship"
        }

    @staticmethod
    def cites_local_endpoints(
        *,
        claim: IdentifiedClaim,
        concepts: Sequence[IdentifiedClaim],
        inputs: Sequence[InferenceInput],
    ) -> bool:
        """Find one cited sentence or row witnessing all of the selected local concepts."""
        witnesses: set[tuple[int, str]] = set()
        for anchor in claim.evidence:
            part = inputs[anchor.citation - 1]
            span = HeldEndpointsPolicy.containing_span(
                text=part.text, quote=anchor.quote, row=part.is_table
            )
            if span is None or (not part.is_table and re.search(r"[.!?](?=\s)|\n", span)):
                continue

            if all(
                any(
                    a.citation == anchor.citation
                    and a.quote in span
                    and part.text.count(a.quote) == 1
                    for a in concept.evidence
                )
                for concept in concepts
            ):
                witnesses.add((anchor.citation, span))

        return len(witnesses) == 1

    @staticmethod
    def _term(text: str) -> str:
        """Normalize a held endpoint name for evidence comparison."""
        return "-".join(re.findall(r"[^\W_]+", text.casefold()))

    @staticmethod
    def candidates(
        *,
        graph: ClaimGraph,
        approved: Sequence[tuple[str, str, str, tuple[str, ...]]],
        aliases: Mapping[str, str],
    ) -> tuple[HeldEndpointCandidate, ...]:
        """Map source occurrences to the same concept names as the aggregate projection."""
        names = ClaimGraph.proposal_names(claims=graph.claims)
        return (
            *(
                HeldEndpointCandidate(key=key, name=name, meaning=meaning, terms=(name, *terms))
                for name, key, meaning, terms in approved
            ),
            *(
                HeldEndpointCandidate(
                    key=c.claim_id,
                    name=names[c.claim_id],
                    meaning=c.meaning,
                    terms=(
                        c.name,
                        c.title,
                        *(old for old, new in aliases.items() if new == c.name),
                    ),
                    evidence=tuple(c.evidence),
                )
                for c in graph.claims
                if c.kind == "concept"
            ),
        )

    @staticmethod
    def relevant(
        *, held: Sequence[HeldClaim], inventory: Sequence[HeldEndpointCandidate]
    ) -> tuple[HeldEndpointCandidate, ...]:
        """Select only concepts whose labels occur in the held claims' references or evidence."""
        keys = {
            HeldEndpointsPolicy._term(name)
            for item in held
            for name in (item.claim.source, item.claim.target)
            if name
        }
        quotes = [
            f"-{HeldEndpointsPolicy._term(anchor.quote)}-"
            for item in held
            for anchor in item.claim.evidence
        ]
        return tuple(
            c
            for c in inventory
            if any(
                (term := HeldEndpointsPolicy._term(label))
                and (term in keys or any(f"-{term}-" in quote for quote in quotes))
                for label in c.terms
            )
        )

    @staticmethod
    def _occurrence(
        *, claim: IdentifiedClaim, quote: str, inputs: Sequence[InferenceInput]
    ) -> Anchor | None:
        """Identify the exact held relationship occurrence within the issued evidence."""
        quote = ClaimExtractionPolicy.normalized(quote)
        if not quote:
            return None
        # Recover the exact casing and spacing from an issued whole-word clause.
        expression = r"(?<!\w)" + r"\s+".join(map(re.escape, quote.split())) + r"(?!\w)"
        spans: dict[tuple[int, int, int], Anchor] = {}
        for issued in claim.evidence:
            text = inputs[issued.citation - 1].text
            clause = r"\s+".join(map(re.escape, issued.quote.split()))
            for match in re.finditer(clause, text):
                for part in re.finditer(expression, match[0], re.IGNORECASE):
                    spans[
                        issued.citation, match.start() + part.start(), match.start() + part.end()
                    ] = Anchor(citation=issued.citation, quote=part[0])

        return next(iter(spans.values())) if len(spans) == 1 else None

    @staticmethod
    def expand_evidence(
        *, claim: IdentifiedClaim, inputs: Sequence[InferenceInput]
    ) -> IdentifiedClaim:
        """Add the uniquely containing sentence or captured row as exact evidence."""
        anchors = list(claim.evidence)
        for issued in claim.evidence:
            part = inputs[issued.citation - 1]
            excerpt = HeldEndpointsPolicy.containing_span(
                text=part.text, quote=issued.quote, row=part.is_table
            )
            if excerpt is not None:
                anchor = Anchor(citation=issued.citation, quote=excerpt)
                if anchor not in anchors:
                    anchors.append(anchor)

        return claim.model_copy(update={"evidence": anchors})

    @staticmethod
    def containing_span(*, text: str, quote: str, row: bool) -> str | None:
        """Reopen the uniquely containing sentence or canonical table row."""
        matches = list(re.finditer(r"\s+".join(map(re.escape, quote.split())), text))
        if len(matches) != 1:
            return None

        if row:
            match = matches[0]
            return next(
                (
                    text[w.start : w.end]
                    for w in OmissionWindowsPolicy.table_windows(
                        text=text, window=Window(citation=1, start=0, end=len(text))
                    )
                    if w.start <= match.start() < match.end() <= w.end
                    and w.end - w.start <= _MAX_ROW_EXCERPT
                ),
                None,
            )

        match = matches[0]
        boundaries = list(re.finditer(r"[.!?](?=\s|$)|\n", text))
        start = max((m.end() for m in boundaries if m.end() <= match.start()), default=0)
        end = next((m.end() for m in boundaries if m.end() >= match.end()), len(text))

        return text[start:end].strip() if end - start <= _MAX_SENTENCE_EXCERPT else None

    @staticmethod
    def _witnessed(
        *, claim: IdentifiedClaim, candidate: HeldEndpointCandidate, quote: Anchor
    ) -> bool:
        """Check whether the issued evidence includes the candidate's exact quotation."""
        return any(
            anchor.citation == quote.citation
            and any(
                edge.citation == anchor.citation
                and ClaimExtractionPolicy.normalized(anchor.quote)
                == ClaimExtractionPolicy.normalized(edge.quote)
                for edge in claim.evidence
            )
            for anchor in candidate.evidence
        )

    @staticmethod
    def _endpoint(
        *,
        claim: IdentifiedClaim,
        name: str,
        choice: EndpointChoice | None,
        inventory: Sequence[HeldEndpointCandidate],
        inputs: Sequence[InferenceInput],
    ) -> _Endpoint | None:
        """Bind one held endpoint to a verified concept occurrence."""
        term = HeldEndpointsPolicy._term(name)
        known = [c for c in inventory if term in map(HeldEndpointsPolicy._term, c.terms)]
        if not known and choice is None:
            return None

        if choice is not None:
            quotes = (choice.quote,)
        else:
            quotes = tuple(
                dict.fromkeys(
                    label
                    for c in known
                    for label in c.terms
                    if HeldEndpointsPolicy._term(label) == term
                )
            )

        anchors = [
            a
            for quote in quotes
            if (
                a := HeldEndpointsPolicy._occurrence(
                    claim=claim,
                    quote=quote.replace("-", " ") if choice is None else quote,
                    inputs=inputs,
                )
            )
            is not None
        ]
        if not anchors:
            return None

        anchor = anchors[0]
        matched = [
            c
            for c in known
            if HeldEndpointsPolicy._term(anchor.quote) in map(HeldEndpointsPolicy._term, c.terms)
        ]
        if len(matched) > 1:
            matched = [
                c
                for c in matched
                if HeldEndpointsPolicy._witnessed(claim=claim, candidate=c, quote=anchor)
            ]

        if len(matched) == 1:
            candidate = matched[0]
            if (choice is None or choice.key == candidate.key) and sum(
                c.name == candidate.name for c in inventory
            ) == 1:
                return _Endpoint(name=candidate.name, meaning=candidate.meaning, anchor=anchor)

        if (
            known
            or choice is None
            or choice.key is not None
            or HeldEndpointsPolicy._term(anchor.quote) != term
        ):
            return None

        proposed_name = f"concept-{name}" if name[0].isdigit() else name
        if re.fullmatch(LOOKUP_NAME_PATTERN, proposed_name) is None or any(
            c.name == proposed_name for c in inventory
        ):
            return None

        concept = IdentifiedClaim(
            claim_id=Hashing.hash_json(
                value=["held-concept", name, anchor.citation, anchor.quote]
            ).value,
            kind="concept",
            name=proposed_name,
            title=anchor.quote,
            meaning=anchor.quote,
            source=None,
            target=None,
            evidence=[anchor],
            conditions=[],
            exceptions=[],
        )

        return _Endpoint(
            name=proposed_name, meaning=concept.meaning, anchor=anchor, concept=concept
        )

    @staticmethod
    def resolve(
        *,
        held: Sequence[HeldClaim],
        choices: Sequence[RepairChoice],
        inventory: Sequence[HeldEndpointCandidate],
        inputs: Sequence[InferenceInput],
    ) -> dict[str, RecoveredEdge]:
        """Bind both ordered roles while leaving all original claim fields intact."""
        counts = Counter(c.index for c in choices)
        by_index = {c.index: c for c in choices if counts[c.index] == 1}
        result: dict[str, RecoveredEdge] = {}
        for index, item in enumerate(held):
            if counts[index] > 1:
                continue

            choice = by_index.get(index)
            claim = item.claim
            if claim.source is None or claim.target is None:
                continue

            source = HeldEndpointsPolicy._endpoint(
                claim=claim,
                name=claim.source,
                choice=choice.source if choice else None,
                inventory=inventory,
                inputs=inputs,
            )
            target = HeldEndpointsPolicy._endpoint(
                claim=claim,
                name=claim.target,
                choice=choice.target if choice else None,
                inventory=inventory,
                inputs=inputs,
            )
            if source is None or target is None or source.name == target.name:
                continue

            edge = claim.model_copy(
                update={
                    "source": source.name,
                    "target": target.name,
                    "evidence": list(
                        {
                            (a.citation, a.quote): a
                            for a in (*claim.evidence, source.anchor, target.anchor)
                        }.values()
                    ),
                }
            )
            result[claim.claim_id] = RecoveredEdge(
                edge=edge,
                concepts=[e.concept for e in (source, target) if e.concept is not None],
                source_meaning=source.meaning,
                target_meaning=target.meaning,
            )

        return result

    @staticmethod
    def admit(*, graph: ClaimGraph, repaired: Sequence[RecoveredEdge]) -> list[RecoveredEdge]:
        """Accept additions that cannot change an existing proposal or duplicate an assertion."""
        names = ClaimGraph.proposal_names(claims=graph.claims)
        concepts = {name: identity for identity, name in names.items()}
        existing = {
            HeldEndpointsPolicy._edge_key(claim)
            for claim in graph.claims
            if claim.kind == "relationship"
        }
        result: list[RecoveredEdge] = []
        for item in repaired:
            key = HeldEndpointsPolicy._edge_key(item.edge)
            if key in existing or any(
                concepts.get(c.name, c.claim_id) != c.claim_id for c in item.concepts
            ):
                continue

            result.append(item)
            existing.add(key)
            concepts.update({c.name: c.claim_id for c in item.concepts})

        return result

    @staticmethod
    def _edge_key(claim: IdentifiedClaim) -> tuple[object, ...]:
        """Identify a held edge independently of its projected display name."""
        return (
            claim.name,
            claim.source,
            claim.target,
            claim.meaning,
            tuple(q.text for q in claim.conditions),
            tuple(q.text for q in claim.exceptions),
        )

    @staticmethod
    def append_overlay(
        *,
        recovery: Recovery,
        rows: list[IdentifiedClaim],
        names: dict[str, str],
        origins: dict[str, list[str]],
    ) -> None:
        """Project recovered rows without changing baseline names or endpoint identities."""
        for item in recovery.recovered:
            for concept in item.concepts:
                if concept.claim_id not in names:
                    rows.append(concept)
                    names[concept.claim_id] = concept.name
                    origins[concept.claim_id] = [concept.claim_id]

        for item in recovery.recovered:
            origins[item.edge.claim_id] = [item.edge.claim_id]

        HeldEndpointsPolicy.append_relationships(
            edges=(item.edge for item in recovery.recovered), rows=rows, names=names
        )

    @staticmethod
    def append_relationships(
        *, edges: Iterable[IdentifiedClaim], rows: list[IdentifiedClaim], names: dict[str, str]
    ) -> None:
        """Give appended relationships unique names while preserving the existing projection."""
        reserved = set(names.values())
        for edge in edges:
            name = edge.name
            if name in reserved:
                digest = Hashing.hash_json(
                    value=[edge.claim_id, edge.source, edge.target]
                ).value.removeprefix("sha256:")
                name = f"{name}-scope-{digest[:16]}"
                while name in reserved:
                    name = f"assertion-{name}"

            rows.append(edge)
            names[edge.claim_id] = name
            reserved.add(name)
