"""Discovery discovery prompt."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.value_objects.schema_discovery_options import (
    SchemaDiscoveryOptions,
)
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation


@dataclass(frozen=True, kw_only=True)
class DiscoveryPrompt:
    """The SDK's captured instructions and fixed output contract."""

    additional_instructions: str | None
    prompt_override: str | None
    default_prompt_version: str | None
    effective_instructions: str
    response_schema_version: str
    response_schema_hash: ContentHash
    instructions_hash: ContentHash
    schema_options: SchemaDiscoveryOptions | None = None

    def __post_init__(self) -> None:
        """Require nonblank supplied directives and versioned response validation."""
        for value in (
            self.additional_instructions,
            self.prompt_override,
            self.default_prompt_version,
        ):
            if value is not None:
                TextValidation.require_text(value=value, field="Discovery instructions")

        TextValidation.require_text(
            value=self.effective_instructions, field="Effective instructions"
        )
        TextValidation.require_text(
            value=self.response_schema_version, field="Response schema version"
        )
        RuntimeTypeValidation.require_exact(
            value=self.response_schema_hash, expected=ContentHash, field="Schema hash"
        )
        RuntimeTypeValidation.require_exact(
            value=self.instructions_hash, expected=ContentHash, field="Instructions hash"
        )
        if self.schema_options is not None:
            RuntimeTypeValidation.require_exact(
                value=self.schema_options, expected=SchemaDiscoveryOptions, field="Schema options"
            )
