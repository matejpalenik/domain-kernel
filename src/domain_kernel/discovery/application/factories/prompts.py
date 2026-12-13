"""Capture discovery instructions independently of provider execution."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.schema_discovery_options import (
        SchemaDiscoveryOptions,
    )

DEFAULT_VERSION = "dk-discovery-prompt-1"
SCHEMA_VERSION = "dk-proposals-1"
DEFAULT_INSTRUCTIONS = PromptLoader.read(name="default.md")


class Prompts:
    """Capture the effective discovery instructions and response schema identity."""

    @staticmethod
    def capture_prompt(
        *,
        additional_instructions: str | None,
        prompt_override: str | None,
        schema_json: str,
        schema_options: SchemaDiscoveryOptions | None = None,
    ) -> DiscoveryPrompt:
        """Capture a discovery request against the SDK-owned structured contract."""
        if prompt_override is not None:
            effective = prompt_override
            version = None
        else:
            effective = DEFAULT_INSTRUCTIONS
            version = DEFAULT_VERSION
            if additional_instructions is not None:
                effective = PromptLoader.render(
                    name="additional-instructions.md",
                    values={
                        "default": effective,
                        "additional_instructions": additional_instructions,
                    },
                )

        return DiscoveryPrompt(
            additional_instructions=additional_instructions,
            prompt_override=prompt_override,
            default_prompt_version=version,
            effective_instructions=effective,
            response_schema_version=SCHEMA_VERSION,
            response_schema_hash=Hashing.hash_bytes(content=schema_json.encode()),
            instructions_hash=Hashing.hash_bytes(content=effective.encode()),
            schema_options=schema_options,
        )
