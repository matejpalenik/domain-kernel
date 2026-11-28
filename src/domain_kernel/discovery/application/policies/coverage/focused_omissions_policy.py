"""Select exact evidence and validate additions to a directed-checked graph."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.coverage.omission_windows_policy import (
    OmissionWindowsPolicy,
)
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.omissions.window import Window
from domain_kernel.discovery.application.state.claim_graph import ClaimGraph

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.claim import Claim
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim

VERSION = "focused-omissions-v1"
MAX_EXCERPTS = 6
MAX_CHARS = 1024
MAX_CLAIMS = 8
MAX_TOKENS = 8192
TIMEOUT_SECONDS = 180

EXTRACT = PromptLoader.read(name="omissions/focused-extract.md")

VERIFY = PromptLoader.read(name="omissions/focused-verify.md")

ENDPOINTS = PromptLoader.read(name="omissions/focused-endpoints.md")

_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
_PARAGRAPHS = re.compile(r"\n\s*\n")
_HEADING = re.compile(r"^(?:```|#{1,6}\s)")
_MIN_WORDS = 4
_QUALIFIER = re.compile(
    (
        r"\b(?:(?:(?:early|mid|late)[ -])?\d[\d,.]*(?:st|nd|rd|th)?"
        r"(?:\s+(?:century|million|billion|percent|BC|BCE|AD))?"
        r"|if|unless|except|only|before|after|until|when|may|might|can|must|first|at least)\b"
    ),
    re.IGNORECASE,
)


class FocusedOmissionsPolicy:
    """Select and recover source-backed omissions within the pinned budget."""

    @staticmethod
    def _canonical(text: str) -> str:
        """Normalize text for comparison within an omission window."""
        return re.sub(r"[\W_]+", " ", text.casefold()).strip()

    @staticmethod
    def _contains(*, text: str, phrase: str) -> bool:
        """Check whether the exact normalized wording is present in the source."""
        key = FocusedOmissionsPolicy._canonical(phrase)
        return bool(key) and f" {key} " in f" {FocusedOmissionsPolicy._canonical(text)} "

    @staticmethod
    def _sentences(*, part: InferenceInput, citation: int) -> list[Window]:
        """Find sentence-sized windows in one captured input."""
        windows: list[Window] = []
        start = 0
        for end in [*(m.start() for m in _SENTENCES.finditer(part.text)), len(part.text)]:
            fragment = part.text[start:end]
            left = start + len(fragment) - len(fragment.lstrip())
            right = start + len(fragment.rstrip())
            start = end
            if left >= right or _HEADING.match(fragment.lstrip()):
                continue

            if len(FocusedOmissionsPolicy._canonical(fragment).split()) < _MIN_WORDS:
                continue

            windows.extend(
                OmissionWindowsPolicy.partition(
                    text=part.text,
                    width=MAX_CHARS,
                    window=Window(citation=citation, start=left, end=right),
                )
            )

        return windows

    @staticmethod
    def select(
        *,
        inputs: Sequence[InferenceInput],
        indexes: Sequence[int],
        baseline: Sequence[IdentifiedClaim],
    ) -> list[Window]:
        """Select missed qualifiers, a concluding assertion, and other uncited prose."""
        support: dict[int, list[tuple[str, str, bool]]] = defaultdict(list)
        for row in baseline:
            wording = " ".join([row.meaning, *(q.text for q in (*row.conditions, *row.exceptions))])
            for anchor in row.evidence:
                support[anchor.citation].append((anchor.quote, wording, row.kind == "relationship"))

        qualified: list[Window] = []
        uncited: list[Window] = []
        conclusion: Window | None = None
        prose = [i for i in indexes if not inputs[i - 1].is_table]
        for index in prose:
            part = inputs[index - 1]
            end_paragraph = max(
                (match.end() for match in _PARAGRAPHS.finditer(part.text.rstrip())), default=0
            )
            for window in FocusedOmissionsPolicy._sentences(part=part, citation=index):
                excerpt = part.text[window.start : window.end]
                related = [
                    wording
                    for quote, wording, relationship in support[index]
                    if FocusedOmissionsPolicy._contains(text=quote, phrase=excerpt)
                    or (
                        relationship
                        and FocusedOmissionsPolicy._contains(text=excerpt, phrase=quote)
                    )
                ]
                if any(
                    not any(
                        FocusedOmissionsPolicy._contains(text=wording, phrase=m[0])
                        for wording in related
                    )
                    for m in _QUALIFIER.finditer(excerpt)
                ):
                    qualified.append(window)
                elif not related:
                    uncited.append(window)

                if (
                    conclusion is None
                    and index == prose[-1]
                    and window.start >= end_paragraph
                    and not related
                ):
                    conclusion = window

        ordered = [*qualified, *uncited]
        if conclusion is None:
            return ordered[:MAX_EXCERPTS]

        others = [w for w in ordered if w != conclusion]

        return [*others[: MAX_EXCERPTS - 1], conclusion]

    @staticmethod
    def reanchor(
        *, claim: Claim, windows: Sequence[Window], evidence: Sequence[str]
    ) -> Claim | None:
        """Map only exact text from the issued windows back to the original citations."""
        result = claim.model_copy(deep=True)
        for row in (result, *result.conditions, *result.exceptions):
            anchors: list[Anchor] = []
            for anchor in row.evidence:
                index = anchor.citation - 1
                if not 0 <= index < len(evidence) or not anchor.quote.strip():
                    return None

                if anchor.quote not in evidence[index]:
                    return None

                anchors.append(Anchor(citation=windows[index].citation, quote=anchor.quote))

            if not anchors:
                return None

            row.evidence = anchors

        return result

    @staticmethod
    def relevant(
        *, rows: Sequence[IdentifiedClaim], names: Mapping[str, str], excerpts: Sequence[str]
    ) -> list[dict[str, object]]:
        """Send the cited assertions and endpoint choices relevant to these excerpts."""
        matches: list[dict[str, object]] = [
            {
                "name": names[row.claim_id],
                "title": row.title,
                "meaning": row.meaning,
                "source": row.source,
                "target": row.target,
                "conditions": [q.text for q in row.conditions],
                "exceptions": [q.text for q in row.exceptions],
            }
            for row in rows
            if any(
                FocusedOmissionsPolicy._contains(text=excerpt, phrase=row.title)
                or any(
                    FocusedOmissionsPolicy._contains(text=excerpt, phrase=a.quote)
                    for a in row.evidence
                )
                for excerpt in excerpts
            )
        ]
        return matches[:32]

    @staticmethod
    def _assertion(claim: IdentifiedClaim) -> tuple[object, ...]:
        """Derive the stable assertion key used to compare claims."""
        return (
            claim.kind,
            FocusedOmissionsPolicy._canonical(claim.meaning),
            claim.source,
            claim.target,
            tuple(sorted(FocusedOmissionsPolicy._canonical(q.text) for q in claim.conditions)),
            tuple(sorted(FocusedOmissionsPolicy._canonical(q.text) for q in claim.exceptions)),
        )

    @staticmethod
    def _witnessed(*, edge: IdentifiedClaim, concept: IdentifiedClaim) -> bool:
        """Check whether occurrence evidence supports the edge's new concept."""
        title = concept.title
        return any(
            a.citation == b.citation
            and FocusedOmissionsPolicy._contains(text=a.quote, phrase=title)
            and FocusedOmissionsPolicy._contains(text=b.quote, phrase=title)
            and (
                FocusedOmissionsPolicy._contains(text=a.quote, phrase=b.quote)
                or FocusedOmissionsPolicy._contains(text=b.quote, phrase=a.quote)
            )
            for a in edge.evidence
            for b in concept.evidence
        )

    @staticmethod
    def admit(
        *,
        baseline: Sequence[IdentifiedClaim],
        names: Mapping[str, str],
        verified: Sequence[IdentifiedClaim],
        reserved: set[str],
    ) -> list[IdentifiedClaim]:
        """Require shared cited occurrences for endpoints and skip ambiguous names."""
        base = {names[row.claim_id]: row for row in baseline if row.kind == "concept"}
        labels = Counter(
            FocusedOmissionsPolicy._canonical(row.title)
            for row in baseline
            if row.kind == "concept"
        )
        new_counts = Counter(row.name for row in verified if row.kind == "concept")
        unique = {
            row.name: row
            for row in verified
            if row.kind == "concept"
            and row.name not in reserved
            and new_counts[row.name] == 1
            and not labels[FocusedOmissionsPolicy._canonical(row.title)]
        }
        labels.update(FocusedOmissionsPolicy._canonical(row.title) for row in unique.values())
        pool = {**base, **unique}
        seen = {FocusedOmissionsPolicy._assertion(row) for row in baseline}
        result: list[IdentifiedClaim] = []
        for row in verified:
            key = FocusedOmissionsPolicy._assertion(row)
            if key in seen:
                continue

            if row.kind == "concept":
                if (
                    unique.get(row.name) != row
                    or labels[FocusedOmissionsPolicy._canonical(row.title)] != 1
                ):
                    continue
            elif not all(
                (c := pool.get(name or "")) is not None
                and labels[FocusedOmissionsPolicy._canonical(c.title)] == 1
                and FocusedOmissionsPolicy._witnessed(edge=row, concept=c)
                for name in (row.source, row.target)
            ):
                continue

            result.append(row)
            seen.add(key)

        admitted = {row.name for row in result if row.kind == "concept"} | base.keys()

        return [
            row
            for row in result
            if row.kind == "concept" or (row.source in admitted and row.target in admitted)
        ]

    @staticmethod
    def append(
        *,
        rows: list[IdentifiedClaim],
        names: dict[str, str],
        origins: dict[str, list[str]],
        additions: Sequence[IdentifiedClaim],
    ) -> None:
        """Project additions without recalculating names already delivered by the baseline."""
        proposed = ClaimGraph.proposal_names(claims=[*rows, *additions])
        reserved = set(names.values())
        for row in sorted(additions, key=lambda claim: claim.kind != "concept"):
            name = row.name
            if name in reserved:
                name = proposed[row.claim_id]

            if name in reserved or row.claim_id in names:
                continue

            rows.append(row)
            names[row.claim_id] = name
            origins[row.claim_id] = [row.claim_id]
            reserved.add(name)
