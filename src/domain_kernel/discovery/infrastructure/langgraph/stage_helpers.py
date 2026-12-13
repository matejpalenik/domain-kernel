"""Definitions for stage helpers."""

from __future__ import annotations

import asyncio
import re
import unicodedata
from collections import defaultdict
from itertools import combinations
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.sources.domain.parsed import DocumentSpan

if TYPE_CHECKING:
    from collections.abc import (
        Coroutine,
        Iterable,
        Iterator,
        Mapping,
        Sequence,
    )

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.application.schemas.claims.claim import Claim
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.claims.located_mention import LocatedMention

__all__ = [
    "_ALIAS_GROUP_LIMIT",
    "_BROAD_OMISSION_TIMEOUT",
    "_CONTEXT_PASSAGES",
    "_MIN_ALIAS_TOKEN",
    "_RECOVERY_CALL_LIMIT",
    "_RECOVERY_CONTEXT_LIMIT",
    "_RECOVERY_FOCUS_LIMIT",
    "_RECOVERY_QUALIFIER",
    "_RECOVERY_SENTENCE",
    "_RECOVERY_VERIFICATION_GROUP",
    "_RECOVERY_WINDOW_LIMIT",
    "_RECOVERY_WINDOW_SIZE",
    "_TARGETED_RECOVERY",
    "_VERIFICATION_GROUP",
]


_BROAD_OMISSION_TIMEOUT = "Broad omission work deferred because a request timed out."


_VERIFICATION_GROUP = 3


_RECOVERY_VERIFICATION_GROUP = 18


_RECOVERY_FOCUS_LIMIT = 14


_RECOVERY_WINDOW_SIZE = 7


_RECOVERY_WINDOW_LIMIT = 2


_RECOVERY_CALL_LIMIT = 4


_RECOVERY_CONTEXT_LIMIT = 20


_RECOVERY_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


_RECOVERY_QUALIFIER = re.compile(r"\b(?:unless|except|only|before|after|until|or)\b", re.IGNORECASE)


_TARGETED_RECOVERY = PromptLoader.read(name="omissions/targeted-recovery.md", suffix=" ")


_CONTEXT_PASSAGES = 3


_ALIAS_GROUP_LIMIT = 24


_MIN_ALIAS_TOKEN = 3


class StageHelpers:
    """Prepare stage evidence, claims, and routing inputs for the LangGraph adapter."""

    @staticmethod
    def omission_failure(error: InferenceError | TimeoutError) -> str:
        """Return the sanitized reason the current omission window could not finish."""
        if isinstance(error, TimeoutError):
            return "Omission window timed out during coverage."

        if error.issue is not None:
            return error.issue.message

        return "Omission window inference was interrupted or unavailable."

    @staticmethod
    async def complete_batches[T](
        calls: Iterable[Coroutine[object, object, T]],
    ) -> list[T]:
        """Finish pending batch work while retaining the captured ordering."""
        tasks = [asyncio.create_task(call) for call in calls]

        try:
            return list(await asyncio.gather(*tasks))
        finally:
            for task in tasks:
                if not task.done():
                    _ = task.cancel()

            _ = await asyncio.gather(*tasks, return_exceptions=True)

    @staticmethod
    def native_pages(part: InferenceInput) -> tuple[int, ...] | None:
        """Return the exact native page numbers cited by the captured passage."""
        locator = part.evidence[0].locator
        if not isinstance(locator, DocumentSpan) or locator.section is None:
            return None

        match = re.match(r"^docling-chunk/\d+/pages/([\d,]*)/items/", locator.section)

        return None if match is None else tuple(int(n) for n in match[1].split(",") if n)

    @staticmethod
    def groups(request: ModelRequest, limit: int) -> list[BatchResult]:
        """Group issued inputs into byte-bounded batches in source order."""
        chunks: dict[tuple[object, int], list[str]] = defaultdict(list)
        for part in request.inputs:
            if (pages := StageHelpers.native_pages(part)) and len(pages) == 1:
                chunks[part.evidence[0].source, pages[0]].append(part.text)

        batches: list[BatchResult] = []
        size = 0
        for index, part in enumerate(request.inputs, start=1):
            evidence = part.evidence[0]
            if len(part.evidence) != 1:
                raise InferenceError(message="Staged extraction requires one locator per passage.")

            loc = evidence.locator
            if (
                StageHelpers.native_pages(part) is None
                and isinstance(loc, DocumentSpan)
                and loc.page is not None
                and loc.section is None
                and (matches := chunks.get((evidence.source, loc.page)))
                and ClaimExtractionPolicy.normalized(part.text)
                in ClaimExtractionPolicy.normalized("\n".join(matches))
            ):
                continue

            cost = len(part.text.encode())
            if cost > limit:
                raise InferenceError(
                    message=(
                        "An atomic passage exceeds the batch limit. Reduce the Docling chunk size."
                    )
                )

            if not batches or size + cost > limit:
                batches.append(BatchResult(passages=[]))
                size = 0

            batches[-1].passages.append(index)
            size += cost

        return batches

    @staticmethod
    def local_claim(claim: IdentifiedClaim, indexes: list[int]) -> IdentifiedClaim:
        """Translate a claim's original citation indexes into the issued local frame."""
        local = claim.model_copy(deep=True)
        for qualified in (local, *local.conditions, *local.exceptions):
            qualified.evidence = [
                anchor.model_copy(update={"citation": indexes.index(anchor.citation) + 1})
                for anchor in qualified.evidence
            ]

        if isinstance(local, BoundClaim):
            for qualifier in local.qualifiers:
                qualifier.evidence = [
                    anchor.model_copy(update={"citation": indexes.index(anchor.citation) + 1})
                    for anchor in qualifier.evidence
                ]

            def local_mention(mention: LocatedMention | None) -> LocatedMention | None:
                """Translate an endpoint mention into the emitted passage frame."""
                if mention is None:
                    return None

                anchor = mention.anchor.model_copy(
                    update={"citation": indexes.index(mention.anchor.citation) + 1}
                )
                identity = mention.identity_witness
                if identity is not None:
                    identity = identity.model_copy(
                        update={"citation": indexes.index(identity.citation) + 1}
                    )

                return mention.model_copy(update={"anchor": anchor, "identity_witness": identity})

            local.mention = local_mention(local.mention)
            local.subject = local_mention(local.subject)
            local.object = local_mention(local.object)

        return local

    @staticmethod
    def edge_context(*, text: str, quotes: Iterable[str]) -> str:
        """Restore bounded surroundings for elliptical quotes while keeping the original locator."""
        passage = ClaimExtractionPolicy.normalized(text)
        intervals: list[tuple[int, int]] = []
        for raw_quote in quotes:
            quote = ClaimExtractionPolicy.normalized(raw_quote)
            start = passage.index(quote)
            # The locator identifies a passage, not a character offset. Let the verifier see
            # both readings when an anchor alone cannot identify an occurrence.
            if passage.find(quote, start + 1) >= 0:
                return passage

            intervals.append((max(0, start - 240), min(len(passage), start + len(quote) + 240)))

        merged: list[tuple[int, int]] = []
        for start, end in sorted(intervals):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))

        return "\n[…]\n".join(passage[start:end] for start, end in merged)

    @staticmethod
    def endpoint_packet(
        *,
        claim: IdentifiedClaim,
        original: IdentifiedClaim,
        frame: dict[str, object],
        meanings: Mapping[str, str],
        original_meanings: Mapping[str, str],
    ) -> dict[str, object]:
        """Build the evidence packet for one relationship endpoint check."""
        packet: dict[str, object] = {
            "edge": frame,
            "subject_meaning": meanings.get(claim.source or ""),
            "target_meaning": meanings.get(claim.target or ""),
        }
        if (original.source, original.target) != (claim.source, claim.target):
            packet["source_wording_before_reconciliation"] = {
                "subject": original.source,
                "target": original.target,
                "subject_meaning": original_meanings.get(original.source or ""),
                "target_meaning": original_meanings.get(original.target or ""),
            }

        return packet

    @staticmethod
    def endpoint_groups(
        edges: list[IdentifiedClaim],
        *,
        originals: Mapping[str, IdentifiedClaim],
        size: int,
        fields: bool,
    ) -> Iterator[tuple[bool, list[IdentifiedClaim]]]:
        """Partition endpoint checks by their captured evidence and request bounds."""
        groups: dict[bool, list[IdentifiedClaim]] = defaultdict(list)
        for edge in edges:
            original = originals[edge.claim_id]
            collapsed = fields and edge.source == edge.target and original.source != original.target
            groups[collapsed].append(edge)

        for collapsed, items in groups.items():
            for start in range(0, len(items), size):
                yield collapsed, items[start : start + size]

    @staticmethod
    def term_words(text: str) -> str:
        """Normalize a designation for witnessed relationship matching."""
        folded = unicodedata.normalize("NFKD", text.casefold())
        plain = "".join(c for c in folded if not unicodedata.combining(c))
        return " ".join(re.findall(r"[^\W_]+", plain))

    @staticmethod
    def _evidence_clauses(quote: str) -> list[str]:
        """Split the witnessed quotation into clauses used for comparison."""
        return [
            f" {StageHelpers.term_words(part)} "
            for part in re.split(r"[.!?;\u3002\uff01\uff1f\uff1b\n]+", quote)
        ]

    @staticmethod
    def distinct_designations(*, first: Claim, second: Claim, quote: str) -> bool:
        """Check whether the cited wording distinguishes the two exact names."""
        text = StageHelpers.term_words(quote)

        def mentions(claim: Claim) -> set[tuple[int, int]]:
            """Collect the citation ranges occupied by the endpoint mentions."""
            terms = {StageHelpers.term_words(claim.name), StageHelpers.term_words(claim.title)}
            if isinstance(claim, BoundClaim) and claim.mention is not None:
                terms.add(StageHelpers.term_words(claim.mention.anchor.quote))

            return {
                occurrence.span()
                for term in terms
                if term
                for occurrence in re.finditer(rf"(?<!\w){re.escape(term)}(?!\w)", text)
            }

        return any(
            first_end <= second_start or second_end <= first_start
            for first_start, first_end in mentions(first)
            for second_start, second_end in mentions(second)
        )

    @staticmethod
    def designations(*, claim: Claim) -> tuple[str, ...]:
        """Return the witnessed names and alternate terms of the selected concept."""
        names = (claim.title, claim.name)
        if isinstance(claim, BoundClaim) and claim.mention is not None:
            names = (claim.title, claim.preferred_name, claim.mention.anchor.quote)

        return tuple(StageHelpers.term_words(name) for name in names)

    @staticmethod
    def alias_groups(concepts: Mapping[str, Claim]) -> Iterator[list[Claim]]:
        """Group visible concepts eligible for an alias check."""
        groups: dict[str, list[str]] = defaultdict(list)
        evidence: dict[tuple[int, str, int], list[str]] = defaultdict(list)
        shared: dict[tuple[int, str], list[str]] = defaultdict(list)
        for name in sorted(concepts):
            claim = concepts[name]
            anchor = claim.evidence[0]
            label = claim.preferred_name if isinstance(claim, BoundClaim) else name
            term = StageHelpers.term_words(label)
            if term and f" {term} " in f" {StageHelpers.term_words(anchor.quote)} ":
                shared[anchor.citation, anchor.quote].append(name)

            for index, sentence in enumerate(StageHelpers._evidence_clauses(anchor.quote)):
                if term and f" {term} " in sentence:
                    evidence[anchor.citation, anchor.quote, index].append(name)

            for token in sorted(set(label.split("-"))):
                if len(token) >= _MIN_ALIAS_TOKEN:
                    groups[token].append(name)

        offered: set[tuple[str, str]] = set()
        for group in StageHelpers._bounded_alias_groups((*groups.values(), *evidence.values())):
            offered.update((first, second) for first, second in combinations(group, 2))
            yield [concepts[name] for name in group]

        for group in StageHelpers._bounded_alias_groups(shared.values()):
            pairs = {(first, second) for first, second in combinations(group, 2)}
            if pairs - offered:
                offered.update(pairs)
                yield [concepts[name] for name in group]

    @staticmethod
    def _bounded_alias_groups(groups: Iterable[list[str]]) -> Iterator[list[str]]:
        """Partition aliases into groups that fit the provider stage limit."""
        seen: set[tuple[str, ...]] = set()
        for names in groups:
            key = tuple(names)
            if key in seen:
                continue

            seen.add(key)
            for start in range(0, len(names), _ALIAS_GROUP_LIMIT):
                group = names[start : start + _ALIAS_GROUP_LIMIT]
                if len(group) > 1:
                    yield group

    @staticmethod
    def closed_components(rows: Sequence[Claim]) -> list[list[str]]:
        """Group admitted and linked claims into connected components."""
        neighbors = {row.name: set[str]() for row in rows if row.kind == "concept"}
        for row in rows:
            if row.source in neighbors and row.target in neighbors and row.source and row.target:
                neighbors[row.source].add(row.target)
                neighbors[row.target].add(row.source)

        groups: list[list[str]] = []
        remaining = set(neighbors)
        while remaining:
            pending = [min(remaining)]
            visited: set[str] = set()
            while pending:
                vertex = pending.pop()
                if vertex not in visited:
                    visited.add(vertex)
                    pending.extend(neighbors[vertex] - visited)
            groups.append(sorted(visited))
            remaining -= visited
        return groups
