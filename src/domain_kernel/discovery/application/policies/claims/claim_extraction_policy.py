"""Versioned intermediate claims. Each independently testable assertion owns its evidence."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor

CONFIRM_SELF_ACTION = PromptLoader.read(name="claims/confirm-self-action.md")


EXTRACT = PromptLoader.read(name="claims/extract.md")

INITIAL_EXTRACTION = PromptLoader.render(
    name="claims/initial-extraction.md", values={"extract": EXTRACT}
)


OMISSIONS = PromptLoader.read(name="claims/omissions.md", suffix="\n")


FIELD_INSTRUCTIONS = PromptLoader.read(name="fragments/field-verdicts.md")


VERIFY = PromptLoader.render(name="claims/verify.md", values={"field_verdicts": FIELD_INSTRUCTIONS})


VERIFY_ALIAS_IDENTITY = PromptLoader.read(name="claims/verify-alias-identity.md")


REPAIR = PromptLoader.read(name="claims/repair.md", suffix=" ")


RECONCILE = PromptLoader.read(name="claims/reconcile.md")


ALIGNED_ENDPOINTS = PromptLoader.read(name="fragments/aligned-endpoints.md")
COLLAPSED_ENDPOINTS = PromptLoader.read(name="fragments/collapsed-endpoints.md")
CHECK_EDGES = PromptLoader.render(
    name="claims/verify-endpoints.md", values={"field_verdicts": FIELD_INSTRUCTIONS}
)


class ClaimExtractionPolicy:
    """Normalize claim text and locate references in captured evidence."""

    @staticmethod
    def absent_anchor(value: Anchor | None) -> bool:
        """Treat an empty provider anchor as an omitted citation."""
        return value is None

    @staticmethod
    def normalized(text: str) -> str:
        """Allow whitespace variation and retain punctuation, case and word order."""
        return " ".join(text.split())

    @staticmethod
    def cross_references(*, text: str) -> set[str]:
        """Find numbered textual locators for lookup in actual heading lines."""
        return set(re.findall(r"\b[^\W\d_]{2,24} [0-9]+(?:\.[0-9]+)*\b", text.casefold()))
