"""Discovery provider reply."""

from __future__ import annotations

from pydantic import BaseModel

from domain_kernel.shared.json_value import JsonValue

__all__ = ["_ProviderReply"]


class _ProviderReply(BaseModel, strict=True):
    answers: list[JsonValue]
