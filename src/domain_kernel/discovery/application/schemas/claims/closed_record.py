"""Discovery closed record."""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ClosedRecord(BaseModel):
    """Reject fields outside the versioned stage contract."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", strict=True, hide_input_in_errors=True
    )
