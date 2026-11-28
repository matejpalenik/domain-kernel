"""Optional asynchronous LiteLLM gateway for configured OpenAI-compatible endpoints."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from importlib import import_module
from typing import (
    TYPE_CHECKING,
    final,
    override,
)
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import ValidationError

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.errors.inference_timeout_error import InferenceTimeoutError
from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway
from domain_kernel.discovery.infrastructure.litellm.http_failure import _HttpFailure
from domain_kernel.discovery.infrastructure.litellm.lite_llm import _LiteLLM
from domain_kernel.discovery.infrastructure.mappers.lite_llm_request_mapper import (
    LiteLLMRequestMapper,
)
from domain_kernel.discovery.infrastructure.mappers.lite_llm_response_mapper import (
    LiteLLMResponseMapper,
)
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.infrastructure.litellm.call import _Call
    from domain_kernel.discovery.infrastructure.litellm.completion_transport import (
        CompletionTransport,
    )


OPENAI_API_BASE = "https://api.openai.com/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
CLIENT_REQUEST_ID_HEADER = "X-Client-Request-Id"
_LOGGER = logging.getLogger(__name__)
_CHAT_FRAMING_BYTES = 2048
_RETRY_STATUSES = frozenset({408, 409, 429, 500, 502, 503, 504})
_TIMEOUT_STATUSES = frozenset({408, 504})


@final
@dataclass(frozen=True, kw_only=True)
class LiteLLMGateway(ModelGateway):
    """Route structured requests to the explicitly selected compatible provider."""

    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    api_base: str = OPENAI_API_BASE
    reasoning_effort: str | None = "none"
    max_output_tokens: int = 2048
    completion: CompletionTransport | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Validate the explicit endpoint and bounded response configuration."""
        TextValidation.require_text(value=self.api_key, field="Endpoint API key")
        TextValidation.require_text(value=self.model, field="Provider model")
        TextValidation.require_text(value=self.api_base, field="Provider API base")
        if self.reasoning_effort is not None:
            TextValidation.require_text(value=self.reasoning_effort, field="Reasoning effort")

        endpoint = urlsplit(self.api_base)
        if (
            endpoint.scheme not in {"http", "https"}
            or endpoint.hostname is None
            or endpoint.username is not None
            or endpoint.password is not None
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError("Supply an HTTP API base without credentials, query or fragment")

        RuntimeTypeValidation.require_exact(
            value=self.max_output_tokens, expected=int, field="Maximum output tokens"
        )
        if self.max_output_tokens < 1:
            raise ValueError("Set a positive model response token limit")

    @property
    def supports_schema_discovery(self) -> bool:
        """Accept the SDK's structured schema discovery requests."""
        return True

    def input_ceiling(self, *, request: ModelRequest) -> int:
        """Conservatively bound text tokens from UTF-8 bytes and chat framing."""
        framed_messages = sum(
            len(item["content"].encode()) for item in LiteLLMRequestMapper.messages(request=request)
        )
        return framed_messages + len(request.response_schema_json.encode()) + _CHAT_FRAMING_BYTES

    @override
    async def generate(self, *, request: ModelRequest) -> ModelResponse:
        """Send one asynchronous request using only the configured endpoint and key."""
        try:
            response_format = LiteLLMRequestMapper.response_format(request=request)
            messages = LiteLLMRequestMapper.messages(request=request)
        except ValidationError:
            raise InferenceError(
                message="Supply the exact SDK response schema and context."
            ) from None

        client_request_id = uuid4().hex
        kwargs: _Call = {
            "model": self.model,
            "api_base": self.api_base,
            "api_key": self.api_key,
            "messages": messages,
            "response_format": response_format,
            "timeout": request.timeout_seconds,
            "num_retries": 0,
            "max_retries": 0,
            "extra_headers": {CLIENT_REQUEST_ID_HEADER: client_request_id},
        }
        if not request.use_provider_output_limit:
            kwargs["max_completion_tokens"] = min(
                self.max_output_tokens, request.max_output_tokens or self.max_output_tokens
            )

        if self.reasoning_effort is not None:
            kwargs["reasoning_effort"] = self.reasoning_effort

        transport = LiteLLMGateway._completion() if self.completion is None else self.completion
        _LOGGER.info(
            "Dispatching inference request %s stage=%s", client_request_id, request.provider_stage
        )

        try:
            raw = await transport(**kwargs)
        except Exception as error:  # noqa: BLE001 - Provider exceptions can include request secrets.
            status = error.status_code if isinstance(error, _HttpFailure) else None
            if isinstance(error, TimeoutError) or status in _TIMEOUT_STATUSES:
                _LOGGER.warning("Inference request %s timed out", client_request_id)
                raise InferenceTimeoutError(timeout_seconds=request.timeout_seconds) from None
            raise InferenceError(
                message="Check the configured LiteLLM endpoint, model and credentials.",
                retryable=isinstance(error, OSError) or status in _RETRY_STATUSES,
            ) from None

        try:
            return LiteLLMGateway._released_response(
                raw=raw,
                endpoint=self.api_base,
                stage=request.provider_stage,
                client_request_id=client_request_id,
            )
        except (TypeError, ValueError):
            raise InferenceError(message="Inspect the provider completion metadata.") from None

    @staticmethod
    def _completion() -> CompletionTransport:
        """Load the configured provider transport on demand."""
        try:
            provider = import_module(name="litellm")
        except ImportError:
            raise MissingCapabilityError(
                message="Install the Domain Kernel inference extra."
            ) from None

        if not isinstance(provider, _LiteLLM):
            raise MissingCapabilityError(message="Use an installed LiteLLM SDK with acompletion.")

        return provider.acompletion

    @staticmethod
    def _released_response(
        *,
        raw: object,
        endpoint: str,
        stage: str | None,
        client_request_id: str,
    ) -> ModelResponse:
        """Report provider usage before releasing the normalized response."""
        completion = LiteLLMResponseMapper.parse(raw=raw)
        choice = completion.choices[0]
        usage = completion.usage

        if stage is not None and usage is not None:
            prefix = "Inference usage stage=%s request=%s stop=%s input=%s output=%s"
            message = f"{prefix} reasoning=%s cache_read=%s cache_write=%s"
            _LOGGER.info(
                message,
                stage,
                client_request_id,
                choice.finish_reason,
                usage.prompt_tokens,
                usage.completion_tokens,
                usage.completion_tokens_details.reasoning_tokens
                if usage.completion_tokens_details
                else None,
                usage.prompt_tokens_details.cached_tokens if usage.prompt_tokens_details else None,
                usage.prompt_tokens_details.cache_write_tokens
                if usage.prompt_tokens_details
                else None,
            )

        return LiteLLMResponseMapper.to_response(completion=completion, endpoint=endpoint)
