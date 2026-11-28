"""Discovery probability."""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from domain_kernel.discovery.application.codecs.wire_schema import WireSchema
from domain_kernel.discovery.application.schemas.decisions.label import _Label

__all__ = ["_Probability"]


class _Probability(BaseModel, strict=True):
    """The reported probability for one supported decision label."""

    model_config: ClassVar[ConfigDict] = ConfigDict(json_schema_extra=WireSchema.strip_description)

    value: _Label
    probability: float = Field(ge=0, le=1, allow_inf_nan=False)
