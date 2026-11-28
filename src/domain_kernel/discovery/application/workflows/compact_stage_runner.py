"""Run each compact provider stage with its captured frame and retry policy."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.codecs import schema_model
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.schemas.model.record import _Record

if TYPE_CHECKING:
    from collections.abc import Callable

    from domain_kernel.discovery.application.protocols.schema_stage_call import SchemaStageCall
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent


_TASK = PromptLoader.read(name="compact/task.md", suffix="\n")


@dataclass(frozen=True, kw_only=True)
class CompactStageRunner:
    """Run each compact provider stage with its captured frame and retry policy."""

    call: SchemaStageCall
    attempts: int

    async def run[T: _Record](  # noqa: PLR0913 - Pass the exact parser and replay frame.
        self,
        *,
        intent: ExtractionIntent,
        stage: str,
        policy: str,
        model: type[T],
        inputs: tuple[InferenceInput, ...],
        frame: dict[str, object],
        receipts: list[ModelResponse],
        validate: Callable[[T], None],
        schema: str | None = None,
        attempt_limit: int | None = None,
    ) -> T:
        """Call, validate, and retry one captured provider stage under its attempt budget."""
        attempts = self.attempts if attempt_limit is None else attempt_limit
        for attempt in range(attempts):
            try:
                response = await self.call(
                    intent=intent,
                    stage=stage,
                    instructions=_TASK + policy,
                    schema=schema or schema_model.SchemaModel.response_schema(model=model),
                    inputs=inputs,
                    context_json=json.dumps({**frame, "attempt": attempt + 1}, ensure_ascii=False),
                )
            except InferenceError as error:
                if not error.retryable or attempt + 1 == attempts:
                    raise
                continue

            receipts.append(response)

            try:
                outcome = schema_model.SchemaModel.parse(model=model, payload=response.output_json)
                validate(outcome)
            except InferenceError:
                if attempt + 1 == attempts:
                    raise
            else:
                return outcome

        raise AssertionError("Configure at least one discovery attempt.")
