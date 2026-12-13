"""Definitions for index."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

__all__ = ["_Index"]


_Index = Annotated[int, Field(gt=0)]
