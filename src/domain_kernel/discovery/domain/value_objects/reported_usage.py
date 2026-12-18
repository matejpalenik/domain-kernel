"""Voluntary strategy estimates. Omitted values remain unknown to the SDK."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportedUsage:
    """Voluntary strategy estimates. Omitted values remain unknown to the SDK."""

    requests: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    elapsed_seconds: float | None = None
