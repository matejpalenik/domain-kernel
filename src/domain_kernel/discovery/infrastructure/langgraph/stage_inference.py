"""Dispatch bounded provider calls and retain their usage receipts."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING, final

from pydantic import BaseModel, ValidationError

from domain_kernel.discovery.application.codecs.structured_output import StructuredOutput
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.errors.truncated_response_error import (
    TruncatedResponseError,
)
from domain_kernel.discovery.application.policies.endpoints import (
    held_endpoints_policy as held_endpoints,
)
from domain_kernel.discovery.infrastructure.checkpoint.receipt import Receipt
from domain_kernel.discovery.infrastructure.errors.stage_frame_limit_error import (
    _StageFrameLimitError,
)
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from collections.abc import (
        Sequence,
    )

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.application.results.truncated_response import TruncatedResponse
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState


@final
class StageInference:
    """Dispatch bounded provider calls and retain their usage receipts."""

    def __init__(self, *, state: ExecutionState) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state

    async def call[T: BaseModel](  # noqa: PLR0913 - Explicit stage and inference frame fields.
        self,
        *,
        stage: DiscoveryStage,
        schema: type[T],
        prompt: str,
        indexes: list[int],
        context: dict[str, object],
        inputs: Sequence[InferenceInput] | None = None,
        output_tokens: int | None = None,
        use_provider_output_limit: bool = False,
    ) -> T:
        """Dispatch one captured stage within its budget and retain a verified response."""
        context["model_context"] = json.loads(self._state.request.context_json or "{}")
        held_stage = stage in (DiscoveryStage.HELD_REPAIR, DiscoveryStage.HELD_VERIFY)
        request = replace(
            self._state.request,
            provider_stage=stage.value,
            instructions=prompt,
            inputs=tuple(self._state.part(i) for i in indexes) if inputs is None else inputs,
            context_json=json.dumps(context, ensure_ascii=False, sort_keys=True),
            response_schema_json=json.dumps(schema.model_json_schema()),
            retry_cancelled=stage in (DiscoveryStage.ENDPOINTS, DiscoveryStage.SELF_ACTION)
            and self._state.config.endpoint_concurrency > 1,
            use_provider_output_limit=use_provider_output_limit,
            max_output_tokens=None
            if use_provider_output_limit
            else held_endpoints.OUTPUT_TOKENS
            if held_stage
            else output_tokens
            if output_tokens is not None
            else self._state.request.max_output_tokens,
            timeout_seconds=min(
                self._state.request.timeout_seconds, self._state.config.standalone_timeout
            ),
        )
        envelope = RecordCodec.to_value(
            value=(
                request.instructions,
                request.context_json,
                request.response_schema_json,
                tuple((p.text, p.evidence) for p in request.inputs),
            )
        )
        if len(CanonicalJson.encode(value=envelope)) > self._state.config.max_request_bytes:
            message = f"The {stage.value} request exceeds the SDK byte limit."
            raise _StageFrameLimitError(
                message=message,
                issue=Issue(code="stage_frame_limit", path=(stage.value,), message=message),
            )

        async with self._state.slots:
            recording = self._state.stage_recordings.get(stage, self._state.recording)

            try:
                response = await recording.generate(request=request)
            except TruncatedResponseError as error:
                self._record_usage(response=error.response, stage=stage)
                raise

        self._record_usage(response=response, stage=stage)
        if (
            held_stage
            and response.output_tokens is not None
            and response.output_tokens > held_endpoints.OUTPUT_TOKENS
        ):
            raise InferenceError(message="Held endpoint response exceeded its token budget.")

        try:
            return schema.model_validate_json(response.output_json)
        except ValidationError as exc:
            err = exc.errors(include_input=False, include_context=False, include_url=False)[0]
            loc = tuple(
                p
                if type(p) is int
                or p
                in {
                    "claims",
                    "claim_id",
                    "actor",
                    "object",
                    "recipient",
                    "modality",
                    "verdicts",
                    "evidence",
                    "citation",
                    "quote",
                    "source",
                    "target",
                    "index",
                    "name",
                    "kind",
                    "meaning",
                    "title",
                    "conditions",
                    "exceptions",
                    "text",
                    "status",
                    "reason",
                }
                else "<field>"
                for p in err["loc"]
            )
            raise StructuredOutput.output_error(
                code="invalid_stage_response",
                path=loc,
                message=f"Inspect the retained {schema.__name__} response ({err['type']}).",
            ) from None

    def _record_usage(
        self, *, response: ModelResponse | TruncatedResponse, stage: DiscoveryStage
    ) -> None:
        """Record the stage and provider usage only for the selected route."""
        route = self._state.config.stage_routes.get(stage)
        self._state.receipts.append(
            Receipt(
                model_id=response.model_id,
                provider_endpoint=response.provider_endpoint,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                stage=stage.value,
                profile=self._state.config.profile if route is None else route.profile,
            )
        )
