"""Discovery observation modality."""

from __future__ import annotations

from typing import Literal

type ObservationModality = Literal[
    "descriptive", "rule", "causal", "suspected", "temporal", "negated", "assumed"
]
