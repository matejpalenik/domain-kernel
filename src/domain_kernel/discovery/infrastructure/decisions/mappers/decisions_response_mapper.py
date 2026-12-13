"""Map Decisions replies and usage metadata to detached SDK responses."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.results.model_response import ModelResponse
from domain_kernel.discovery.application.settings import endpoint_decision_settings
from domain_kernel.discovery.infrastructure.openai_decisions import (
    URL,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.decisions.reply import Reply
    from domain_kernel.discovery.infrastructure.decisions.usage import _Usage


@final
class DecisionsResponseMapper:
    """Map Decisions replies and usage metadata to detached SDK responses."""

    @staticmethod
    def to_response(*, reply: Reply, usage: _Usage, request_id: str) -> ModelResponse:
        """Carry the sanitized gate reply, provider identity, and token counts."""
        return ModelResponse(
            output_json=reply.model_dump_json(),
            model_id=endpoint_decision_settings.MODEL,
            provider_endpoint=URL,
            provider_request_id=request_id,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
        )
