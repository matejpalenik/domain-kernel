"""Definitions for label."""

from __future__ import annotations

from typing import Literal

__all__ = ["_Label"]


type _Label = Literal["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"]
