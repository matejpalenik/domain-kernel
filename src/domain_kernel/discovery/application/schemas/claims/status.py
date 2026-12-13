"""Discovery status."""

from __future__ import annotations

from typing import Literal

type Status = Literal[
    "supported", "partly_supported", "contradicted", "insufficient", "not_applicable"
]
