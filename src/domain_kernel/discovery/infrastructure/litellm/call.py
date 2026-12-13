"""Discovery call."""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    NotRequired,
    TypedDict,
)

if TYPE_CHECKING:
    from domain_kernel.shared.json_value import JsonValue


__all__ = ["_Call"]


class _Call(TypedDict):
    model: str
    api_base: str
    api_key: str
    messages: list[dict[str, str]]
    response_format: dict[str, JsonValue]
    timeout: float
    max_completion_tokens: NotRequired[int]
    num_retries: int
    max_retries: int
    extra_headers: dict[str, str]
    reasoning_effort: NotRequired[str]
