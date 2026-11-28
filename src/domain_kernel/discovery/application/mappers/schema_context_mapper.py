"""Capture the host's modeling inputs for v23 discovery."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft

_REVIEW_PROMPTS = tuple(PromptLoader.read(name="compact/review-questions.md").splitlines())


@final
class SchemaContextMapper:
    """Describe the purpose and captured context for schema drafting."""

    @staticmethod
    def purpose(*, draft: DiscoveryDraft) -> dict[str, object]:
        """Expose the typed scope separately from authoritative stage instructions."""
        options = draft.prompt.schema_options
        if options is None:
            return {}

        return {
            "competency_questions": [
                {"id": q.id, "text": q.text} for q in options.competency_questions
            ],
            "source_context": [RecordCodec.to_value(value=item) for item in options.source_context],
            "as_of": options.as_of.isoformat() if options.as_of else None,
            "review_prompts": _REVIEW_PROMPTS,
        }
