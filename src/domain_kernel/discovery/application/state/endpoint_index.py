"""Discovery endpoint index."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.endpoints.endpoint_vocabulary_policy import (
    _CLAUSE,
    _CONTRARY_IDENTITY,
    _DECLARATION,
    _FIRST_PERSON,
    _MAX_CLAUSE_CONCEPTS,
    _NAMED_IDENTITY,
    _SHARED_NAMES,
    _UNASSERTED_IDENTITY,
    EndpointVocabularyPolicy,
)
from domain_kernel.discovery.application.policies.evidence.evidence_binding_policy import (
    EvidenceBindingPolicy,
)
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.mention_input import MentionInput
from domain_kernel.discovery.application.value_objects.indexed_concept import _IndexedConcept

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.claims.located_mention import LocatedMention
    from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias


class EndpointIndex:
    """Resolve candidate endpoint designations within one pinned evidence inventory."""

    def __init__(self, *, inputs: Sequence[InferenceInput]) -> None:
        """Index only the captured source passages supplied to this operation."""
        self.inputs: tuple[InferenceInput, ...] = tuple(inputs)
        self.clauses: tuple[Anchor, ...] = tuple(
            Anchor(citation=index, quote=match[0].strip())
            for index, part in enumerate(inputs, 1)
            for match in _CLAUSE.finditer(part.text)
            if match[0].strip()
        )
        self.narrators: tuple[tuple[Anchor, str], ...] = tuple(
            (anchor, EndpointVocabularyPolicy.words(match["role"]))
            for anchor in self.clauses
            if (match := _DECLARATION.match(anchor.quote)) is not None
        )
        self.declarations: tuple[tuple[Anchor, str, str, str], ...] = tuple(
            (
                anchor,
                EndpointVocabularyPolicy.words(match["first"]),
                EndpointVocabularyPolicy.words(match["second"]),
                EndpointVocabularyPolicy.words(match["referent"]),
            )
            for anchor in self.clauses
            if (match := _SHARED_NAMES.fullmatch(anchor.quote)) is not None
            and any(
                EvidenceBindingPolicy.identity_clauses(
                    quote=anchor.quote,
                    first=(EndpointVocabularyPolicy.words(match["first"]),),
                    second=(EndpointVocabularyPolicy.words(match["second"]),),
                )
            )
        )

    def part(self, index: int) -> InferenceInput:
        """Read one issued passage by its one-based reference."""
        return self.inputs[index - 1]

    def concepts(self, *, claims: Sequence[IdentifiedClaim]) -> dict[str, _IndexedConcept]:
        """Collect concept labels and identifiers genuinely present in their evidence."""
        return {
            claim.name: _IndexedConcept(
                name=claim.name,
                terms=EndpointVocabularyPolicy.terms(name=claim.name, title=claim.title),
                identifiers=frozenset(
                    EndpointVocabularyPolicy.identifiers(claim.title + " " + claim.name)
                    & {
                        value
                        for evidence in claim.evidence
                        for value in EndpointVocabularyPolicy.identifiers(evidence.quote)
                    }
                ),
                sources=frozenset(
                    self.part(anchor.citation).evidence[0].source for anchor in claim.evidence
                ),
            )
            for claim in claims
        }

    def aliases(
        self, *, claims: Sequence[IdentifiedClaim], asserted_only: bool = False
    ) -> dict[str, VerifiedAlias]:
        """Resolve only compatible concepts joined by an explicit witnessed declaration."""
        candidates = {claim.name: claim for claim in claims}
        terms = self.concepts(claims=claims)
        pairs: dict[str, dict[str, Anchor]] = defaultdict(dict)
        for clause in self.clauses:
            if asserted_only and _UNASSERTED_IDENTITY.search(clause.quote):
                continue

            self._index_clause(clause=clause, terms=terms, pairs=pairs, asserted_only=asserted_only)

        conflicts = (
            self._identity_conflicts(terms=terms, names=pairs.keys()) if asserted_only else None
        )

        return EndpointVocabularyPolicy.alias_groups(
            claims=candidates, concepts=terms, pairs=pairs, conflicts=conflicts
        )

    def _identity_conflicts(
        self, *, terms: Mapping[str, _IndexedConcept], names: Collection[str]
    ) -> set[frozenset[str]]:
        """Find witnessed clauses that distinguish the proposed aliases."""
        conflicts: set[frozenset[str]] = set()
        for clause in self.clauses:
            if not _CONTRARY_IDENTITY.search(clause.quote):
                continue

            text = f" {EndpointVocabularyPolicy.words(clause.quote)} "
            source = self.part(clause.citation).evidence[0].source
            visible = [
                name
                for name in names
                if source in terms[name].sources
                and any(f" {term} " in text for term in terms[name].terms)
            ]
            conflicts.update(frozenset(pair) for pair in combinations(visible, 2))

        return conflicts

    def _index_clause(
        self,
        *,
        clause: Anchor,
        terms: Mapping[str, _IndexedConcept],
        pairs: dict[str, dict[str, Anchor]],
        asserted_only: bool,
    ) -> None:
        """Index candidate aliases supported by an asserted identity clause."""
        label = f" {EndpointVocabularyPolicy.words(clause.quote)} "
        if not any(
            marker in label
            for marker in (
                " the same ",
                " known as ",
                " referred to as ",
                " called ",
                " name for ",
                " two names ",
            )
        ):
            return

        visible = [
            concept
            for concept in terms.values()
            if any(f" {term} " in label for term in concept.terms)
        ]
        if len(visible) > _MAX_CLAUSE_CONCEPTS:
            return

        for index, first in enumerate(visible):
            for second in visible[index + 1 :]:
                if asserted_only and not any(
                    label.startswith((f" {term} ", f" the {term} "))
                    for term in (*first.terms, *second.terms)
                ):
                    continue

                if any(
                    EvidenceBindingPolicy.identity_clauses(
                        quote=clause.quote, first=first.terms, second=second.terms
                    )
                ):
                    self._link(first=first, second=second, clause=clause, pairs=pairs)
                    self._link_named_referent(
                        first=first, second=second, visible=visible, clause=clause, pairs=pairs
                    )

    def _link_named_referent(
        self,
        *,
        first: _IndexedConcept,
        second: _IndexedConcept,
        visible: Sequence[_IndexedConcept],
        clause: Anchor,
        pairs: dict[str, dict[str, Anchor]],
    ) -> None:
        """Link two selected names through their exact declared referent."""
        tail = _NAMED_IDENTITY.search(clause.quote)
        if tail is None:
            return

        name = f" {EndpointVocabularyPolicy.words(tail[1])} "
        referents = [
            item
            for item in visible
            if item.name not in {first.name, second.name}
            and any(f" {term} " in name for term in item.terms)
        ]
        if len(referents) == 1:
            self._link(first=first, second=referents[0], clause=clause, pairs=pairs)
            self._link(first=second, second=referents[0], clause=clause, pairs=pairs)

    def _link(
        self,
        *,
        first: _IndexedConcept,
        second: _IndexedConcept,
        clause: Anchor,
        pairs: dict[str, dict[str, Anchor]],
    ) -> None:
        """Retain the shortest witnessed identity statement for the selected names."""
        source = self.part(clause.citation).evidence[0].source
        if source not in first.sources or source not in second.sources:
            return

        if (
            first.identifiers
            and second.identifiers
            and first.identifiers.isdisjoint(second.identifiers)
        ):
            return

        _ = pairs[first.name].setdefault(second.name, clause)
        _ = pairs[second.name].setdefault(first.name, clause)

    def _context(self, *, anchor: Anchor) -> tuple[Anchor, ...]:
        """Build the local context used to check the endpoint designation."""
        text = self.part(anchor.citation).text
        raw = EvidenceBindingPolicy.exact_quote(text=text, quote=anchor.quote)
        if raw is None:
            return ()

        first = text.index(raw)

        return (
            Anchor(citation=anchor.citation, quote=raw),
            *(
                Anchor(citation=anchor.citation, quote=match[0].strip())
                for match in _CLAUSE.finditer(text)
                if match.start() <= first and first + len(raw) <= match.end()
            ),
        )

    def mention(
        self, *, concept: _IndexedConcept, evidence: Sequence[Anchor]
    ) -> LocatedMention | None:
        """Find exact endpoint wording on the action evidence, including an explicit narrator."""
        for anchor in evidence:
            for region in self._context(anchor=anchor):
                located = self._direct_mention(concept=concept, region=region)
                if located is not None:
                    return located

                narrator = self._narrator_mention(concept=concept, region=region)
                if narrator is not None:
                    return narrator

                declared = self._declared_mention(concept=concept, region=region)
                if declared is not None:
                    return declared

        return None

    def _declared_mention(
        self, *, concept: _IndexedConcept, region: Anchor
    ) -> LocatedMention | None:
        """Resolve a mention to its witnessed declaration in the selected evidence."""
        source = self.part(region.citation).evidence[0].source
        candidates = [
            (witness, word)
            for witness, first, second, referent in self.declarations
            if self.part(witness.citation).evidence[0].source == source
            and any(f" {term} " in f" {referent} " for term in concept.terms)
            for term in (first, second)
            if (word := EndpointVocabularyPolicy.find(text=region.quote, term=term)) is not None
        ]
        if len(candidates) == 1:
            witness, word = candidates[0]
            return self._located(region=region, quote=word, identity=witness)

        return None

    def _direct_mention(self, *, concept: _IndexedConcept, region: Anchor) -> LocatedMention | None:
        """Find the proposed endpoint wording in the exact cited phrase."""
        ids = EndpointVocabularyPolicy.identifiers(region.quote)
        terms = sorted(concept.identifiers) if ids and concept.identifiers else concept.terms
        for term in terms:
            for variant in EndpointVocabularyPolicy.number_variants(term):
                if (
                    quote := EndpointVocabularyPolicy.find(text=region.quote, term=variant)
                ) is not None and (
                    location := self._located(region=region, quote=quote)
                ) is not None:
                    return location

        return None

    def _narrator_mention(
        self, *, concept: _IndexedConcept, region: Anchor
    ) -> LocatedMention | None:
        """Resolve first-person wording only through a witnessed narrator role."""
        narrators = [
            (anchor, role) for anchor, role in self.narrators if anchor.citation == region.citation
        ]
        if len(narrators) != 1:
            return None

        witness, role = narrators[0]
        if role not in concept.terms:
            return None

        pronouns = [match[0] for match in _FIRST_PERSON.finditer(region.quote)]
        if len(pronouns) != 1:
            return None

        return self._located(region=region, quote=pronouns[0], identity=witness)

    def _located(
        self, *, region: Anchor, quote: str, identity: Anchor | None = None
    ) -> LocatedMention | None:
        """Build the endpoint mention with its exact evidence and unambiguous match."""
        value = EvidenceBindingPolicy.locate_mention(
            mention=MentionInput(
                ref="endpoint",
                anchor=Anchor(citation=region.citation, quote=quote),
                context=region.quote,
                role=None,
                approved_name=None,
            ),
            index=region.citation,
            part=self.part,
            canonical=(),
            approved=set(),
        )
        return (
            value.model_copy(update={"identity_witness": identity}) if value and identity else value
        )
