"""Map SDK model requests to LiteLLM chat messages and schema parameters."""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    final,
)

from pydantic import TypeAdapter

from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.json_value import JsonValue

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.model_request import ModelRequest


_JSON_OBJECT = TypeAdapter[dict[str, JsonValue]](dict[str, JsonValue])


@final
class LiteLLMRequestMapper:
    """Map SDK model requests to LiteLLM chat messages and schema parameters."""

    @staticmethod
    def messages(*, request: ModelRequest) -> list[dict[str, str]]:
        """Build the chat frame with numbered citations and the captured interpretation context."""
        next_citation = 1
        sections: list[JsonValue] = []
        for item in request.inputs:
            cited: list[JsonValue] = []
            for evidence in item.evidence:
                cited.append(
                    {
                        "citation": next_citation,
                        "source_digest": evidence.source.revision_id.value,
                        "locator": RecordCodec.to_value(value=evidence.locator),
                    }
                )
                next_citation += 1

            sections.append({"text": item.text, "citations": tuple(cited)})

        payload = CanonicalJson.encode(
            value={
                "interpretation_context": (
                    None
                    if request.context_json is None
                    else _JSON_OBJECT.validate_json(request.context_json)
                ),
                "verified_source_material": tuple(sections),
            }
        ).decode()

        return [
            {"role": "system", "content": request.instructions},
            {"role": "user", "content": payload},
        ]

    @staticmethod
    def response_format(*, request: ModelRequest) -> dict[str, JsonValue]:
        """Wrap the exact SDK response schema in the provider envelope."""
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "domain_kernel_proposals",
                "strict": True,
                "schema": _JSON_OBJECT.validate_json(request.response_schema_json),
            },
        }
