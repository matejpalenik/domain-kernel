"""Kinds of semantic scope changes found in cited evidence."""

from __future__ import annotations

from typing import Literal

__all__ = ["_ScopeFindingKind"]


type _ScopeFindingKind = Literal[
    "means", "modality", "negation", "condition", "exception", "concession"
]
