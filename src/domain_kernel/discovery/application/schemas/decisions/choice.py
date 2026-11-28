"""Discovery choice."""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from domain_kernel.discovery.application.codecs.wire_schema import WireSchema
from domain_kernel.discovery.application.schemas.decisions.label import _Label
from domain_kernel.discovery.application.schemas.decisions.probability import _Probability

__all__ = ["_Choice"]


class _Choice(BaseModel, strict=True):
    """A returned decision label and its candidate probabilities."""

    model_config: ClassVar[ConfigDict] = ConfigDict(json_schema_extra=WireSchema.strip_description)

    type: Literal["choice"]
    name: str
    choice: _Label
    probabilities: list[_Probability]
