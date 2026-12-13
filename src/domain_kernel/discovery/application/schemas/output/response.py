"""Discovery response."""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from domain_kernel.discovery.application.codecs.wire_schema import WireSchema
from domain_kernel.discovery.application.schemas.output.draft_fields import _DraftFields
from domain_kernel.discovery.application.schemas.output.relation_fields import _RelationFields

__all__ = ["_Response"]


class _Response(BaseModel):
    """The complete standalone provider response with its proposed concepts and links."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
        json_schema_extra=WireSchema.strip_description,
    )

    concepts: list[_DraftFields]
    relationships: list[_RelationFields]
