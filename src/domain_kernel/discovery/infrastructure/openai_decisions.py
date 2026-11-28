"""OpenAI Decisions transport for the built-in discovery workflow."""

from __future__ import annotations

from collections import defaultdict
from importlib import import_module
from itertools import batched
from typing import TYPE_CHECKING

from pydantic import ValidationError

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.policies.claims import scope_shadow_policy as scope_shadow
from domain_kernel.discovery.application.settings import endpoint_decision_settings
from domain_kernel.discovery.infrastructure.decisions.http import _HTTP
from domain_kernel.discovery.infrastructure.decisions.usage import _Usage
from domain_kernel.discovery.infrastructure.litellm_gateway import (
    CLIENT_REQUEST_ID_HEADER,
    OPENAI_API_BASE,
    LiteLLMGateway,
)
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway
    from domain_kernel.discovery.application.value_objects.endpoint_decision_candidate import (
        EndpointDecisionCandidate,
    )
    from domain_kernel.shared.json_value import JsonValue
    from domain_kernel.sources.domain.models import SourceRevision


URL = f"{OPENAI_API_BASE}/decisions"
PROFILE = "/".join(
    (
        URL,
        endpoint_decision_settings.MODEL,
        endpoint_decision_settings.VERSION,
        endpoint_decision_settings.TEMPLATE,
        str(endpoint_decision_settings.THRESHOLD),
        scope_shadow.VERSION,
    )
)
_MAX_QUESTIONS = 16
_SUCCESS = 200


class OpenAIDecisions:
    """Run the endpoint decision request against the configured provider."""

    @staticmethod
    def official_provider(gateways: Sequence[ModelGateway | None], /) -> LiteLLMGateway | None:
        """Use only the same official provider and credential throughout the workflow."""
        if not gateways or not isinstance(first := gateways[0], LiteLLMGateway):
            return None

        return (
            first
            if all(
                isinstance(gateway, LiteLLMGateway)
                and gateway.completion is None
                and gateway.api_base.rstrip("/") == OPENAI_API_BASE
                and (
                    gateway.model.startswith("openai/")
                    or (gateway.model.startswith("gpt-") and "/" not in gateway.model)
                )
                and gateway.api_key == first.api_key
                for gateway in gateways
            )
            else None
        )

    @staticmethod
    async def post(
        *, body: JsonValue, api_key: str, timeout_seconds: float, client_request_id: str
    ) -> tuple[object, str | None]:
        """Send exactly the tested request to the official API, without retries or redirects."""
        try:
            api = import_module("httpx")
        except ImportError:
            raise MissingCapabilityError(
                message="Install the Domain Kernel inference extra."
            ) from None

        if not isinstance(api, _HTTP):
            raise MissingCapabilityError(message="Use an asynchronous HTTP transport.")

        try:
            async with api.AsyncClient(
                timeout=timeout_seconds, follow_redirects=False, trust_env=False
            ) as client:
                response = await client.post(
                    URL,
                    content=CanonicalJson.encode(value=body),
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        CLIENT_REQUEST_ID_HEADER: client_request_id,
                    },
                )
                if response.status_code != _SUCCESS:
                    raise InferenceError(
                        message="The OpenAI Decisions service did not return a success."
                    )

                return response.json(), response.headers.get("x-request-id")
        except api.TimeoutException:
            raise TimeoutError from None

    @staticmethod
    def usage(raw: object, /) -> _Usage:
        """Decode public usage counts without retaining the raw provider reply."""
        try:
            return _Usage.model_validate(raw)
        except ValidationError:
            return _Usage()

    @staticmethod
    def same_revision(
        *, candidates: Sequence[EndpointDecisionCandidate]
    ) -> Iterator[tuple[EndpointDecisionCandidate, ...]]:
        """Check that the decision request still refers to one exact source revision."""
        groups: dict[SourceRevision, list[EndpointDecisionCandidate]] = defaultdict(list)
        for candidate in candidates:
            groups[candidate.passage.evidence[0].source].append(candidate)

        for group in groups.values():
            yield from batched(group, _MAX_QUESTIONS, strict=False)
