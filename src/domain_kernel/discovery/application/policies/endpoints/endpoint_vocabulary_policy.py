"""Definitions for endpoint vocabulary."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias

if TYPE_CHECKING:
    from collections.abc import Mapping

    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.value_objects.indexed_concept import _IndexedConcept

__all__ = [
    "_CLAUSE",
    "_CONTRARY_IDENTITY",
    "_DECLARATION",
    "_FIRST_PERSON",
    "_IDENT",
    "_MAX_CLAUSE_CONCEPTS",
    "_MIN_INFLECTED_LENGTH",
    "_NAMED_IDENTITY",
    "_SHARED_NAMES",
    "_UNASSERTED_IDENTITY",
    "_WORDS",
]


_WORDS = re.compile(r"[^\W_]+")


_IDENT = re.compile(r"\b[a-z]{2,}[\u2013-][0-9]{2,}[a-z]?\b", re.IGNORECASE)


_CLAUSE = re.compile(r"[^.!?;\n]+(?:[.!?;]|$)")


_DECLARATION = re.compile(r"^I am (?:the|an?) (?P<role>[^.!?;,\n]+)", re.IGNORECASE)


_FIRST_PERSON = re.compile(r"\b(?:I|[Mm]e)\b")


_NAMED_IDENTITY = re.compile(
    r"\bare the same (?:application|system|entity|person|tool|record|referent),\s*(.+)",
    re.IGNORECASE,
)


_SHARED_NAMES = re.compile(
    r"""
    ^(?:the\ )?(?P<first>[\w -]+?)\ and\ (?:the\ )?(?P<second>[\w -]+?)
    \ are\ the\ same\ (?:application|system|entity|person|tool|record|referent),
    \s*(?P<referent>.+)$
    """,
    re.IGNORECASE | re.VERBOSE,
)


_MAX_CLAUSE_CONCEPTS = 16


_MIN_INFLECTED_LENGTH = 4


_UNASSERTED_IDENTITY = re.compile(
    r"""
    \b(?:alleg\w*|claim\w*|believ\w*|suspect\w*|assum\w*|hypothetic\w*|mistak\w*|
    reportedly|supposedly|rumou?r\w*|formerly|previously|used[ ]to|according[ ]to)\b|["\u201c\u201d]
    """,
    re.IGNORECASE | re.VERBOSE,
)


_CONTRARY_IDENTITY = re.compile(
    r"\b(?:different|distinct|separate|not the same|never the same)\b", re.IGNORECASE
)


class EndpointVocabularyPolicy:
    """Find witnessed endpoint designations and aliases in supplied evidence."""

    @staticmethod
    def words(text: str) -> str:
        """Normalize case and punctuation for identity matching."""
        return " ".join(_WORDS.findall(text.casefold()))

    @staticmethod
    def identifiers(text: str) -> set[str]:
        """Extract explicit identifiers from the supplied designation."""
        return {match[0].casefold().replace("\u2013", "-") for match in _IDENT.finditer(text)}

    @staticmethod
    def terms(*, name: str, title: str) -> tuple[str, ...]:
        """Return distinct normalized forms of the name and title."""
        return tuple(
            dict.fromkeys(
                term for text in (title, name) if (term := EndpointVocabularyPolicy.words(text))
            )
        )

    @staticmethod
    def number_variants(term: str) -> tuple[str, ...]:
        """Generate the tolerated singular and plural forms of a term."""
        if len(term) < _MIN_INFLECTED_LENGTH or term[-1].isdigit():
            return (term,)

        if term.endswith("ies"):
            return (term, term[:-3] + "y")

        if term.endswith("s") and not term.endswith(("ss", "us", "is")):
            return (term, term[:-1])

        return (term, term + "s", term[:-1] + "ies") if term.endswith("y") else (term, term + "s")

    @staticmethod
    def find(*, text: str, term: str) -> str | None:
        """Find one occurrence, tolerating case, ordinary inflection and word separators."""
        parts = _WORDS.findall(term)
        if not parts:
            return None

        pattern = r"[\s\u2019'\u2013-]+".join(map(re.escape, parts))
        matches = list(re.finditer(rf"(?<!\w){pattern}(?!\w)", text, flags=re.IGNORECASE))

        return matches[0][0] if len(matches) == 1 else None

    @staticmethod
    def alias_groups(
        *,
        claims: Mapping[str, IdentifiedClaim],
        concepts: Mapping[str, _IndexedConcept],
        pairs: Mapping[str, Mapping[str, Anchor]],
        conflicts: set[frozenset[str]] | None,
    ) -> dict[str, VerifiedAlias]:
        """Choose canonical aliases from compatible witnessed identifications."""
        aliases: dict[str, VerifiedAlias] = {}
        retained: set[str] = set()
        for preferred in sorted(pairs, key=lambda key: (-bool(concepts[key].identifiers), key)):
            if preferred in aliases:
                continue

            retained.add(preferred)
            joined = {preferred}
            identifiers = set(concepts[preferred].identifiers)
            for name, witness in sorted(pairs[preferred].items()):
                old, new = claims[name], claims[preferred]
                if conflicts is not None and (
                    any(frozenset((name, member)) in conflicts for member in joined)
                    or len(identifiers | concepts[name].identifiers) > 1
                ):
                    continue

                if (
                    name not in retained
                    and name not in aliases
                    and [q.text for q in old.conditions] == [q.text for q in new.conditions]
                    and [q.text for q in old.exceptions] == [q.text for q in new.exceptions]
                ):
                    aliases[name] = VerifiedAlias(
                        alternate=name,
                        preferred=preferred,
                        alternate_quote=old.evidence[0].quote,
                        preferred_quote=new.evidence[0].quote,
                        reason=(
                            "The source explicitly identifies both designations "
                            "as the same referent."
                        ),
                        identity_witness=witness,
                    )
                    joined.add(name)
                    identifiers.update(concepts[name].identifiers)

        return aliases
