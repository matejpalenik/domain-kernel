"""Discovery reply."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from domain_kernel.shared.json_value import JsonValue


class Reply(BaseModel, strict=True):
    """Retained detached answer array, with validation isolated to each question."""

    answers: list[JsonValue] = Field(default_factory=list)
    status: Literal["ok", "malformed", "unavailable", "timeout"]
    seconds: float = Field(ge=0, allow_inf_nan=False)
