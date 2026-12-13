"""Discovery schema stage call."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent


class SchemaStageCall(Protocol, metaclass=ABCMeta):
    """Dispatch a schema stage using the captured request and retry policy."""

    @abstractmethod
    async def __call__(  # noqa: PLR0913 - Match the retained schema stage request.
        self,
        *,
        intent: ExtractionIntent,
        stage: str,
        instructions: str,
        schema: str,
        inputs: tuple[InferenceInput, ...],
        context_json: str,
    ) -> ModelResponse:
        """Return the captured or newly generated stage response."""
