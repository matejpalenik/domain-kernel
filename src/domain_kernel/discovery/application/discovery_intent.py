"""Canonical discovery request inputs shared by registration and recovery."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
    from domain_kernel.shared.json_value import JsonValue
    from domain_kernel.sources.domain.models import SourceRevision


@final
class DiscoveryIntent:
    """Reconstruct the request used for both discovery registration and replay."""

    @staticmethod
    def current(
        *, revisions: tuple[SourceRevision, ...], prompt: DiscoveryPrompt
    ) -> tuple[JsonValue, ...]:
        """Recover the ordered sources and caller inputs without regenerating the prompt."""
        return (
            RecordCodec.to_value(value=revisions),
            prompt.additional_instructions,
            prompt.prompt_override,
            RecordCodec.to_value(value=prompt.schema_options),
        )

    @staticmethod
    def v23_requested(*, intent: tuple[JsonValue, ...], coverage: str) -> JsonValue:
        """Reconstruct only the old v23 wire identity, never its retired selectors."""
        revisions, instructions, override, options = intent
        if not isinstance(options, dict) or not isinstance(fields := options.get("fields"), dict):
            raise TypeError("Encode the captured discovery options as a record.")

        return (
            revisions,
            instructions,
            override,
            {
                **options,
                "fields": {
                    **fields,
                    "workflow_version": "v23",
                    "coverage_strategy": coverage,
                    "reference_guidance": "late_mapping",
                },
            },
        )
