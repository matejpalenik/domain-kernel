"""Map validated LiteLLM completions to detached SDK responses."""

from __future__ import annotations

from typing import (
    final,
)

from pydantic import BaseModel

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.errors.truncated_response_error import (
    TruncatedResponseError,
)
from domain_kernel.discovery.application.results.model_response import ModelResponse
from domain_kernel.discovery.application.results.truncated_response import TruncatedResponse
from domain_kernel.discovery.infrastructure.litellm.completion import _Completion


@final
class LiteLLMResponseMapper:
    """Map validated LiteLLM completions to detached SDK responses."""

    @staticmethod
    def parse(*, raw: object) -> _Completion:
        """Validate completion metadata, including fields exposed through Pydantic extras."""
        completion = _Completion.model_validate(
            raw.model_dump(mode="json") if isinstance(raw, BaseModel) else raw,
        )
        if len(completion.choices) != 1:
            raise InferenceError(message="Inspect the provider completion result.")

        return completion

    @staticmethod
    def to_response(*, completion: _Completion, endpoint: str) -> ModelResponse:
        """Normalize response content, token usage, and provider stop reason."""
        choice = completion.choices[0]
        content = choice.message.content
        usage = completion.usage

        if choice.finish_reason == "length":
            raise TruncatedResponseError(
                response=TruncatedResponse(
                    fragment=content,
                    model_id=completion.model,
                    provider_request_id=completion.id,
                    provider_endpoint=endpoint,
                    input_tokens=None if usage is None else usage.prompt_tokens,
                    output_tokens=None if usage is None else usage.completion_tokens,
                ),
            )

        if choice.finish_reason != "stop" or content is None:
            raise InferenceError(message="Inspect the incomplete provider response.")

        return ModelResponse(
            output_json=content,
            model_id=completion.model,
            provider_request_id=completion.id,
            input_tokens=None if usage is None else usage.prompt_tokens,
            output_tokens=None if usage is None else usage.completion_tokens,
            provider_endpoint=endpoint,
        )
