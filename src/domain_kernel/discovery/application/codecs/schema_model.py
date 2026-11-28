"""Encode and decode the provider schema modeling contract."""

from __future__ import annotations

from pydantic import ValidationError

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.schemas.model.record import _Record
from domain_kernel.shared.canonical_json import CanonicalJson


class SchemaModel:
    """Encode provider schemas and validate their response payloads."""

    @staticmethod
    def response_schema(*, model: type[_Record]) -> str:
        """Capture the independent modeling or admission request contract."""
        return CanonicalJson.encode(value=model.model_json_schema()).decode()

    @staticmethod
    def parse[T: _Record](*, model: type[T], payload: str) -> T:
        """Reject malformed provider output without exposing its contents."""
        try:
            return model.model_validate_json(payload)
        except ValidationError:
            raise InferenceError(
                message="Review the structured schema discovery response."
            ) from None
