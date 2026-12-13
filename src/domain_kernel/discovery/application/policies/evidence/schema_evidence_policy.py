"""Shared v23 witness and late reference mapping contracts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.evidence.evidence_binding_policy import (
    EvidenceBindingPolicy,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.schemas.evidence.witness import Witness

MAPPING_STAGE = "schema-mapping"
MAPPING = PromptLoader.read(name="reference-mapping.md", suffix="\n")


class SchemaEvidencePolicy:
    """Resolve a schema witness to exact retained evidence."""

    @staticmethod
    def resolve_witness(*, item: Witness, texts: Sequence[str]) -> Witness | None:
        """Restore original whitespace inside the issued passage without guessing its location."""
        if item.citation > len(texts) or not item.quote.strip():
            return None

        text = texts[item.citation - 1]
        if item.quote in text:
            return item

        resolved = EvidenceBindingPolicy.exact_quote(text=text, quote=item.quote)

        return item.model_copy(update={"quote": resolved}) if resolved is not None else None
