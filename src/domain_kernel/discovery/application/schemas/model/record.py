"""Discovery record."""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from domain_kernel.discovery.application.codecs.wire_schema import WireSchema

__all__ = ["_Record"]


class _Record(BaseModel):
    """A closed provider record whose Python docs stay outside the wire schema."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", strict=True, json_schema_extra=WireSchema.strip_description
    )
