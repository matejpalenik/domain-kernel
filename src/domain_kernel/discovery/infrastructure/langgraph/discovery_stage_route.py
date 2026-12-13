"""Discovery discovery stage route."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway


@dataclass(frozen=True, kw_only=True)
class DiscoveryStageRoute:
    """A model gateway and its versioned provider settings for one stage."""

    gateway: ModelGateway | None
    profile: str

    def __post_init__(self) -> None:
        """Require a replay identity for the provider and its settings."""
        TextValidation.require_text(
            value=self.profile, field="Versioned stage provider configuration"
        )
