"""Definitions for binding reason."""

from __future__ import annotations

from typing import Literal

__all__ = ["_BindingReason"]


type _BindingReason = Literal[
    "no_span", "unissued_span", "invalid_questions", "invalid_record_roles", "record_scope"
]
