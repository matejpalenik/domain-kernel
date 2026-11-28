"""Discovery draft fields."""

from __future__ import annotations

from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from domain_kernel.discovery.application.codecs.wire_schema import WireSchema
from domain_kernel.discovery.application.schemas.output.citation_index import _CitationIndex
from domain_kernel.discovery.application.schemas.output.lookup_name import _LookupName

__all__ = ["_DraftFields"]


class _DraftFields(BaseModel):
    """The required fields and citations for a standalone concept proposal."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
        json_schema_extra=WireSchema.strip_description,
    )

    name: _LookupName
    display_name: Annotated[str, Field(min_length=1)]
    meaning: Annotated[str, Field(min_length=1)]
    citations: Annotated[list[_CitationIndex], Field(min_length=1)]
    confidence: str | None
